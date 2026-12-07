import numpy as np
import pandas as pd
import pytest

pytest.importorskip("torch")

from fundoscope.ml import FEATURE_COLUMNS, MONTHS  # noqa: E402
from fundoscope.ml.features import MONTHLY_VARIABLES  # noqa: E402
from fundoscope.ml.transformer import (  # noqa: E402
    TRANSFORMER,
    fit_transformer,
    sequence_columns,
    sequences,
)

SMALL = TRANSFORMER | {"d_model": 16, "heads": 2, "feedforward": 32, "epochs": 40, "batch_size": 16}


def curves(per_class=40, seed=0):
    """Sequences (pixel, month, value) whose NDVI curve tells the class apart.

    "early" peaks in October, "late" in April, "bare" stays low; every other value is noise.
    """
    rng = np.random.default_rng(seed)
    month = np.arange(len(MONTHS))
    shapes = {
        "early": np.exp(-((month - 2) ** 2) / 4),
        "late": np.exp(-((month - 8) ** 2) / 4),
        "bare": np.zeros(len(MONTHS)),
    }
    x, y = [], []
    for name, shape in shapes.items():
        for _ in range(per_class):
            values = rng.normal(0.2, 0.05, (len(MONTHS), len(MONTHLY_VARIABLES)))
            values[:, MONTHLY_VARIABLES.index("ndvi")] = 0.1 + 0.7 * shape + rng.normal(0, 0.03)
            x.append(values)
            y.append(name)
    return np.array(x, np.float32), np.array(y)


def test_sequences_are_month_by_month():
    # each feature's value encodes its variable and month: 100 * variable + month
    row = {
        f"{variable}_{month}": 100 * v + m
        for v, variable in enumerate(MONTHLY_VARIABLES)
        for m, month in enumerate(MONTHS)
    }
    table = pd.DataFrame([row | {"ndvi_peak": -1.0}])

    x = sequences(table)

    assert x.shape == (1, 12, 12)
    assert x[0, 0, 0] == 0  # B02 in August
    assert x[0, 3, MONTHLY_VARIABLES.index("ndvi")] == 100 * 10 + 3  # NDVI in November
    assert x[0, 11, 11] == 100 * 11 + 11  # NDWI in July
    assert set(sequence_columns()) == set(FEATURE_COLUMNS[:144])


def test_learns_classes_from_the_shape_of_the_curve():
    x, y = curves()
    test_x, test_y = curves(per_class=10, seed=1)

    model = fit_transformer(x, y, SMALL)
    probabilities = model.predict_proba(test_x)

    assert list(model.classes_) == ["bare", "early", "late"]
    assert probabilities.shape == (30, 3)
    np.testing.assert_allclose(probabilities.sum(axis=1), 1, rtol=1e-6)
    predicted = model.classes_[probabilities.argmax(axis=1)]
    assert (predicted == test_y).mean() >= 0.9


def test_the_same_seed_gives_the_same_model():
    x, y = curves(per_class=10)

    first = fit_transformer(x, y, SMALL | {"epochs": 3}).predict_proba(x)
    again = fit_transformer(x, y, SMALL | {"epochs": 3}).predict_proba(x)
    other = fit_transformer(x, y, SMALL | {"epochs": 3, "random_state": 1}).predict_proba(x)

    np.testing.assert_allclose(first, again, atol=1e-6)
    assert not np.allclose(first, other, atol=1e-3)


def test_the_default_network_is_lightweight():
    x, y = curves(per_class=2)

    model = fit_transformer(x, y, TRANSFORMER | {"epochs": 1})

    # 12 -> 64 embedding, 12 month vectors, 2 layers of attention and feed-forward, 3 classes
    assert model.parameters == sum(w.numel() for w in model.network.parameters())
    assert 50_000 < model.parameters < 100_000


def test_inputs_are_standardized_with_the_training_pixels():
    x, y = curves(per_class=5)
    x[:, :, 0] = 7.0  # a value that never changes doesn't divide by zero

    model = fit_transformer(x, y, SMALL | {"epochs": 1})

    assert model.std[0] == 1.0
    assert np.isfinite(model.predict_proba(x)).all()
