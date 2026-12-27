"""What a monitor believes about the labelling probabilities.

The true labelling process is a :class:`nadmon.policies.LabellingPolicy`. A weighted
monitor (AV_ipw, B_ipw_ess) needs a probability for every labelled record; where that
probability comes from is a *probability source*:

- :class:`KnownProbabilities`: the monitor is told the true policy (Paper 1, Proposition 4).
- :class:`AssumedRate`: the monitor assumes one probability for alerts and one for other
  records, which may be wrong (Paper 1's misspecification study; a Paper 2 baseline).
- :class:`Unweighted`: every label counts once (Paper 2's M1).

Sources that estimate the probabilities from the labelling history (Paper 2's M2 and M3)
need that history, so they live in :mod:`nadmon.propensity_estimation`. Every
source returns ``(q, q_min)``: one probability per record and the smallest value the
source can give, which AV_ipw uses to scale its increments so that they stay >= -1.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np

from nadmon.policies import AlertFirstPolicy, LabellingPolicy


class ProbabilitySource(ABC):
    """Gives the monitor a labelling probability for every record."""

    name: str

    @abstractmethod
    def for_monitor(self, y_pred: np.ndarray, score: np.ndarray | None = None,
                    window_size: int | None = None) -> tuple[np.ndarray, float]:
        """(probability of each record, smallest probability)."""


@dataclass(frozen=True)
class KnownProbabilities(ProbabilitySource):
    """The monitor uses the true policy's probabilities (the oracle)."""

    policy: LabellingPolicy

    @property
    def name(self) -> str:
        return f"known:{self.policy.name}"

    def for_monitor(self, y_pred, score=None, window_size=None):
        q = self.policy.probabilities(y_pred, score, window_size)
        return q, self.policy.q_min


@dataclass(frozen=True)
class AssumedRate(ProbabilitySource):
    """The monitor assumes ``p_alert`` for alerts and ``p_normal`` for other records,
    whatever the true policy is (for random labels both are the same rate)."""

    p_alert: float
    p_normal: float

    @property
    def name(self) -> str:
        return f"assumed:{self.p_alert:g}/{self.p_normal:g}"

    def for_monitor(self, y_pred, score=None, window_size=None):
        policy = AlertFirstPolicy(self.p_alert, self.p_normal)
        return policy.probabilities(y_pred), policy.q_min


@dataclass(frozen=True)
class Unweighted(ProbabilitySource):
    """Every label counts once (probability 1 for every record): Paper 2's monitor M1,
    what a team does without any model of its labelling."""

    name = "unweighted"

    def for_monitor(self, y_pred, score=None, window_size=None):
        return np.ones(len(y_pred)), 1.0
