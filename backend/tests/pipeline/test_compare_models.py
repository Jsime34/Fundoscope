import pytest

pytest.importorskip("torch")

from fundoscope.ml import training_table  # noqa: E402
from fundoscope.ml.transformer import TRANSFORMER  # noqa: E402
from fundoscope.pipeline import extraction_tasks, load_training_pixels  # noqa: E402
from fundoscope.pipeline.compare_models import (  # noqa: E402
    SWITCH_MARGIN,
    compare_crop_models,
    format_comparison,
)
from fundoscope.pipeline.train_model import table_fingerprint  # noqa: E402

SMALL_FOREST = {
    "n_estimators": 10,
    "class_weight": "balanced_subsample",
    "max_features": "sqrt",
    "min_samples_leaf": 5,
    "random_state": 0,
    "n_jobs": 1,
}
SMALL_TRANSFORMER = TRANSFORMER | {"d_model": 16, "heads": 2, "feedforward": 32, "epochs": 2}


@pytest.fixture(scope="module")
def compared(training_inputs):
    labels, features = training_inputs
    table = training_table(load_training_pixels(extraction_tasks(labels), features), labels)
    seen = []
    comparison = compare_crop_models(
        labels,
        features,
        SMALL_FOREST,
        fingerprint=table_fingerprint(table),
        transformer_settings=SMALL_TRANSFORMER,
        seeds=2,
        on_run=lambda name, seed, run: seen.append((name, seed, run)),
    )
    return comparison, seen


def test_both_models_run_once_per_seed_on_the_same_pixels(compared):
    comparison, seen = compared

    assert [(name, seed) for name, seed, _ in seen] == [
        ("Random Forest", 0), ("Random Forest", 1), ("Transformer", 0), ("Transformer", 1),
    ]  # fmt: skip
    assert [run.result.settings["random_state"] for run in comparison.forest.runs] == [0, 1]
    assert comparison.forest.settings == SMALL_FOREST
    assert comparison.transformer.settings == SMALL_TRANSFORMER
    assert comparison.data["same_as_model"] is True
    assert comparison.data["parcels"] == 149
    forest = comparison.forest.runs[0].result.predictions
    transformer = comparison.transformer.runs[0].result.predictions
    assert forest.index.equals(transformer.index)
    assert (forest["truth"] == transformer["truth"]).all()


def test_reports_the_numbers_the_requirement_asks_for(compared):
    comparison, _ = compared
    forest, transformer = comparison.forest, comparison.transformer

    assert forest.macro_f1 == 1.0  # grape green, fallow bare: easy
    assert set(forest.per_class_f1) == set(transformer.per_class_f1) == {"fallow/bare", "grape"}
    assert forest.train_seconds > 0 and transformer.train_seconds > 0
    assert forest.predict_ms_per_1000 > 0 and transformer.predict_ms_per_1000 > 0
    assert forest.parameters > 0 and transformer.parameters > 0
    assert comparison.switch is (transformer.macro_f1 >= forest.macro_f1 + SWITCH_MARGIN)


def test_the_forest_stays_unless_the_transformer_is_clearly_better(compared):
    comparison, _ = compared

    text = format_comparison(comparison)

    assert not comparison.switch  # the forest is already perfect
    assert "**Result: the Random Forest stays the crop model.**" in text
    assert "uv run --group transformer fundoscope model compare" in text
    assert "They are exactly the training pixels of rf_v1" in text
    for row in ("| **Macro-F1** |", "| F1 grape (", "| Training time, one fold |",
                "| Prediction time, 1,000 pixels |", "| Parameters |"):  # fmt: skip
        assert row in text
    assert "## Confusion matrices, seed 0" in text


def test_says_when_the_pixels_are_not_the_saved_models(training_inputs):
    labels, features = training_inputs

    comparison = compare_crop_models(
        labels,
        features,
        SMALL_FOREST,
        fingerprint="something else",
        transformer_settings=SMALL_TRANSFORMER | {"epochs": 1},
        seeds=1,
    )

    assert comparison.data["same_as_model"] is False
    assert "**They are not exactly the training pixels of rf_v1**" in format_comparison(comparison)
