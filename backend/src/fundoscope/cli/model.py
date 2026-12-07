"""`fundoscope model train`, `model final-test`, and `model compare`: the crop model (FR-06).

`train` trains the crop model on the labeled parcels, and the season-to-date models used by
the valley count (FR-14). `final-test` scores the frozen model once on the partner's
field-verified parcels. `compare` cross-validates the Random Forest against a temporal
Transformer on the same folds (FR-16); it needs PyTorch (`uv run --group transformer`).
"""

from datetime import date, datetime
from pathlib import Path
from typing import Any

from fundoscope.cli.labels import (
    TYPICAL_REQUEST_CREDITS,
    credit_limit,
    default_features_dir,
    default_labels_file,
    download_progress,
)
from fundoscope.config import get_settings
from fundoscope.ingest import LabelError, read_labels
from fundoscope.ml import (
    FOREST,
    GRID,
    MIN_MACRO_F1,
    MONTHS,
    N_FOLDS,
    TARGET_MACRO_F1,
    CrossValidation,
    TrainingError,
)
from fundoscope.pipeline import (
    DONE,
    FIELD_DIR,
    LOG_FILE,
    MODEL_FILE,
    RECORD_FILE,
    SEASON_MONTHS,
    TrainedModel,
    download_field_pixels,
    format_cv_report,
    format_final_report,
    load_final_test,
    load_model_card,
    model_fingerprint,
    plan_final_test,
    score_final_test,
    train_crop_model,
)
from fundoscope.pipeline.parcel_history import CompositeFetcher
from fundoscope.sentinel import CreditBudget


def run_model_train(
    file: Path | None,
    out: Path | None = None,
    report: Path | None = None,
    *,
    features: Path | None = None,
    grid: tuple[dict[str, Any], ...] = GRID,
    forest: dict[str, Any] = FOREST,
    folds: int = N_FOLDS,
    season_months: tuple[int, ...] = SEASON_MONTHS,
) -> int:
    """Train, print the scores, and save the models. Returns the exit code.

    `report`, if given, receives a copy of the cross-validation report (for docs/eval/).
    """
    out = out or default_models_dir()
    print(
        f"Comparing {len(grid)} settings by {folds}-fold cross-validation grouped by parcel "
        "(up to a minute each)..."
    )

    def season_done(months: int, result: CrossValidation) -> None:
        if months == season_months[0]:
            print("Season-to-date models (the chosen setting on the first months only):")
        print(f"  {_months(months)}: macro-F1 {result.scores.macro_f1:.2f}")

    try:
        labels = read_labels(file or default_labels_file())
        trained = train_crop_model(
            labels,
            features or default_features_dir(),
            out,
            grid=grid,
            forest=forest,
            folds=folds,
            season_months=season_months,
            on_result=lambda result: print(f"  {_setting(result, forest)}"),
            on_season=season_done,
        )
    except (LabelError, TrainingError) as exc:
        print(str(exc))
        return 1
    print(format_training(trained, forest))
    if report:
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(format_cv_report(trained.card), encoding="utf-8")
        print(f"Report also saved to {report}.")
    return 0


def run_model_final_test(
    file: Path | None,
    models: Path | None = None,
    report: Path | None = None,
    *,
    used_credits: float | None = None,
    cap: float | None = None,
    dry_run: bool = False,
    again: bool = False,
    features: Path | None = None,
    fetch: CompositeFetcher | None = None,
    today: date | None = None,
    now: datetime | None = None,
) -> int:
    """Score the frozen model on the field-verified parcels. Returns the exit code.

    Once scored, a second run only prints the saved result (and writes the report from it);
    `again` scores once more, and the record keeps every earlier scoring. Downloading the
    field-verified campaigns needs `used_credits` or `cap`, as for the training pixels.
    `report`, if given, receives the Markdown report (for docs/eval/final.md).
    """
    models = models or default_models_dir()
    features = features or default_features_dir()
    saved = load_final_test(models)
    if saved and not again:
        print(format_saved(saved, model_fingerprint(models)))
        _write_report(saved, report)
        return 0
    if not (models / MODEL_FILE).exists():
        print(f"No trained model in {models}: run `fundoscope model train` first.")
        return 1

    try:
        labels = read_labels(file or default_labels_file())
        plan = plan_final_test(labels, features, today or date.today())
    except (LabelError, TrainingError) as exc:
        print(str(exc))
        return 1
    estimate = len(plan.todo) * TYPICAL_REQUEST_CREDITS
    print(
        f"{len(plan.tasks)} field-verified parcel-campaigns on {plan.parcels} parcels: "
        f"{plan.downloaded} already downloaded, {len(plan.todo)} to download "
        f"(about {estimate:,.0f} openEO credits)."
    )
    if plan.narrow:
        narrow = ", ".join(f"{task.parcel_id} {task.campaign}" for task in plan.narrow)
        print(f"Not scored, too narrow (no pixel 15 m inside): {narrow}.")
    if plan.in_progress:
        waiting = ", ".join(f"{task.parcel_id} {task.campaign}" for task in plan.in_progress)
        print(f"Not scored, the campaign isn't over yet: {waiting}.")
    if dry_run:
        return 0
    if plan.todo:
        limit = credit_limit(used_credits, cap)
        if limit is None:
            return 1
        options = {"fetch": fetch} if fetch else {}
        extraction = download_field_pixels(
            plan,
            features,
            CreditBudget(limit),
            on_result=download_progress(len(plan.todo)),
            **options,
        )
        print(f"Downloaded {extraction.count(DONE)} ({extraction.credits:,.1f} openEO credits).")
        if extraction.remaining:
            print(
                f"{extraction.remaining} are still to download (details in "
                f"{features / FIELD_DIR / LOG_FILE}): run the command again."
            )
            return 1

    try:
        record = score_final_test(plan, labels, features, models, now=now or datetime.now())
    except TrainingError as exc:
        print(str(exc))
        return 1
    print(format_final_test(record))
    print(f"Saved in {models / RECORD_FILE}.")
    _write_report(record, report)
    return 0


def run_model_compare(
    file: Path | None,
    models: Path | None = None,
    report: Path | None = None,
    *,
    seeds: int | None = None,
    features: Path | None = None,
) -> int:
    """Cross-validate the forest and the Transformer on the same folds. Returns the exit code.

    The forest uses the saved model's settings. `report`, if given, receives the Markdown
    comparison (for docs/eval/model_comparison.md).
    """
    try:
        from fundoscope.pipeline.compare_models import (
            SEEDS,
            compare_crop_models,
            format_comparison,
        )
    except ModuleNotFoundError as exc:
        if exc.name != "torch":
            raise
        print(
            "The comparison needs PyTorch, which isn't installed by default: run it with "
            "`uv run --group transformer fundoscope model compare`."
        )
        return 1
    models = models or default_models_dir()
    card = load_model_card(models)
    if card is None:
        print(f"No trained model in {models}: run `fundoscope model train` first.")
        return 1
    seeds = seeds or SEEDS
    print(
        f"Cross-validating the Random Forest and the Transformer {seeds} times each on the "
        f"same {N_FOLDS} folds (a few minutes)..."
    )
    try:
        labels = read_labels(file or default_labels_file())
        comparison = compare_crop_models(
            labels,
            features or default_features_dir(),
            card["settings"],
            fingerprint=card["data"]["sha256"],
            seeds=seeds,
            on_run=lambda name, seed, run: print(
                f"  {name}, seed {seed}: macro-F1 {run.result.scores.macro_f1:.3f}"
            ),
        )
    except (LabelError, TrainingError) as exc:
        print(str(exc))
        return 1
    text = format_comparison(comparison)
    print(text)
    if report:
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(text, encoding="utf-8")
        print(f"Report saved to {report}.")
    return 0


def format_final_test(record: dict[str, Any]) -> str:
    """The final test for the terminal: each campaign, then the scores."""
    model = record["model"]
    lines = [
        f"Final test: {record['total']} parcel-campaigns of {record['parcels']} field-verified "
        f"parcels, model {model['version']} trained {model['trained_at'][:10]}."
    ]
    for row in record["scored"]:
        result = "right" if row["correct"] else "WRONG"
        lines.append(
            f"  {row['parcel_id']} {row['campaign']}  {row['crop']} ({row['truth']}) -> "
            f"{row['predicted']} {row['confidence']:.0%}  {result}"
        )
    for row in record["not_scored"]:
        lines.append(f"  {row['parcel_id']} {row['campaign']}  not scored: {row['reason']}")
    low, high = record["interval_95"]
    per_class = ", ".join(f"{name} {value:.2f}" for name, value in record["per_class_f1"].items())
    lines += [
        f"Accuracy: {record['correct']} of {record['total']} ({record['accuracy']:.0%}), "
        f"95 % interval {low:.0%} to {high:.0%}.",
        f"Macro-F1 {record['macro_f1']:.2f} ({per_class}). Cross-validated macro-F1 of the "
        f"same model: {model['cv_macro_f1']:.2f}.",
    ]
    return "\n".join(lines)


def format_saved(record: dict[str, Any], fingerprint: str | None) -> str:
    """A saved final test, and whether the model has changed since."""
    lines = [
        f"The field-verified parcels were already scored on {record['scored_at'][:10]}:",
        format_final_test(record),
        "They are scored once. To score them again, pass --again: the report lists every scoring.",
    ]
    if fingerprint is None:
        lines.append("There is no trained model now.")
    elif fingerprint != record["model"]["sha256"]:
        lines.append("The model has changed since: this result is for the earlier model.")
    return "\n".join(lines)


def _write_report(record: dict[str, Any], report: Path | None) -> None:
    if report:
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(format_final_report(record), encoding="utf-8")
        print(f"Report saved to {report}.")


def default_models_dir() -> Path:
    """models/ at the repo root: git-ignored."""
    return get_settings().models_dir


def format_training(trained: TrainedModel, forest: dict[str, Any] = FOREST) -> str:
    scores = trained.chosen.scores
    if scores.macro_f1 >= TARGET_MACRO_F1:
        verdict = "meets the FR-06 target"
    elif scores.macro_f1 >= MIN_MACRO_F1:
        verdict = "meets the FR-06 minimum, below the target"
    else:
        verdict = "below the FR-06 minimum"
    per_class = ", ".join(
        f"{name} {value:.2f}"
        for name, value in sorted(scores.per_class_f1.items(), key=lambda item: -item[1])
    )
    data = trained.card["data"]
    lines = [
        f"\nChosen: {_setting(trained.chosen, forest)} ({verdict}: at least "
        f"{MIN_MACRO_F1:.2f}, target {TARGET_MACRO_F1:.2f}).",
        f"F1 per class: {per_class}.",
        f"Trained on {data['parcels']} parcels, {data['parcel_campaigns']} parcel-campaigns, "
        f"{data['pixels']:,} pixels. The field-verified parcels were not used.",
    ]
    if trained.season:
        scores = [result.scores.macro_f1 for result in trained.season.values()]
        lines.append(
            f"Season-to-date models: macro-F1 {min(scores):.2f} to {max(scores):.2f} "
            f"({len(scores)} models, {_months(min(trained.season))} to "
            f"{_months(max(trained.season))})."
        )
    lines.append(f"Saved the models, model card, and report in {trained.folder}.")
    return "\n".join(lines)


def _months(months: int) -> str:
    """'Aug' for 1 month, 'Aug-Nov' for 4."""
    first, last = MONTHS[0].capitalize(), MONTHS[months - 1].capitalize()
    return first if months == 1 else f"{first}-{last}"


def _setting(result: CrossValidation, forest: dict[str, Any]) -> str:
    changed = {key: value for key, value in result.settings.items() if forest.get(key) != value}
    described = ", ".join(f"{key}={value}" for key, value in changed.items()) or "defaults"
    return f"{described}: macro-F1 {result.scores.macro_f1:.2f}"
