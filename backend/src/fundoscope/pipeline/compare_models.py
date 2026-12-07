"""The Random Forest against a temporal Transformer, on the same folds (FR-16).

Both models are cross-validated on the training pixels of the saved crop model (its model
card's fingerprint says whether they are still the same), with the same grouped folds and the
same unit as FR-06, a few times with different seeds. The comparison reports macro-F1, F1 per
class, training time, prediction time per 1,000 pixels, and size, and the forest stays the
crop model unless the Transformer's macro-F1 is at least 0.03 higher.

`fundoscope model compare` runs it and writes `docs/eval/model_comparison.md`. Needs PyTorch
(`uv run --group transformer ...`), so `fundoscope.pipeline` doesn't import this module.
"""

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import sklearn
import torch
from sklearn.ensemble import RandomForestClassifier

from fundoscope.ml import N_FOLDS, training_table
from fundoscope.ml.compare import (
    Difference,
    TimedCrossValidation,
    forest_nodes,
    paired_difference,
    timed_cross_validation,
)
from fundoscope.ml.train_rf import NOT_FEATURES
from fundoscope.ml.transformer import TRANSFORMER, fit_transformer, sequences
from fundoscope.pipeline.train_model import VERSION, table_fingerprint
from fundoscope.pipeline.training_data import extraction_tasks, load_training_pixels

SEEDS = 3
# The Transformer replaces the forest only if its macro-F1 is at least this much higher.
SWITCH_MARGIN = 0.03
FOREST_NAME = "Random Forest"
TRANSFORMER_NAME = "Transformer"


@dataclass(frozen=True)
class ModelRuns:
    """One model cross-validated once per seed.

    Attributes:
        name: "Random Forest" or "Transformer".
        settings: the settings of the first seed.
        runs: one per seed, seed 0 first.
    """

    name: str
    settings: dict[str, Any]
    runs: list[TimedCrossValidation]

    @property
    def macro_f1(self) -> float:
        """The mean over the seeds."""
        return float(np.mean([run.result.scores.macro_f1 for run in self.runs]))

    @property
    def per_class_f1(self) -> dict[str, float]:
        """The mean over the seeds, per class."""
        classes = self.runs[0].result.scores.per_class_f1
        return {
            name: float(np.mean([run.result.scores.per_class_f1[name] for run in self.runs]))
            for name in classes
        }

    @property
    def train_seconds(self) -> float:
        """Mean training time of one fold."""
        return float(np.mean([np.mean(run.train_seconds) for run in self.runs]))

    @property
    def predict_ms_per_1000(self) -> float:
        return float(np.mean([run.predict_ms_per_1000 for run in self.runs]))

    @property
    def parameters(self) -> int:
        return round(float(np.mean([run.parameters for run in self.runs])))


@dataclass(frozen=True)
class Comparison:
    """What `compare_crop_models` found.

    Attributes:
        forest, transformer: each model's runs.
        difference: the Transformer's macro-F1 minus the forest's, seed 0 of each.
        data: pixels, parcels, parcel-campaigns, and `same_as_model` (whether the pixels are
            the saved model's training pixels; None without a model card).
        run: when, on what, and with which libraries.
    """

    forest: ModelRuns
    transformer: ModelRuns
    difference: Difference
    data: dict[str, Any]
    run: dict[str, Any]

    @property
    def switch(self) -> bool:
        """Whether the Transformer is enough better to replace the forest."""
        return self.transformer.macro_f1 >= self.forest.macro_f1 + SWITCH_MARGIN


def compare_crop_models(
    labels: gpd.GeoDataFrame,
    features_dir: Path,
    forest_settings: Mapping[str, Any],
    *,
    fingerprint: str | None = None,
    transformer_settings: Mapping[str, Any] = TRANSFORMER,
    seeds: int = SEEDS,
    folds: int = N_FOLDS,
    on_run: Callable[[str, int, TimedCrossValidation], None] | None = None,
) -> Comparison:
    """Cross-validate the forest and the Transformer on the same pixels and folds.

    Args:
        labels: the labeled parcels.
        features_dir: where `fundoscope labels extract` saved the training pixels.
        forest_settings: the forest's settings (the saved model's, from its card).
        fingerprint: the training table fingerprint in the saved model's card, if any.
        transformer_settings: see `fundoscope.ml.transformer.TRANSFORMER`.
        seeds: how many times each model is trained, with `random_state` 0, 1, ...
        folds: the number of grouped folds.
        on_run: called as each run finishes, with the model's name and the seed.
    """
    pixels = load_training_pixels(extraction_tasks(labels), features_dir)
    table = training_table(pixels, labels)
    columns = table.drop(columns=NOT_FEATURES).to_numpy()
    months = sequences(table)

    def forest(x: np.ndarray, y: np.ndarray, settings: Mapping[str, Any]) -> Any:
        return RandomForestClassifier(**settings).fit(x, y)

    models = (
        (FOREST_NAME, dict(forest_settings), columns, forest, forest_nodes),
        (TRANSFORMER_NAME, dict(transformer_settings), months, fit_transformer, _weights),
    )
    results = {}
    for name, settings, inputs, train, size in models:
        runs = []
        for seed in range(seeds):
            seeded = settings | {"random_state": seed}
            run = timed_cross_validation(
                table,
                inputs,
                lambda x, y, seeded=seeded, train=train: train(x, y, seeded),
                size,
                seeded,
                folds,
            )
            runs.append(run)
            if on_run:
                on_run(name, seed, run)
        results[name] = ModelRuns(name, settings | {"random_state": 0}, runs)

    first_forest = results[FOREST_NAME].runs[0].result
    first_transformer = results[TRANSFORMER_NAME].runs[0].result
    difference = paired_difference(
        first_forest.predictions,
        first_transformer.predictions,
        list(first_forest.scores.per_class_f1),
    )
    samples = table.drop_duplicates(["parcel_id", "campaign"])
    data = {
        "pixels": len(table),
        "parcels": table["parcel_id"].nunique(),
        "parcel_campaigns": len(samples),
        "parcel_campaigns_per_class": samples["target"].value_counts().to_dict(),
        "same_as_model": None if fingerprint is None else table_fingerprint(table) == fingerprint,
    }
    run = {
        "date": datetime.now().isoformat(timespec="seconds"),
        "cpus": os.cpu_count(),
        "torch": torch.__version__,
        "torch_threads": torch.get_num_threads(),
        "scikit_learn": sklearn.__version__,
        "seeds": seeds,
        "folds": folds,
    }
    return Comparison(results[FOREST_NAME], results[TRANSFORMER_NAME], difference, data, run)


def _weights(model: Any) -> int:
    return model.parameters


def format_comparison(comparison: Comparison) -> str:
    """The comparison in Markdown (docs/eval/model_comparison.md)."""
    forest, transformer, data = comparison.forest, comparison.transformer, comparison.data
    difference, run = comparison.difference, comparison.run
    gap = transformer.macro_f1 - forest.macro_f1
    scores = (
        f"The Transformer's macro-F1 is {transformer.macro_f1:.3f} against the forest's "
        f"{forest.macro_f1:.3f}: {abs(gap):.3f} {'higher' if gap >= 0 else 'lower'}"
    )
    if comparison.switch:
        verdict = (
            f"**Result: the Transformer would replace the Random Forest.** {scores}, at least "
            f"the {SWITCH_MARGIN:.2f} that FR-16 asks for."
        )
    else:
        verdict = (
            f"**Result: the Random Forest stays the crop model.** {scores}; FR-16 asks for at "
            f"least {SWITCH_MARGIN:.2f} higher to replace the forest."
        )
    if data["same_as_model"] is None:
        same = "There is no saved model card to check them against."
    elif data["same_as_model"]:
        same = (
            f"They are exactly the training pixels of {VERSION}, the crop model in use (the "
            "fingerprint matches its model card)."
        )
    else:
        same = (
            f"**They are not exactly the training pixels of {VERSION}** (the labels or pixels "
            "changed since it was trained), so the forest's score here differs from its card's."
        )
    seeds = ", ".join(str(seed) for seed in range(run["seeds"]))
    lines = [
        "# Random Forest against a temporal Transformer (FR-16)",
        "",
        f"Run on {run['date'][:10]} with one command, from `backend/`:",
        "",
        "```",
        "uv run --group transformer fundoscope model compare --report "
        "../docs/eval/model_comparison.md",
        "```",
        "",
        f"Both models are scored on the same {data['pixels']:,} training pixels of "
        f"{data['parcels']} labeled parcels ({data['parcel_campaigns']} parcel-campaigns). "
        f"{same} The folds are the same as FR-06's: {run['folds']}-fold cross-validation "
        "grouped by parcel (each fold is scored on parcels the model never saw), and each "
        "parcel-campaign gets the class with the highest mean probability over its pixels. "
        f"Each model is trained {run['seeds']} times, with seeds {seeds}; the scores are the "
        "mean.",
        "",
        verdict,
        "",
        f"| | {FOREST_NAME} | {TRANSFORMER_NAME} |",
        "|---|---:|---:|",
        f"| **Macro-F1** | **{forest.macro_f1:.3f}** | **{transformer.macro_f1:.3f}** |",
        f"| Macro-F1 by seed | {_by_seed(forest)} | {_by_seed(transformer)} |",
    ]
    for name in forest.per_class_f1:
        lines.append(
            f"| F1 {name} ({data['parcel_campaigns_per_class'].get(name, 0)}) | "
            f"{forest.per_class_f1[name]:.3f} | {transformer.per_class_f1[name]:.3f} |"
        )
    lines += [
        f"| Training time, one fold | {forest.train_seconds:.1f} s | "
        f"{transformer.train_seconds:.1f} s |",
        f"| Prediction time, 1,000 pixels | {forest.predict_ms_per_1000:.1f} ms | "
        f"{transformer.predict_ms_per_1000:.1f} ms |",
        f"| Parameters | {forest.parameters:,} tree nodes | {transformer.parameters:,} weights |",
        "",
        "The number after each class is its parcel-campaigns. A fold trains on about four "
        f"fifths of the pixels. Times are from this computer: CPU only, {run['cpus']} logical "
        f"cores, both models using all of them (scikit-learn {run['scikit_learn']}, PyTorch "
        f"{run['torch']} with {run['torch_threads']} threads).",
        "",
        "## How sure the difference is",
        "",
        f"With seed 0 of each, the Transformer's macro-F1 minus the forest's is "
        f"{difference.value:+.3f}, with a 95 % interval of {difference.low:+.3f} to "
        f"{difference.high:+.3f} (2,000 resamples of whole parcels, with all their campaigns). "
        f"Of the {data['parcel_campaigns']} parcel-campaigns, {difference.only_a_right} "
        f"{'is' if difference.only_a_right == 1 else 'are'} right only with the forest and "
        f"{difference.only_b_right} only with the Transformer; the others are right or wrong "
        "with both.",
        "",
        "## The two models",
        "",
        f"- **Random Forest:** the settings of {VERSION} "
        f"({_settings(forest.settings, ('n_estimators', 'max_features', 'min_samples_leaf'))}, "
        f"class weights `{forest.settings.get('class_weight')}`), on the 150 features of each "
        "pixel: 12 monthly values for 12 months and 6 measures of the NDVI curve. Its size is "
        "the nodes of its trees, each a split (a feature and a threshold) or a leaf (the class "
        "shares).",
        "- **Transformer:** each pixel is a sequence of 12 months, each with the same 12 "
        "monthly values the forest gets (the 10 bands, NDVI, and NDWI); the 6 curve measures "
        "are left out, since the Transformer reads the curve itself. A linear layer takes each "
        f"month to {transformer.settings['d_model']} numbers, a learned vector per month marks "
        f"its place in the campaign, {transformer.settings['layers']} encoder layers "
        f"({transformer.settings['heads']} attention heads, feed-forward "
        f"{transformer.settings['feedforward']}, dropout {transformer.settings['dropout']}) "
        "let every month attend to the others, and the mean over the months goes through a "
        f"linear layer to the classes. Trained for {transformer.settings['epochs']} epochs in "
        f"batches of {transformer.settings['batch_size']} with AdamW (weight decay "
        f"{transformer.settings['weight_decay']}) and a one-cycle learning rate up to "
        f"{transformer.settings['learning_rate']}, with class-weighted cross-entropy so every "
        "class counts the same, as with the forest. Inputs are standardized with each training "
        "fold's mean and standard deviation.",
        "",
        "The Transformer's settings were fixed before the first run and not tuned. The "
        "forest's were chosen from 4 settings on these same folds (FR-06), which favors the "
        "forest slightly.",
    ]
    lines += _confusions(forest, transformer)
    return "\n".join(lines) + "\n"


def _by_seed(model: ModelRuns) -> str:
    return ", ".join(f"{run.result.scores.macro_f1:.3f}" for run in model.runs)


def _settings(settings: Mapping[str, Any], keys: tuple[str, ...]) -> str:
    return ", ".join(f"{key} {settings[key]}" for key in keys if key in settings)


def _confusions(forest: ModelRuns, transformer: ModelRuns) -> list[str]:
    lines = [
        "",
        "## Confusion matrices, seed 0",
        "",
        "Rows: labeled class; columns: predicted class; parcel-campaigns.",
    ]
    for model in (forest, transformer):
        matrix = model.runs[0].result.scores.confusion
        names = list(matrix.columns)
        lines += [
            "",
            f"{model.name}:",
            "",
            "| | " + " | ".join(names) + " |",
            "|---|" + "---:|" * len(names),
        ]
        for name, row in matrix.iterrows():
            lines.append(f"| **{name}** | " + " | ".join(str(count) for count in row) + " |")
    return lines
