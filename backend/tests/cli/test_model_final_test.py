import json
import shutil
from datetime import date, datetime
from pathlib import Path

import pytest

import fundoscope.cli
from fundoscope.cli import main
from fundoscope.cli.model import run_model_final_test
from fundoscope.pipeline import MODEL_FILE, RECORD_FILE

TODAY = date(2026, 12, 15)


@pytest.fixture
def inputs(final_test_inputs, tmp_path):
    """(labels file, models folder, features folder), each a fresh copy for the test."""
    labels, models = final_test_inputs
    path = tmp_path / "labels.gpkg"
    labels.to_file(path, layer="labels", driver="GPKG")
    return path, shutil.copytree(models, tmp_path / "models"), tmp_path / "features"


def run(inputs, fetch, *, now=datetime(2026, 12, 15, 10, 30), **options):
    path, models, features = inputs
    return run_model_final_test(
        path, models, features=features, fetch=fetch, today=TODAY, now=now, **options
    )


def test_a_dry_run_only_counts(inputs, field_fetch, capsys):
    assert run(inputs, field_fetch, dry_run=True) == 0

    out = capsys.readouterr().out
    assert (
        "6 field-verified parcel-campaigns on 5 parcels: 0 already downloaded, 5 to download "
        "(about 35 openEO credits)."
    ) in out
    assert "Not scored, too narrow (no pixel 15 m inside): ICA-0997 2024/25." in out
    assert "Not scored, the campaign isn't over yet: ICA-0998 2026/27." in out
    assert field_fetch.calls == []


def test_downloading_needs_a_credit_limit(inputs, field_fetch, capsys):
    assert run(inputs, field_fetch) == 1

    assert "Pass --used-credits N" in capsys.readouterr().out
    assert field_fetch.calls == []


def test_scores_saves_and_writes_the_report(inputs, field_fetch, tmp_path, capsys):
    report = tmp_path / "docs" / "final.md"

    assert run(inputs, field_fetch, cap=100, report=report) == 0

    out = capsys.readouterr().out
    assert "This run may spend up to 100 credits." in out
    assert "[5/5]" in out
    assert "Downloaded 5 (35.0 openEO credits)." in out
    assert (
        "Final test: 5 parcel-campaigns of 4 field-verified parcels, model rf_v1 trained "
        "2026-11-23."
    ) in out
    assert "  ICA-0995 2023/24  paprika (other annual crops) -> grape" in out
    assert out.count("WRONG") == 2
    assert "  ICA-0997 2024/25  not scored: too narrow: no pixel 15 m inside" in out
    assert "Accuracy: 3 of 5 (60%), 95 % interval 23% to 88%." in out
    assert "Cross-validated macro-F1 of the same model: 0.94." in out
    assert f"Saved in {inputs[1] / RECORD_FILE}." in out
    assert report.read_text(encoding="utf-8").startswith("# Final test on the field-verified")


def test_a_saved_result_is_shown_instead_of_scoring_again(inputs, field_fetch, tmp_path, capsys):
    run(inputs, field_fetch, cap=100)
    capsys.readouterr()
    field_fetch.calls.clear()
    report = tmp_path / "final.md"

    assert run(inputs, field_fetch, cap=100, report=report) == 0

    out = capsys.readouterr().out
    assert "The field-verified parcels were already scored on 2026-12-15:" in out
    assert "Accuracy: 3 of 5 (60%)" in out
    assert "pass --again" in out
    assert "changed" not in out
    assert field_fetch.calls == []
    assert "Accuracy: 3 of 5" in report.read_text(encoding="utf-8")


def test_again_scores_once_more_without_downloading(inputs, field_fetch, capsys):
    run(inputs, field_fetch, cap=100)
    field_fetch.calls.clear()

    assert run(inputs, field_fetch, again=True, now=datetime(2026, 12, 16, 9, 0)) == 0

    out = capsys.readouterr().out
    assert "5 already downloaded, 0 to download" in out
    assert field_fetch.calls == []
    record = json.loads((inputs[1] / RECORD_FILE).read_text(encoding="utf-8"))
    assert record["scored_at"] == "2026-12-16T09:00:00"
    assert [item["scored_at"] for item in record["earlier"]] == ["2026-12-15T10:30:00"]


def test_a_saved_result_says_when_the_model_changed(inputs, field_fetch, capsys):
    run(inputs, field_fetch, cap=100)
    (inputs[1] / MODEL_FILE).write_bytes(b"retrained")

    run(inputs, field_fetch)

    assert "The model has changed since" in capsys.readouterr().out


def test_a_saved_result_says_when_the_model_is_gone(inputs, field_fetch, capsys):
    run(inputs, field_fetch, cap=100)
    (inputs[1] / MODEL_FILE).unlink()

    assert run(inputs, field_fetch) == 0

    assert "There is no trained model now." in capsys.readouterr().out


def test_nothing_is_downloaded_without_a_model(inputs, field_fetch, capsys):
    (inputs[1] / MODEL_FILE).unlink()

    assert run(inputs, field_fetch, cap=100) == 1

    assert "No trained model in" in capsys.readouterr().out
    assert field_fetch.calls == []


def test_an_unreadable_labels_file_is_reported(inputs, field_fetch, tmp_path, capsys):
    broken = (tmp_path / "missing.gpkg", *inputs[1:])

    assert run(broken, field_fetch, cap=100) == 1

    assert "Can't read layer 'labels'" in capsys.readouterr().out


def test_failed_downloads_stop_before_scoring(inputs, make_campaign_composites, capsys):
    failing = make_campaign_composites(fail={"2024-08-01": 99, "2023-08-01": 99})

    assert run(inputs, failing, cap=100) == 1

    assert "still to download" in capsys.readouterr().out
    assert not (inputs[1] / RECORD_FILE).exists()


def test_a_scoring_problem_is_reported(inputs, make_campaign_composites, capsys):
    cloudy = make_campaign_composites(cloudy=("2023-08-01", "2024-08-01", "2025-08-01"))

    assert run(inputs, cloudy, cap=100) == 1

    assert "No field-verified campaign has clear pixels" in capsys.readouterr().out


def test_main_runs_the_final_test(monkeypatch):
    received = []

    def fake(*args, **options):
        received.append((args, options))
        return 0

    monkeypatch.setattr(fundoscope.cli, "run_model_final_test", fake)

    assert main(["model", "final-test"]) == 0
    assert main(
        ["model", "final-test", "x.gpkg", "--models", "m", "--report", "r.md", "--cap", "50",
         "--used-credits", "120", "--dry-run", "--again"]
    ) == 0  # fmt: skip

    defaults = {"used_credits": None, "cap": None, "dry_run": False, "again": False}
    assert received == [
        ((None, None, None), defaults),
        (
            (Path("x.gpkg"), Path("m"), Path("r.md")),
            {"used_credits": 120.0, "cap": 50.0, "dry_run": True, "again": True},
        ),
    ]
