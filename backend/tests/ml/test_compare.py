import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import f1_score

from fundoscope.ml import FEATURE_COLUMNS, cross_validate, training_table
from fundoscope.ml.compare import (
    _macro_f1,
    forest_nodes,
    paired_difference,
    timed_cross_validation,
)
from fundoscope.ml.train_rf import NOT_FEATURES

SMALL_FOREST = {"n_estimators": 10, "random_state": 0, "n_jobs": 1}
LEVELS = {"grape": 0.0, "onion": 0.3, "fallow": 0.6}


def table(parcels_per_crop=15, pixels=4):
    """A training table whose features depend on the crop, with some overlap between crops."""
    rng = np.random.default_rng(0)
    rows, labels, number = [], [], 0
    for crop, level in LEVELS.items():
        for _ in range(parcels_per_crop):
            number += 1
            parcel_id = f"ARE-{number:04d}"
            labels.append({"parcel_id": parcel_id, "crop": crop})
            for _ in range(pixels):
                values = level + rng.normal(0, 0.25, len(FEATURE_COLUMNS))
                rows.append(
                    {"parcel_id": parcel_id, "campaign": "2024/25"}
                    | dict(zip(FEATURE_COLUMNS, values, strict=True))
                )
    return training_table(pd.DataFrame(rows), pd.DataFrame(labels))


def forest(x, y):
    return RandomForestClassifier(**SMALL_FOREST).fit(x, y)


def test_scores_exactly_like_the_forest_cross_validation():
    data = table()
    inputs = data.drop(columns=NOT_FEATURES).to_numpy()

    timed = timed_cross_validation(data, inputs, forest, forest_nodes, SMALL_FOREST)
    plain = cross_validate(data, SMALL_FOREST)

    pd.testing.assert_frame_equal(timed.result.predictions, plain.predictions)
    assert timed.result.scores.macro_f1 == plain.scores.macro_f1
    assert timed.result.settings == SMALL_FOREST


def test_times_and_sizes_every_fold():
    data = table()
    inputs = data.drop(columns=NOT_FEATURES).to_numpy()
    sizes = []

    def size(model):
        sizes.append(forest_nodes(model))
        return sizes[-1]

    timed = timed_cross_validation(data, inputs, forest, size, SMALL_FOREST)

    assert len(timed.train_seconds) == 5
    assert all(seconds > 0 for seconds in timed.train_seconds)
    assert timed.predict_ms_per_1000 > 0
    assert timed.parameters == round(np.mean(sizes))


def test_other_inputs_follow_the_rows_of_the_table():
    data = table()
    # the same features as a (pixel, 2, 75) array: a model reads whatever shape it wants
    inputs = data.drop(columns=NOT_FEATURES).to_numpy().reshape(len(data), 2, 75)

    def flat_forest(x, y):
        model = forest(x.reshape(len(x), -1), y)
        return type("Flat", (), {
            "classes_": model.classes_,
            "predict_proba": lambda self, x: model.predict_proba(x.reshape(len(x), -1)),
        })()  # fmt: skip

    timed = timed_cross_validation(data, inputs, flat_forest, lambda model: 0, {})

    assert timed.result.scores.macro_f1 == cross_validate(data, SMALL_FOREST).scores.macro_f1


def predictions(truth, predicted, parcels=None):
    parcels = parcels or [f"ARE-{i:04d}" for i in range(len(truth))]
    index = pd.MultiIndex.from_arrays([parcels, ["2024/25"] * len(truth)])
    index.names = ["parcel_id", "campaign"]
    return pd.DataFrame({"truth": truth, "crop_class": predicted}, index=index)


def test_the_same_predictions_differ_by_nothing():
    a = predictions(["grape", "onion", "grape", "onion"], ["grape", "grape", "grape", "onion"])

    difference = paired_difference(a, a.copy(), ["grape", "onion"], resamples=200)

    assert (difference.value, difference.low, difference.high) == (0, 0, 0)
    assert (difference.only_a_right, difference.only_b_right) == (0, 0)


def test_counts_who_is_right_and_how_sure_the_difference_is():
    truth = ["grape"] * 10 + ["onion"] * 10
    a = predictions(truth, ["grape"] * 20)  # every onion wrong
    b = predictions(truth, truth[:-1] + ["grape"])  # one onion wrong

    difference = paired_difference(a, b, ["grape", "onion"], resamples=500)

    assert difference.value == pytest.approx(
        f1_score(truth, b["crop_class"], average="macro")
        - f1_score(truth, a["crop_class"], average="macro", zero_division=0)
    )
    assert 0 < difference.low <= difference.value <= difference.high
    assert (difference.only_a_right, difference.only_b_right) == (0, 9)


def test_a_parcel_is_resampled_with_all_its_campaigns():
    # one parcel, two campaigns: a resample has both or neither
    a = predictions(["grape", "grape"], ["grape", "onion"], parcels=["ARE-0001", "ARE-0001"])
    a.index = pd.MultiIndex.from_tuples(
        [("ARE-0001", "2023/24"), ("ARE-0001", "2024/25")], names=["parcel_id", "campaign"]
    )

    difference = paired_difference(a, a, ["grape", "onion"], resamples=50)

    assert difference.low == difference.high == 0


def test_macro_f1_matches_scikit_learn():
    rng = np.random.default_rng(3)
    truth, predicted = rng.integers(0, 4, 200), rng.integers(0, 4, 200)
    predicted[predicted == 3] = 2  # class 3 is never predicted

    assert _macro_f1(truth, predicted, 5) == pytest.approx(
        f1_score(truth, predicted, labels=range(5), average="macro", zero_division=0)
    )
