"""Compare crop models on the same folds (FR-16): scores, times, and size.

`timed_cross_validation` scores any classifier exactly as `cross_validate` scores the Random
Forest (the same grouped folds, the same unit: the parcel-campaign's class with the highest
mean pixel probability) and also times training and prediction. `paired_difference` says
how sure a difference in macro-F1 is, by resampling whole parcels.
"""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from fundoscope.ml.evaluate import parcel_prediction, score
from fundoscope.ml.train_rf import KEY, N_FOLDS, CrossValidation, grouped_folds


class Classifier(Protocol):
    """A trained model: scikit-learn's classifiers and `TemporalTransformer` both qualify."""

    classes_: Any

    def predict_proba(self, x: Any) -> NDArray[np.floating]: ...


@dataclass(frozen=True)
class TimedCrossValidation:
    """A cross-validation, with how long the model took and how big it is.

    Attributes:
        result: scores and predictions, as `cross_validate` gives them.
        train_seconds: training time of each fold.
        predict_ms_per_1000: milliseconds to predict 1,000 pixels, over every fold's test
            pixels.
        parameters: the size of the model, as `size` counts it, averaged over the folds.
    """

    result: CrossValidation
    train_seconds: tuple[float, ...]
    predict_ms_per_1000: float
    parameters: int


def timed_cross_validation(
    table: pd.DataFrame,
    inputs: NDArray[Any],
    train: Callable[[NDArray[Any], NDArray[Any]], Classifier],
    size: Callable[[Classifier], int],
    settings: dict[str, Any],
    folds: int = N_FOLDS,
) -> TimedCrossValidation:
    """Score a model on `grouped_folds(table)`, timing each fold.

    Args:
        table: a training table (`training_table`): it sets the folds and the classes.
        inputs: what the model reads, one row per row of `table` (any shape after that).
        train: trains a model on (inputs, classes).
        size: how many parameters a trained model has.
        settings: recorded with the result.
    """
    classes = sorted(table["target"].unique())
    target = table["target"].to_numpy()
    probabilities = np.zeros((len(table), len(classes)))
    train_seconds, predict_seconds, sizes = [], 0.0, []
    for train_rows, test_rows in grouped_folds(table, folds):
        start = time.perf_counter()
        model = train(inputs[train_rows], target[train_rows])
        train_seconds.append(time.perf_counter() - start)
        start = time.perf_counter()
        predicted = model.predict_proba(inputs[test_rows])
        predict_seconds += time.perf_counter() - start
        columns = [classes.index(name) for name in model.classes_]
        probabilities[np.ix_(test_rows, columns)] = predicted
        sizes.append(size(model))
    pixels = pd.DataFrame(
        probabilities, columns=classes, index=pd.MultiIndex.from_frame(table[KEY])
    )
    predictions = parcel_prediction(pixels)
    predictions.insert(0, "truth", table.groupby(KEY)["target"].first())
    scores = score(predictions["truth"], predictions["crop_class"], classes)
    return TimedCrossValidation(
        CrossValidation(dict(settings), scores, predictions),
        tuple(train_seconds),
        1_000_000 * predict_seconds / len(table),  # ms per 1,000 pixels
        round(float(np.mean(sizes))),
    )


def forest_nodes(model: Classifier) -> int:
    """The size of a Random Forest: the nodes of all its trees (each a split or a leaf)."""
    return sum(tree.tree_.node_count for tree in model.estimators_)  # type: ignore[attr-defined]


@dataclass(frozen=True)
class Difference:
    """Macro-F1 of model B minus model A, with a 95 % interval from resampling parcels."""

    value: float
    low: float
    high: float
    only_a_right: int
    only_b_right: int


def paired_difference(
    a: pd.DataFrame,
    b: pd.DataFrame,
    classes: Sequence[str],
    resamples: int = 2000,
    seed: int = 0,
) -> Difference:
    """How much better B is than A, on the same parcel-campaigns.

    Args:
        a, b: predictions (`CrossValidation.predictions`) of the same parcel-campaigns.
        classes: the classes scored.
        resamples: bootstrap samples. Each draws whole parcels with replacement, with all
            their campaigns, since a parcel's campaigns aren't independent.
        seed: for the resampling.
    """
    b = b.loc[a.index]
    code = {name: number for number, name in enumerate(classes)}
    truth = a["truth"].map(code).to_numpy()
    first = a["crop_class"].map(code).to_numpy()
    second = b["crop_class"].map(code).to_numpy()
    parcels = a.index.get_level_values("parcel_id").to_numpy()
    rows = [np.flatnonzero(parcels == parcel) for parcel in pd.unique(parcels)]
    rng = np.random.default_rng(seed)
    differences = []
    for _ in range(resamples):
        chosen = np.concatenate([rows[i] for i in rng.integers(0, len(rows), len(rows))])
        differences.append(
            _macro_f1(truth[chosen], second[chosen], len(classes))
            - _macro_f1(truth[chosen], first[chosen], len(classes))
        )
    low, high = np.percentile(differences, [2.5, 97.5])
    return Difference(
        value=_macro_f1(truth, second, len(classes)) - _macro_f1(truth, first, len(classes)),
        low=float(low),
        high=float(high),
        only_a_right=int(((first == truth) & (second != truth)).sum()),
        only_b_right=int(((second == truth) & (first != truth)).sum()),
    )


def _macro_f1(truth: NDArray[np.int64], predicted: NDArray[np.int64], classes: int) -> float:
    """Macro-F1 over `classes` class numbers; a class absent from both counts as 0."""
    hits = np.bincount(truth[truth == predicted], minlength=classes)
    labeled = np.bincount(truth, minlength=classes)
    guessed = np.bincount(predicted, minlength=classes)
    total = labeled + guessed
    f1 = np.divide(2 * hits, total, out=np.zeros(classes), where=total > 0)
    return float(f1.mean())
