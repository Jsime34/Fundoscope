import json
import sys
from pathlib import Path

import pytest

import fundoscope.cli
from fundoscope.cli import main
from fundoscope.cli.model import run_model_compare

SMALL_FOREST = {
    "n_estimators": 10,
    "class_weight": "balanced_subsample",
    "max_features": "sqrt",
    "min_samples_leaf": 5,
    "random_state": 0,
    "n_jobs": 1,
}


def test_main_runs_the_comparison(monkeypatch):
    received = []
    monkeypatch.setattr(
        fundoscope.cli,
        "run_model_compare",
        lambda *args, **options: received.append((args, options)) or 0,
    )

    assert main(["model", "compare"]) == 0
    assert main(["model", "compare", "x.gpkg", "--report", "r.md", "--seeds", "1"]) == 0

    assert received == [
        ((None, None, None), {"seeds": None}),
        ((Path("x.gpkg"), None, Path("r.md")), {"seeds": 1}),
    ]


def test_without_pytorch_it_says_how_to_install_it(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "torch", None)  # import torch fails
    monkeypatch.delitem(sys.modules, "fundoscope.pipeline.compare_models", raising=False)
    monkeypatch.delitem(sys.modules, "fundoscope.ml.transformer", raising=False)

    assert run_model_compare(None) == 1

    assert "uv run --group transformer fundoscope model compare" in capsys.readouterr().out


def test_without_a_trained_model_it_says_to_train_first(tmp_path, capsys):
    pytest.importorskip("torch")

    assert run_model_compare(None, tmp_path) == 1

    assert "No trained model" in capsys.readouterr().out


def test_compares_with_the_saved_models_settings_and_saves_the_report(
    monkeypatch, tmp_path, training_inputs, capsys
):
    pytest.importorskip("torch")
    import fundoscope.pipeline.compare_models as compare_models
    from fundoscope.ml.transformer import TRANSFORMER

    small = TRANSFORMER | {"d_model": 16, "heads": 2, "feedforward": 32, "epochs": 2}
    original = compare_models.compare_crop_models
    monkeypatch.setattr(
        compare_models,
        "compare_crop_models",
        lambda *args, **options: original(*args, transformer_settings=small, **options),
    )
    labels, features = training_inputs
    path = tmp_path / "labels.gpkg"
    labels.to_file(path, layer="labels", driver="GPKG")
    models = tmp_path / "models"
    models.mkdir()
    card = {"settings": SMALL_FOREST, "data": {"sha256": "not these pixels"}}
    (models / "model_card.json").write_text(json.dumps(card), encoding="utf-8")
    report = tmp_path / "docs" / "model_comparison.md"

    code = run_model_compare(path, models, report, seeds=1, features=features)

    printed = capsys.readouterr().out
    assert code == 0
    assert "  Random Forest, seed 0: macro-F1 1.000" in printed
    assert "  Transformer, seed 0: macro-F1 " in printed
    assert "the Random Forest stays the crop model" in printed
    assert report.read_text(encoding="utf-8").startswith("# Random Forest against a temporal")
    assert f"Report saved to {report}." in printed
