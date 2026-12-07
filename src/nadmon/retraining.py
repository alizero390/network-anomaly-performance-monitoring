"""Helpers for monitoring a self-updating detector (RESEARCH_DECISIONS.md D34).

The detector is retrained every ``period`` windows on the labels released so far. As in
the monitors, the labels of window w are available at the end of window w + d, so before
window t starts the released windows are those with w + d <= t - 1.
"""

from __future__ import annotations

import numpy as np

from nadmon import theory as th


def released_windows(t: int, delay: int) -> list[int]:
    """Windows whose labels are released before window ``t`` starts (w + delay <= t - 1)."""
    return list(range(0, max(0, t - delay)))


def split_released(released: list[int], holdout: int) -> tuple[list[int], list[int]]:
    """(training windows, reference holdout windows): the last ``holdout`` released windows
    are held out for the new model's reference."""
    if holdout < 1:
        raise ValueError("holdout must be at least 1")
    if len(released) <= holdout:
        return [], list(released)
    return list(released[:-holdout]), list(released[-holdout:])


def weighted_rates(y: np.ndarray, p: np.ndarray, weight: np.ndarray) -> dict[str, float]:
    """Weighted recall, miss rate and false-positive rate of labelled records.

    ``weight`` is 1/q for each labelled record (0 for unlabelled ones).
    """
    y, p, w = np.asarray(y), np.asarray(p), np.asarray(weight, dtype=float)
    att, nor = w * (y == 1), w * (y == 0)
    if att.sum() <= 0 or nor.sum() <= 0:
        raise ValueError("the reference needs labelled attacks and labelled normal records")
    recall = float((att * (p == 1)).sum() / att.sum())
    fpr = float((nor * (p == 1)).sum() / nor.sum())
    return {"recall": recall, "miss": 1 - recall, "fpr": fpr}


def thresholds(recall: float, fpr: float, pi0: float, margin: float = 0.05,
               floor: float = 1e-4) -> dict[str, float]:
    """AV_ipw thresholds for a new reference: rate plus the tolerance that lowers
    calibrated F1 by ``margin`` (the D28 tolerances, without a confidence bound)."""
    from nadmon import sequential_risk as sr

    tol = sr.tolerances(pi0, recall, max(fpr, floor), margin)
    miss = min(max(1 - recall + tol["miss"], floor), 1 - floor)
    fp = min(max(fpr + tol["fp"], floor), 1 - floor)
    return {"miss": miss, "fp": fp}


def calibrated_f1(recall: float, fpr: float, pi0: float) -> float:
    return float(th.calibrated_f1(recall, fpr, pi0))
