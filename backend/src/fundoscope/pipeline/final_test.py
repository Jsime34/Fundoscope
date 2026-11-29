"""The final test of the crop model on the partner's field-verified parcels (FR-06).

The field-verified parcels (`source = field`) never enter training, tuning, or the
cross-validation. Once the model is frozen, they are scored once:

1. `plan_final_test`: one task per field-verified label and finished campaign (a campaign
   still in progress has no full year of features, so it isn't scored).
2. `download_field_pixels`: their monthly composites, as for the training pixels but saved in
   `<features>/field/` and keeping every pixel at least 15 m inside the parcel. One request per
   parcel-campaign, logged with its credits (FR-25); a second run downloads nothing again.
3. `score_final_test`: each campaign is predicted as the parcel report predicts it (the class
   with the highest mean probability over the pixels) and compared with the partner's record:
   accuracy with its 95 % interval, F1 per class, macro-F1, and the confusion matrix.

The result is saved as `final_test.json` next to the model, with the SHA-256 of the model
file. Scoring again keeps the earlier results in the record, and the report lists them, so the
field-verified parcels can't quietly become a tuning set.
"""

import hashlib
import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd

from fundoscope.ingest import CROP_CLASSES, FIELD, check_labels
from fundoscope.ml import FEATURE_COLUMNS, CropModel, TrainingError, parcel_prediction, score
from fundoscope.pipeline.parcel_history import CompositeFetcher
from fundoscope.pipeline.train_model import (
    MODEL_FILE,
    load_crop_model,
    load_model_card,
    scores_record,
)
from fundoscope.pipeline.training_data import (
    Extraction,
    Task,
    TaskResult,
    extract_training_data,
    extraction_tasks,
    load_training_pixels,
    pending,
    too_narrow,
)
from fundoscope.sentinel import CreditBudget, fetch_monthly_composites
from fundoscope.timeseries import campaign_bounds

FIELD_DIR = "field"  # in the features folder: the pixels of the field-verified parcels
RECORD_FILE = "final_test.json"  # in the models folder, next to the model it scored
Z_95 = 1.959964  # two-sided 95 % quantile of the normal distribution
KEY = ["parcel_id", "campaign"]


@dataclass(frozen=True)
class FinalTestPlan:
    """The field-verified campaigns to score.

    Attributes:
        tasks: one per field-verified label and finished campaign.
        todo: tasks whose pixels aren't downloaded yet.
        narrow: tasks of parcels with no pixel 15 m inside: never downloaded or scored.
        in_progress: campaigns that aren't over yet: they are not scored.
    """

    tasks: list[Task]
    todo: list[Task]
    narrow: list[Task]
    in_progress: list[Task]

    @property
    def parcels(self) -> int:
        return len({task.parcel_id for task in self.tasks})

    @property
    def downloaded(self) -> int:
        """Tasks whose pixels are saved."""
        return len(self.tasks) - len(self.todo) - len(self.narrow)


def plan_final_test(labels: gpd.GeoDataFrame, features_dir: Path, today: date) -> FinalTestPlan:
    """The field-verified campaigns and what is left to download.

    Raises:
        TrainingError: the labels don't pass `fundoscope labels check` (which also requires
            at least one field-verified label).
    """
    if not check_labels(labels).ok:
        raise TrainingError(
            "The labels aren't ready: run `fundoscope labels check` and fix what it lists."
        )
    every = extraction_tasks(labels, sources=(FIELD,))
    over = [campaign_bounds(task.campaign)[1] < today for task in every]
    tasks = [task for task, done in zip(every, over, strict=True) if done]
    in_progress = [task for task, done in zip(every, over, strict=True) if not done]
    narrow = [task for task in tasks if too_narrow(task)]
    todo = [task for task in pending(tasks, features_dir / FIELD_DIR) if not too_narrow(task)]
    return FinalTestPlan(tasks, todo, narrow, in_progress)


def every_pixel(features: pd.DataFrame, key: str) -> pd.DataFrame:
    """Keep all the pixels: the final test predicts a parcel as the report does."""
    return features


def download_field_pixels(
    plan: FinalTestPlan,
    features_dir: Path,
    budget: CreditBudget,
    *,
    fetch: CompositeFetcher = fetch_monthly_composites,
    on_result: Callable[[TaskResult], None] | None = None,
) -> Extraction:
    """Download the pixels of the field-verified campaigns not saved yet, within `budget`."""
    return extract_training_data(
        plan.tasks,
        features_dir / FIELD_DIR,
        budget,
        fetch=fetch,
        on_result=on_result,
        sample=every_pixel,
    )


def score_final_test(
    plan: FinalTestPlan,
    labels: gpd.GeoDataFrame,
    features_dir: Path,
    models_dir: Path,
    *,
    now: datetime,
) -> dict[str, Any]:
    """Score the field-verified campaigns with the saved model, and save the record.

    Returns:
        The record, as saved in `models_dir/final_test.json`.

    Raises:
        TrainingError: there is no trained model, a campaign isn't downloaded yet, or no
            campaign has clear pixels to predict.
    """
    model, card = load_crop_model(models_dir), load_model_card(models_dir)
    if model is None or card is None:
        raise TrainingError(
            f"No trained model in {models_dir}: run `fundoscope model train` first."
        )
    field_dir = features_dir / FIELD_DIR
    missing = [task for task in pending(plan.tasks, field_dir) if not too_narrow(task)]
    if missing:
        raise TrainingError(
            f"{len(missing)} field-verified parcel-campaigns aren't downloaded yet."
        )
    predictions = _predict(model, load_training_pixels(plan.tasks, field_dir))
    crops = labels.set_index("parcel_id")["crop"]
    merges = card.get("merged_classes", {})

    scored, not_scored = [], []
    for task in plan.tasks:
        crop = str(crops[task.parcel_id])
        truth = merges.get(CROP_CLASSES[crop], CROP_CLASSES[crop])
        key = (task.parcel_id, task.campaign)
        if key not in predictions.index:
            reason = "too narrow: no pixel 15 m inside" if too_narrow(task) else "no clear pixels"
            not_scored.append(
                {"parcel_id": task.parcel_id, "campaign": task.campaign, "reason": reason}
            )
            continue
        found = predictions.loc[key]
        scored.append(
            {
                "parcel_id": task.parcel_id,
                "campaign": task.campaign,
                "crop": crop,
                "truth": truth,
                "predicted": str(found["crop_class"]),
                "confidence": round(float(found["confidence"]), 4),
                "pixels": int(found["pixels"]),
                "correct": str(found["crop_class"]) == truth,
            }
        )
    if not scored:
        raise TrainingError("No field-verified campaign has clear pixels to predict.")

    truths = [row["truth"] for row in scored]
    predicted = [row["predicted"] for row in scored]
    correct = sum(row["correct"] for row in scored)
    low, high = wilson_interval(correct, len(scored))
    previous = load_final_test(models_dir)
    record = {
        "scored_at": now.isoformat(timespec="seconds"),
        "model": {
            "file": MODEL_FILE,
            "version": card["version"],
            "trained_at": card["trained_at"],
            "sha256": model_fingerprint(models_dir),
            "classes": card["classes"],
            "cv_macro_f1": card["cross_validation"]["macro_f1"],
        },
        "unit": "parcel-campaign: every pixel at least 15 m inside the parcel; the class with "
        "the highest mean probability, as in the parcel report",
        "parcels": len({row["parcel_id"] for row in scored}),
        "scored": scored,
        "not_scored": not_scored,
        "in_progress": [
            {"parcel_id": task.parcel_id, "campaign": task.campaign} for task in plan.in_progress
        ],
        "correct": correct,
        "total": len(scored),
        "accuracy": round(correct / len(scored), 4),
        "interval_95": [round(low, 4), round(high, 4)],
        **scores_record(score(truths, predicted, sorted({*truths, *predicted}))),
        "earlier": _earlier(previous),
    }
    (models_dir / RECORD_FILE).write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record


def load_final_test(models_dir: Path) -> dict[str, Any] | None:
    """The saved result of the final test; None if it hasn't been run."""
    path = models_dir / RECORD_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def model_fingerprint(models_dir: Path) -> str | None:
    """SHA-256 of the saved model file; None if there is no model."""
    path = models_dir / MODEL_FILE
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def wilson_interval(successes: int, total: int, z: float = Z_95) -> tuple[float, float]:
    """The Wilson score interval of a proportion (95 % by default).

    Unlike the usual "p ± 1.96 standard errors", it stays inside 0..1 and is honest for a
    handful of parcels: 4 right out of 4 gives 51 % to 100 %, not 100 % to 100 %.
    """
    share = successes / total
    shrink = 1 + z**2 / total
    center = (share + z**2 / (2 * total)) / shrink
    half = z * math.sqrt(share * (1 - share) / total + z**2 / (4 * total**2)) / shrink
    return max(0.0, center - half), min(1.0, center + half)


def format_final_report(record: dict[str, Any]) -> str:
    """The final test in Markdown (for docs/eval/final.md), written from the record."""
    model = record["model"]
    low, high = record["interval_95"]
    lines = [
        "# Final test on the field-verified parcels",
        "",
        f"Scored on {record['scored_at'][:10]} with the frozen model {model['version']} "
        f"(trained {model['trained_at'][:10]}; the SHA-256 of `{model['file']}` starts with "
        f"`{model['sha256'][:12]}`). The partner's field-verified parcels never entered "
        "training, tuning, or the cross-validation (FR-06). Each campaign is predicted as the "
        "parcel report predicts it: every pixel at least 15 m inside the parcel, and the class "
        "with the highest mean probability.",
        "",
        f"**Accuracy: {record['correct']} of {record['total']} parcel-campaigns "
        f"({record['accuracy']:.0%})**, on {record['parcels']} parcels; 95 % interval "
        f"{low:.0%} to {high:.0%} (Wilson). For comparison, the model's cross-validated "
        f"macro-F1 on the labeled parcels is {model['cv_macro_f1']:.2f}.",
        "",
        "| Parcel | Campaign | Field record | Model class | Predicted | Confidence | Pixels "
        "| Result |",
        "|---|---|---|---|---|---:|---:|---|",
    ]
    for row in record["scored"]:
        lines.append(
            f"| {row['parcel_id']} | {row['campaign']} | {row['crop']} | {row['truth']} | "
            f"{row['predicted']} | {row['confidence']:.0%} | {row['pixels']} | "
            f"{'right' if row['correct'] else 'wrong'} |"
        )
    per_class = ", ".join(f"{name} {value:.2f}" for name, value in record["per_class_f1"].items())
    names = record["confusion"]["labeled_rows_predicted_columns"]
    lines += [
        "",
        f"Macro-F1: {record['macro_f1']:.2f}, over the classes in the records or the "
        f"predictions. F1 per class: {per_class}.",
        "",
        "Confusion matrix (rows: field record, columns: predicted class):",
        "",
        "| | " + " | ".join(names) + " |",
        "|---|" + "---:|" * len(names),
    ]
    for name, row in zip(names, record["confusion"]["matrix"], strict=True):
        lines.append(f"| **{name}** | " + " | ".join(str(count) for count in row) + " |")
    lines += ["", "Notes:", "", *_notes(record)]
    return "\n".join(lines) + "\n"


def _notes(record: dict[str, Any]) -> list[str]:
    notes = [
        f"- {record['total']} parcel-campaigns are few: each one moves the accuracy by "
        f"{1 / record['total']:.0%}. Campaigns of the same parcel aren't independent, so the "
        "interval is, if anything, too narrow. The cross-validation on the labeled parcels "
        "remains the main measure of the model."
    ]
    unknown = sorted({row["truth"] for row in record["scored"]} - set(record["model"]["classes"]))
    if unknown:
        notes.append(
            f"- The model has no class {', '.join(unknown)}, so it can't get those campaigns right."
        )
    for row in record["not_scored"]:
        notes.append(f"- Not scored: {row['parcel_id']} {row['campaign']} ({row['reason']}).")
    if record["in_progress"]:
        waiting = ", ".join(
            f"{item['parcel_id']} {item['campaign']}" for item in record["in_progress"]
        )
        notes.append(f"- Not scored because the campaign isn't over yet: {waiting}.")
    if record["earlier"]:
        earlier = "; ".join(
            f"{item['scored_at'][:10]}, model `{item['model_sha256'][:12]}`: "
            f"{item['correct']} of {item['total']}"
            for item in record["earlier"]
        )
        notes.append(
            f"- Scored {len(record['earlier']) + 1} times; this is the latest. Earlier: {earlier}."
        )
    return notes


def _predict(model: CropModel, pixels: pd.DataFrame) -> pd.DataFrame:
    """Class, confidence, and pixels of each parcel-campaign (index `parcel_id`, `campaign`)."""
    if pixels.empty:
        return pd.DataFrame(
            columns=["crop_class", "confidence", "pixels"],
            index=pd.MultiIndex.from_arrays([[], []], names=KEY),
        )
    probabilities = pd.DataFrame(
        model.predict_proba(pixels[list(FEATURE_COLUMNS)].to_numpy()),
        columns=[str(name) for name in model.classes_],
        index=pd.MultiIndex.from_frame(pixels[KEY]),
    )
    predicted = parcel_prediction(probabilities)
    predicted["pixels"] = pixels.groupby(KEY).size()
    return predicted


def _earlier(previous: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The earlier scorings, oldest first, for the new record."""
    if previous is None:
        return []
    return [
        *previous["earlier"],
        {
            "scored_at": previous["scored_at"],
            "model_sha256": previous["model"]["sha256"],
            "model_trained_at": previous["model"]["trained_at"],
            "correct": previous["correct"],
            "total": previous["total"],
        },
    ]
