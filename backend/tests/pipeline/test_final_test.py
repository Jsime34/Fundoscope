import json
import shutil
from datetime import date, datetime

import pandas as pd
import pytest

from fundoscope.ml import MAX_PIXELS_PER_SAMPLE, TrainingError
from fundoscope.pipeline import (
    CARD_FILE,
    FIELD_DIR,
    MODEL_FILE,
    download_field_pixels,
    format_final_report,
    load_final_test,
    model_fingerprint,
    plan_final_test,
    score_final_test,
    wilson_interval,
)
from fundoscope.sentinel import CreditBudget

TODAY = date(2026, 12, 15)
SCORED_AT = datetime(2026, 12, 15, 10, 30)


@pytest.fixture
def models(final_test_inputs, tmp_path):
    """A copy of the trained model's folder: scoring writes its record there."""
    return shutil.copytree(final_test_inputs[1], tmp_path / "models")


@pytest.fixture
def labels(final_test_inputs):
    return final_test_inputs[0]


def downloaded(labels, features, fetch):
    plan = plan_final_test(labels, features, TODAY)
    download_field_pixels(plan, features, CreditBudget(1_000), fetch=fetch)
    return plan_final_test(labels, features, TODAY)


def keys(tasks):
    return [(task.parcel_id, task.campaign) for task in tasks]


def test_plans_the_finished_campaigns_of_the_field_verified_labels(labels, tmp_path):
    plan = plan_final_test(labels, tmp_path, TODAY)

    assert keys(plan.tasks) == [
        ("ICA-0999", "2024/25"),
        ("ICA-0995", "2023/24"),
        ("ICA-0995", "2024/25"),
        ("ICA-0996", "2024/25"),
        ("ICA-0997", "2024/25"),
        ("ICA-0998", "2025/26"),
    ]
    assert keys(plan.in_progress) == [("ICA-0998", "2026/27")]
    assert keys(plan.narrow) == [("ICA-0997", "2024/25")]
    assert len(plan.todo) == 5  # the narrow parcel is never downloaded
    assert (plan.parcels, plan.downloaded) == (5, 0)


def test_labels_that_fail_the_check_are_refused(labels, tmp_path):
    broken = labels.copy()
    broken.loc[broken["parcel_id"] == "ICA-0995", "crop"] = "banana"

    with pytest.raises(TrainingError, match="labels check"):
        plan_final_test(broken, tmp_path, TODAY)


def test_downloads_every_interior_pixel_once(labels, tmp_path, field_fetch):
    plan = downloaded(labels, tmp_path, field_fetch)

    assert len(field_fetch.calls) == 5
    assert (plan.todo, plan.downloaded) == ([], 5)
    saved = pd.read_csv(tmp_path / FIELD_DIR / "pixels" / "ICA-0999_2024-25.csv")
    assert len(saved) > MAX_PIXELS_PER_SAMPLE  # training keeps 50; the final test keeps all


def test_scores_each_campaign_as_the_report_predicts_it(labels, models, tmp_path, field_fetch):
    plan = downloaded(labels, tmp_path, field_fetch)

    record = score_final_test(plan, labels, tmp_path, models, now=SCORED_AT)

    assert {(row["parcel_id"], row["campaign"]): row["predicted"] for row in record["scored"]} == {
        ("ICA-0999", "2024/25"): "grape",
        ("ICA-0995", "2023/24"): "grape",
        ("ICA-0995", "2024/25"): "grape",
        ("ICA-0996", "2024/25"): "fallow/bare",
        ("ICA-0998", "2025/26"): "grape",
    }
    paprika = record["scored"][1]
    assert (paprika["crop"], paprika["truth"], paprika["correct"]) == (
        "paprika",
        "other annual crops",
        False,
    )
    assert all(row["pixels"] > MAX_PIXELS_PER_SAMPLE for row in record["scored"])
    assert all(0.5 < row["confidence"] <= 1 for row in record["scored"])
    narrow = {"parcel_id": "ICA-0997", "campaign": "2024/25"}
    assert record["not_scored"] == [narrow | {"reason": "too narrow: no pixel 15 m inside"}]
    assert record["in_progress"] == [{"parcel_id": "ICA-0998", "campaign": "2026/27"}]
    assert (record["correct"], record["total"], record["accuracy"], record["parcels"]) == (
        3,
        5,
        0.6,
        4,
    )
    assert record["interval_95"] == [round(value, 4) for value in wilson_interval(3, 5)]


def test_the_scores_cover_the_classes_of_the_records_and_the_predictions(
    labels, models, tmp_path, field_fetch
):
    record = score_final_test(
        downloaded(labels, tmp_path, field_fetch), labels, tmp_path, models, now=SCORED_AT
    )

    assert record["confusion"] == {
        "labeled_rows_predicted_columns": ["fallow/bare", "grape", "other annual crops"],
        "matrix": [[1, 0, 0], [0, 2, 0], [0, 2, 0]],
    }
    assert record["per_class_f1"] == {
        "fallow/bare": 1.0,
        "grape": pytest.approx(0.6667),
        "other annual crops": 0.0,
    }
    assert record["macro_f1"] == pytest.approx(0.5556)


def test_the_record_is_saved_with_the_model_fingerprint(labels, models, tmp_path, field_fetch):
    record = score_final_test(
        downloaded(labels, tmp_path, field_fetch), labels, tmp_path, models, now=SCORED_AT
    )

    assert load_final_test(models) == record
    assert record["scored_at"] == "2026-12-15T10:30:00"
    assert record["model"] == {
        "file": MODEL_FILE,
        "version": "rf_v1",
        "trained_at": "2026-11-23T20:47:12",
        "sha256": model_fingerprint(models),
        "classes": ["fallow/bare", "grape"],
        "cv_macro_f1": 0.94,
    }
    assert len(record["model"]["sha256"]) == 64
    assert record["earlier"] == []


def test_scoring_again_keeps_the_earlier_result(labels, models, tmp_path, field_fetch):
    plan = downloaded(labels, tmp_path, field_fetch)
    first = score_final_test(plan, labels, tmp_path, models, now=SCORED_AT)

    second = score_final_test(plan, labels, tmp_path, models, now=datetime(2026, 12, 16, 9, 0))

    assert second["earlier"] == [
        {
            "scored_at": "2026-12-15T10:30:00",
            "model_sha256": first["model"]["sha256"],
            "model_trained_at": "2026-11-23T20:47:12",
            "correct": 3,
            "total": 5,
        }
    ]
    third = score_final_test(plan, labels, tmp_path, models, now=datetime(2026, 12, 17, 9, 0))
    assert [item["scored_at"][:10] for item in third["earlier"]] == ["2026-12-15", "2026-12-16"]


def test_a_merged_class_counts_as_its_broader_class(labels, models, tmp_path, field_fetch):
    card = json.loads((models / CARD_FILE).read_text(encoding="utf-8"))
    card["merged_classes"] = {"other annual crops": "grape"}
    (models / CARD_FILE).write_text(json.dumps(card), encoding="utf-8")

    record = score_final_test(
        downloaded(labels, tmp_path, field_fetch), labels, tmp_path, models, now=SCORED_AT
    )

    assert record["scored"][1]["truth"] == "grape"
    assert record["correct"] == 5


def test_needs_a_trained_model(labels, tmp_path, field_fetch):
    plan = downloaded(labels, tmp_path, field_fetch)

    with pytest.raises(TrainingError, match="fundoscope model train"):
        score_final_test(plan, labels, tmp_path, tmp_path / "no-models", now=SCORED_AT)


def test_every_campaign_must_be_downloaded_first(labels, models, tmp_path):
    plan = plan_final_test(labels, tmp_path, TODAY)

    with pytest.raises(TrainingError, match="5 field-verified parcel-campaigns aren't downloaded"):
        score_final_test(plan, labels, tmp_path, models, now=SCORED_AT)


def test_a_test_without_clear_pixels_is_refused(labels, models, tmp_path, make_campaign_composites):
    cloudy = make_campaign_composites(cloudy=("2023-08-01", "2024-08-01", "2025-08-01"))
    plan = downloaded(labels, tmp_path, cloudy)

    with pytest.raises(TrainingError, match="No field-verified campaign has clear pixels"):
        score_final_test(plan, labels, tmp_path, models, now=SCORED_AT)
    assert load_final_test(models) is None


def test_no_record_and_no_model_give_none(tmp_path):
    assert load_final_test(tmp_path) is None
    assert model_fingerprint(tmp_path) is None


@pytest.mark.parametrize(
    ("right", "total", "low", "high"),
    [(4, 4, 0.5101, 1.0), (0, 4, 0.0, 0.4899), (2, 4, 0.1500, 0.8500), (3, 5, 0.2307, 0.8824)],
)
def test_the_wilson_interval(right, total, low, high):
    assert wilson_interval(right, total) == (
        pytest.approx(low, abs=1e-4),
        pytest.approx(high, abs=1e-4),
    )


def test_the_report_is_written_from_the_record(labels, models, tmp_path, field_fetch):
    plan = downloaded(labels, tmp_path, field_fetch)
    score_final_test(plan, labels, tmp_path, models, now=SCORED_AT)
    record = score_final_test(plan, labels, tmp_path, models, now=datetime(2026, 12, 16, 9, 0))

    report = format_final_report(record)

    sha = record["model"]["sha256"][:12]
    assert report.startswith("# Final test on the field-verified parcels\n")
    assert "Scored on 2026-12-16 with the frozen model rf_v1 (trained 2026-11-23" in report
    assert f"`{sha}`" in report
    assert (
        "**Accuracy: 3 of 5 parcel-campaigns (60%)**, on 4 parcels; 95 % interval 23% to 88% "
        "(Wilson). For comparison, the model's cross-validated macro-F1 on the labeled parcels "
        "is 0.94."
    ) in " ".join(report.split())
    assert "| ICA-0995 | 2023/24 | paprika | other annual crops | grape |" in report
    assert "| ICA-0996 | 2024/25 | fallow | fallow/bare | fallow/bare |" in report
    assert report.count("| wrong |") == 2
    assert "| | fallow/bare | grape | other annual crops |" in report
    assert "| **other annual crops** | 0 | 2 | 0 |" in report
    assert "each one moves the accuracy by 20%" in report
    assert "The model has no class other annual crops" in report
    assert "Not scored: ICA-0997 2024/25 (too narrow: no pixel 15 m inside)." in report
    assert "isn't over yet: ICA-0998 2026/27." in report
    assert f"Scored 2 times; this is the latest. Earlier: 2026-12-15, model `{sha}`: 3 of 5." in (
        " ".join(report.split())
    )


def test_a_first_report_lists_no_earlier_scoring(labels, models, tmp_path, field_fetch):
    record = score_final_test(
        downloaded(labels, tmp_path, field_fetch), labels, tmp_path, models, now=SCORED_AT
    )
    record |= {"not_scored": [], "in_progress": []}

    report = format_final_report(record)

    assert "Scored 2 times" not in report
    assert "Not scored" not in report
