"""Labelling policies: how a security team chooses which records get a label.

A policy is the *true* labelling process of a simulation. It gives every record its
probability of being labelled (``probabilities``) and draws the labelled records
(``draw``). Whether a monitor is told these probabilities is a separate choice, made in
:mod:`nadmon.propensity`; Paper 2 studies monitors that are not told them.

The draws reproduce the earlier functions exactly (same random numbers, same masks):
``RandomPolicy`` and ``AlertFirstPolicy`` match :func:`nadmon.labels.label_mask`,
``TopKAuditPolicy`` matches :func:`nadmon.triage.triage_mask`. Tests in
``tests/test_policies.py`` check this, so the refactor changes no result.

Policies take the detector's predictions ``y_pred`` and, where needed, its attack scores
``score``; never the true labels, so condition (i) of Proposition 4 holds by construction.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np

P_ALERT = 0.9  # alert-first default: chance that a predicted attack is labelled
P_NORMAL = 0.1  # alert-first default: chance that a record predicted normal is labelled


class LabellingPolicy(ABC):
    """A rule that labels each record with a probability depending on the detector's
    output (prediction, score, position in the window), never on the true label."""

    name: str

    @abstractmethod
    def probabilities(self, y_pred: np.ndarray, score: np.ndarray | None = None,
                      window_size: int | None = None) -> np.ndarray:
        """Probability that each record is labelled."""

    @property
    @abstractmethod
    def q_min(self) -> float:
        """Smallest labelling probability the policy can give (0 if some records are
        never labelled)."""

    def draw(self, y_pred: np.ndarray, seed: int, score: np.ndarray | None = None,
             window_size: int | None = None) -> np.ndarray:
        """Boolean mask of labelled records: one uniform number per record, labelled when
        it is below the record's probability."""
        q = self.probabilities(y_pred, score, window_size)
        u = np.random.default_rng(seed).random(len(q))
        return u < q


def _check_probability(value: float, what: str) -> None:
    if not 0 <= value <= 1:
        raise ValueError(f"{what} must be in [0, 1]")


@dataclass(frozen=True)
class RandomPolicy(LabellingPolicy):
    """Every record is labelled with the same probability ``p`` (a random audit)."""

    p: float

    def __post_init__(self) -> None:
        _check_probability(self.p, "availability")

    @property
    def name(self) -> str:
        return f"p{round(self.p * 100)}"

    def probabilities(self, y_pred, score=None, window_size=None) -> np.ndarray:
        return np.full(len(y_pred), float(self.p))

    @property
    def q_min(self) -> float:
        return float(self.p)


@dataclass(frozen=True)
class AlertFirstPolicy(LabellingPolicy):
    """Alerts (predicted attacks) are labelled with ``p_alert``, other records with
    ``p_normal`` (Paper 1's main setting: 0.9 and 0.1)."""

    p_alert: float = P_ALERT
    p_normal: float = P_NORMAL

    def __post_init__(self) -> None:
        _check_probability(self.p_alert, "p_alert")
        _check_probability(self.p_normal, "p_normal")

    name = "alert_first"

    def probabilities(self, y_pred, score=None, window_size=None) -> np.ndarray:
        return np.where(np.asarray(y_pred) == 1, self.p_alert, self.p_normal).astype(float)

    @property
    def q_min(self) -> float:
        return float(min(self.p_alert, self.p_normal))


@dataclass(frozen=True)
class TopKAuditPolicy(LabellingPolicy):
    """Per window, the ``capacity`` records with the highest score are labelled; every
    other record is labelled with probability ``epsilon`` (a random audit). With
    ``epsilon = 0`` low-scored records are never labelled (pure top-k triage)."""

    capacity: int
    epsilon: float

    def __post_init__(self) -> None:
        _check_probability(self.epsilon, "epsilon")
        if self.capacity < 0:
            raise ValueError("capacity must be between 0 and the window size")

    @property
    def name(self) -> str:
        return f"topk{self.capacity}_e{self.epsilon:g}"

    def _top(self, score: np.ndarray, window_size: int) -> np.ndarray:
        if score is None or window_size is None:
            raise ValueError("top-k triage needs score and window_size")
        if not 0 <= self.capacity <= window_size:
            raise ValueError("capacity must be between 0 and the window size")
        score = np.asarray(score, dtype=float)
        n = len(score) // window_size
        top = np.zeros(len(score), dtype=bool)
        for w in range(n):
            s = score[w * window_size:(w + 1) * window_size]
            order = np.argsort(-s, kind="stable")[: self.capacity]
            top[w * window_size + order] = True
        return top

    def probabilities(self, y_pred, score=None, window_size=None) -> np.ndarray:
        return np.where(self._top(score, window_size), 1.0, self.epsilon)

    @property
    def q_min(self) -> float:
        return float(self.epsilon)

    def draw(self, y_pred, seed, score=None, window_size=None) -> np.ndarray:
        top = self._top(score, window_size)
        u = np.random.default_rng(seed).random(len(top))
        labelled = top | (u < self.epsilon)
        labelled[(len(top) // window_size) * window_size:] = False
        return labelled


def from_condition(mode: str, availability: float, p_alert: float = P_ALERT,
                   p_normal: float = P_NORMAL) -> LabellingPolicy:
    """The policy of an experiment condition (``nadmon.experiment.Condition`` fields)."""
    if mode == "random":
        return RandomPolicy(availability)
    if mode == "alert_first":
        return AlertFirstPolicy(p_alert, p_normal)
    raise ValueError(f"unknown labelling mode {mode!r}")


def from_name(name: str, p_alert: float = P_ALERT, p_normal: float = P_NORMAL
              ) -> LabellingPolicy:
    """The policy of a short name used in result tables: "alert_first" or "pNN"."""
    if name == "alert_first":
        return AlertFirstPolicy(p_alert, p_normal)
    if name.startswith("p") and name[1:].isdigit():
        a = int(name[1:]) / 100
        if not 0 < a <= 1:
            raise ValueError("availability must be in (0, 1]")
        return RandomPolicy(a)
    raise ValueError(f"unknown policy {name!r}")
