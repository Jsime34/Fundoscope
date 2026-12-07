"""A lightweight temporal Transformer, compared with the Random Forest (FR-16).

Each pixel is a sequence of its campaign's 12 months, and each month carries the 12 monthly
values the forest also gets (`fundoscope.ml.features`: the 10 bands, NDVI, and NDWI, with
missing months filled the same way). The 6 phenology measures are left out: they summarize
the same NDVI curve, which the Transformer reads directly.

The network: a linear layer takes each month's 12 values to 64 numbers, a learned vector per
month (August to July) marks its place in the campaign, 2 encoder layers let every month
attend to every other (4 heads), and the average over the months goes through a linear layer
to the classes. Trained with AdamW, a one-cycle learning rate, and cross-entropy weighted so
every class counts the same, as the forest's class weights do. Inputs are standardized with
the training pixels' mean and standard deviation.

The settings (`TRANSFORMER`) were fixed before the first comparison and not tuned on it.

Needs PyTorch, an optional dependency group (`uv run --group transformer ...`): nothing else in
Fundoscope imports this module, and the Docker image doesn't include it.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
import torch
from numpy.typing import NDArray
from torch import nn

from fundoscope.ml.features import MONTHLY_VARIABLES, MONTHS

TRANSFORMER: dict[str, Any] = {
    "d_model": 64,
    "heads": 4,
    "layers": 2,
    "feedforward": 128,
    "dropout": 0.1,
    "epochs": 40,
    "batch_size": 128,
    "learning_rate": 1e-3,
    "weight_decay": 0.01,
    "random_state": 0,
}
PREDICT_BATCH = 4096


def sequence_columns() -> list[str]:
    """The monthly feature columns, month by month: August's 12 values, then September's..."""
    return [f"{variable}_{month}" for month in MONTHS for variable in MONTHLY_VARIABLES]


def sequences(table: pd.DataFrame) -> NDArray[np.float32]:
    """The pixels of a training table as sequences, with dims (pixel, month, value): 12 x 12."""
    values = table[sequence_columns()].to_numpy(np.float32)
    return values.reshape(len(table), len(MONTHS), len(MONTHLY_VARIABLES))


class Network(nn.Module):
    """Month embedding, Transformer encoder, average over the months, class scores."""

    def __init__(self, values: int, months: int, classes: int, settings: Mapping[str, Any]):
        super().__init__()
        width = settings["d_model"]
        self.embed = nn.Linear(values, width)
        self.month = nn.Parameter(torch.empty(1, months, width))
        nn.init.normal_(self.month, std=0.02)
        layer = nn.TransformerEncoderLayer(
            width,
            settings["heads"],
            settings["feedforward"],
            settings["dropout"],
            batch_first=True,
            norm_first=True,
        )
        self.encoder = nn.TransformerEncoder(layer, settings["layers"], enable_nested_tensor=False)
        self.norm = nn.LayerNorm(width)
        self.head = nn.Linear(width, classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        hidden = self.encoder(self.embed(x) + self.month)
        return self.head(self.norm(hidden.mean(dim=1)))


@dataclass
class TemporalTransformer:
    """A trained Transformer, used like a scikit-learn classifier.

    Attributes:
        classes_: the class names, in the order of `predict_proba`'s columns.
        network: the trained network.
        mean, std: per monthly value, from the training pixels.
    """

    classes_: NDArray[np.str_]
    network: Network
    mean: NDArray[np.float32]
    std: NDArray[np.float32]

    def predict_proba(self, x: NDArray[np.floating]) -> NDArray[np.float64]:
        """Class probabilities of sequences with dims (pixel, month, value)."""
        self.network.eval()
        inputs = torch.from_numpy(self._standardize(x))
        with torch.no_grad():
            parts = [
                torch.softmax(self.network(inputs[start : start + PREDICT_BATCH]), dim=1)
                for start in range(0, len(inputs), PREDICT_BATCH)
            ]
        return torch.cat(parts).double().numpy()

    @property
    def parameters(self) -> int:
        """How many numbers the network learned."""
        return sum(weights.numel() for weights in self.network.parameters())

    def _standardize(self, x: NDArray[np.floating]) -> NDArray[np.float32]:
        return ((np.asarray(x, np.float32) - self.mean) / self.std).astype(np.float32)


def fit_transformer(
    x: NDArray[np.floating], y: NDArray[Any], settings: Mapping[str, Any] = TRANSFORMER
) -> TemporalTransformer:
    """Train a Transformer on sequences with dims (pixel, month, value) and their classes.

    The same `random_state` gives the same model on the same computer.
    """
    torch.manual_seed(settings["random_state"])
    shuffle = torch.Generator().manual_seed(settings["random_state"])
    classes, target = np.unique(np.asarray(y), return_inverse=True)
    x = np.asarray(x, np.float32)
    mean = x.mean(axis=(0, 1))
    std = x.std(axis=(0, 1))
    std[std == 0] = 1.0
    model = TemporalTransformer(
        classes, Network(x.shape[2], x.shape[1], len(classes), settings), mean, std
    )

    inputs = torch.from_numpy(model._standardize(x))
    labels = torch.from_numpy(target.astype(np.int64))
    counts = np.bincount(target, minlength=len(classes))
    weights = torch.tensor(len(target) / (len(classes) * counts), dtype=torch.float32)
    loss = nn.CrossEntropyLoss(weight=weights)
    batch = settings["batch_size"]
    steps = -(-len(inputs) // batch)
    optimizer = torch.optim.AdamW(
        model.network.parameters(),
        lr=settings["learning_rate"],
        weight_decay=settings["weight_decay"],
    )
    schedule = torch.optim.lr_scheduler.OneCycleLR(
        optimizer, max_lr=settings["learning_rate"], total_steps=settings["epochs"] * steps
    )

    model.network.train()
    for _ in range(settings["epochs"]):
        order = torch.randperm(len(inputs), generator=shuffle)
        for start in range(0, len(inputs), batch):
            rows = order[start : start + batch]
            optimizer.zero_grad()
            loss(model.network(inputs[rows]), labels[rows]).backward()
            optimizer.step()
            schedule.step()
    model.network.eval()
    return model
