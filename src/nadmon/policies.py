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


# ---- Paper 2 labelling processes (L1-L5; design approved 2026-12-27) ----------------


def _logit(p: float) -> float:
    return float(np.log(p / (1 - p)))


@dataclass(frozen=True)
class ScorePolicy(LabellingPolicy):
    """L1: the chance of a label rises smoothly with the attack score, from ``low`` at
    score 0 to ``high`` at score 1 (linear on the logit scale)."""

    low: float = 0.02
    high: float = 0.95

    def __post_init__(self) -> None:
        if not 0 < self.low < self.high < 1:
            raise ValueError("need 0 < low < high < 1")

    @property
    def name(self) -> str:
        return f"score_{self.low:g}_{self.high:g}"

    def probabilities(self, y_pred, score=None, window_size=None) -> np.ndarray:
        if score is None:
            raise ValueError("the score policy needs score")
        s = np.clip(np.asarray(score, dtype=float), 0.0, 1.0)
        a = _logit(self.low)
        return 1.0 / (1.0 + np.exp(-(a + (_logit(self.high) - a) * s)))

    @property
    def q_min(self) -> float:
        return float(self.low)


def _window_index(n: int, window_size: int) -> np.ndarray:
    if window_size is None or window_size <= 0:
        raise ValueError("this policy needs window_size")
    return np.arange(n) // window_size


@dataclass(frozen=True)
class WorkloadAlertFirstPolicy(LabellingPolicy):
    """L2: alerts are labelled with ``p_alert``; other records with ``p_normal``, scaled
    down by capacity / alerts when a window holds more alerts than the team's
    ``capacity``. ``window_size`` fixes the smallest possible chance."""

    p_alert: float = P_ALERT
    p_normal: float = P_NORMAL
    capacity: int = 1000
    window_size: int = 5000

    def __post_init__(self) -> None:
        _check_probability(self.p_alert, "p_alert")
        _check_probability(self.p_normal, "p_normal")
        if not 0 < self.capacity <= self.window_size:
            raise ValueError("capacity must be between 1 and the window size")

    name = "alert_first_workload"

    def _check_window(self, window_size) -> int:
        if window_size is not None and window_size != self.window_size:
            raise ValueError("window_size differs from the policy's window size")
        return self.window_size

    def probabilities(self, y_pred, score=None, window_size=None) -> np.ndarray:
        w_size = self._check_window(window_size)
        y_pred = np.asarray(y_pred)
        win = _window_index(len(y_pred), w_size)
        alerts = np.bincount(win, weights=(y_pred == 1).astype(float))[win]
        scale = np.minimum(1.0, self.capacity / np.maximum(alerts, 1.0))
        return np.where(y_pred == 1, self.p_alert, self.p_normal * scale).astype(float)

    @property
    def q_min(self) -> float:
        low_normal = self.p_normal * self.capacity / self.window_size
        return float(min(self.p_alert, low_normal))


@dataclass(frozen=True)
class HabitChangePolicy(LabellingPolicy):
    """L4: ``base`` until ``start_window`` (0-based), then the chance of labelling a
    record predicted normal is multiplied by ``factor`` (default: halved from window 11
    of 40, ten windows before the change at window 21)."""

    base: LabellingPolicy
    start_window: int = 10
    factor: float = 0.5

    def __post_init__(self) -> None:
        if not 0 < self.factor <= 1:
            raise ValueError("factor must be in (0, 1]")
        if self.start_window < 0:
            raise ValueError("start_window must be >= 0")

    @property
    def name(self) -> str:
        return f"{self.base.name}_habit{self.start_window}x{self.factor:g}"

    def probabilities(self, y_pred, score=None, window_size=None) -> np.ndarray:
        if window_size is None:
            window_size = getattr(self.base, "window_size", None)
        q = self.base.probabilities(y_pred, score, window_size).astype(float)
        late = _window_index(len(q), window_size) >= self.start_window
        q[late & (np.asarray(y_pred) != 1)] *= self.factor
        return q

    @property
    def q_min(self) -> float:
        return float(self.base.q_min * self.factor)


@dataclass(frozen=True)
class HiddenFactorPolicy(LabellingPolicy):
    """L5: ``base``, but records predicted normal that are true attacks are labelled
    ``gamma_true`` times as often (analysts' hunches; capped at 1). With
    ``normals_down`` (D36 L5s) true normal records predicted normal are also labelled
    1/``gamma_true`` times as often. The only policy that
    reads the true labels: it breaks condition (i) of Proposition 4 on purpose, and the
    monitor cannot see the cause."""

    base: LabellingPolicy
    gamma_true: float
    normals_down: bool = False  # D36 L5s: true normal non-alerts labelled 1/gamma as often

    def __post_init__(self) -> None:
        if self.gamma_true < 1:
            raise ValueError("gamma_true must be >= 1")

    @property
    def name(self) -> str:
        kind = "hiddenboth" if self.normals_down else "hidden"
        return f"{self.base.name}_{kind}{self.gamma_true:g}"

    def probabilities(self, y_pred, score=None, window_size=None, y_true=None) -> np.ndarray:
        if y_true is None:
            raise ValueError("the hidden-factor policy needs y_true")
        if window_size is None:
            window_size = getattr(self.base, "window_size", None)
        q = self.base.probabilities(y_pred, score, window_size).astype(float)
        boost = (np.asarray(y_pred) != 1) & (np.asarray(y_true) == 1)
        q[boost] = np.minimum(1.0, q[boost] * self.gamma_true)
        if self.normals_down:
            down = (np.asarray(y_pred) != 1) & (np.asarray(y_true) != 1)
            q[down] = q[down] / self.gamma_true
        return q

    @property
    def q_min(self) -> float:
        g = self.gamma_true if self.normals_down else 1.0
        return float(self.base.q_min / g)

    def draw(self, y_pred, seed, score=None, window_size=None, y_true=None) -> np.ndarray:
        q = self.probabilities(y_pred, score, window_size, y_true)
        return np.random.default_rng(seed).random(len(q)) < q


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
