"""A monitored stream, the same for every dataset and detector.

Every detector in this project writes its predictions to a table with the columns
``TrueLabel``, ``Prediction`` and ``AttackProbability`` (scripts/train_model.py,
train_cicids2017.py, train_luflow.py, run_kyoto.py). A :class:`Stream` holds those three
arrays cut to whole windows, so a monitor and a labelling policy never need to know which
dataset or detector produced them. New datasets or detector families only need to write
the same three columns.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

COLUMNS = ("TrueLabel", "Prediction", "AttackProbability")


@dataclass(frozen=True)
class Stream:
    """True labels ``y``, predictions ``p`` and attack scores ``score`` of whole windows."""

    y: np.ndarray
    p: np.ndarray
    score: np.ndarray | None
    window_size: int
    name: str = ""

    def __post_init__(self) -> None:
        if self.window_size < 1:
            raise ValueError("window_size must be >= 1")
        if len(self.y) != len(self.p) or (self.score is not None and len(self.score) != len(self.y)):
            raise ValueError("y, p and score must have the same length")
        if len(self.y) % self.window_size:
            raise ValueError("a stream holds whole windows only; use Stream.from_arrays")

    @classmethod
    def from_arrays(cls, y, p, score=None, *, window_size: int, name: str = "") -> "Stream":
        """Cut the arrays to whole windows (the incomplete last window is dropped, as in
        every monitor of this project)."""
        n = (len(y) // window_size) * window_size
        return cls(np.asarray(y, dtype=int)[:n], np.asarray(p, dtype=int)[:n],
                   None if score is None else np.asarray(score, dtype=float)[:n],
                   window_size, name)

    @classmethod
    def from_predictions(cls, table: pd.DataFrame, *, window_size: int, name: str = "") -> "Stream":
        """A stream from a predictions table (``AttackProbability`` is optional)."""
        missing = [c for c in COLUMNS[:2] if c not in table.columns]
        if missing:
            raise ValueError(f"predictions table lacks {missing}")
        score = table["AttackProbability"] if "AttackProbability" in table.columns else None
        return cls.from_arrays(table["TrueLabel"], table["Prediction"], score,
                               window_size=window_size, name=name)

    @property
    def n_windows(self) -> int:
        return len(self.y) // self.window_size

    @property
    def window_of(self) -> np.ndarray:
        """Window number (from 0) of every record."""
        return np.arange(len(self.y)) // self.window_size
