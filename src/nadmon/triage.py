"""Capacity-limited triage labelling (RESEARCH_DECISIONS.md D30).

In every window the team labels the K records with the highest attack probability; every
other record of the window is audited at random with probability epsilon. A record's
labelling probability is therefore q = 1 (top K) or epsilon (the rest). With epsilon = 0
low-scored records can never be labelled, so no weighting can recover their errors.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from nadmon.policies import TopKAuditPolicy

CAPACITY = 1000
EPSILONS = (0.0, 0.01, 0.025, 0.05)


def triage_mask(score: np.ndarray, window_size: int, capacity: int, epsilon: float,
                seed: int) -> tuple[np.ndarray, np.ndarray]:
    """(labelled, q): top-``capacity`` scores of each window plus a random audit.

    The policy lives in nadmon.policies.TopKAuditPolicy (same draw as before)."""
    policy = TopKAuditPolicy(capacity, epsilon)
    score = np.asarray(score, dtype=float)
    q = policy.probabilities(None, score, window_size)
    return policy.draw(None, seed, score, window_size), q


def weighted_window_counts(y: np.ndarray, p: np.ndarray, labelled: np.ndarray,
                           q: np.ndarray, window_size: int) -> pd.DataFrame:
    """Per window: confusion counts weighted by 1/q, and the weight sums for Kish ESS.

    Columns as :func:`nadmon.labels.cohort_counts` (tp, fp, fn, tn as floats) plus
    sw_attack, sw2_attack, sw_normal, sw2_normal, which make
    :func:`nadmon.labels.pool_cohorts` judge eligibility on effective sample sizes.
    """
    y, p = np.asarray(y), np.asarray(p)
    lab = np.asarray(labelled, dtype=bool)
    n = len(y) // window_size
    cut = n * window_size
    if np.any(lab[:cut] & (np.asarray(q)[:cut] <= 0)):
        raise ValueError("a labelled record has labelling probability 0")
    w = np.where(lab, 1.0 / np.where(lab, q, 1.0), 0.0)[:cut]
    win = np.arange(cut) // window_size
    y, p = y[:cut], p[:cut]

    def total(mask, values):
        return np.bincount(win[mask], weights=values[mask], minlength=n)

    att, nor = y == 1, y == 0
    return pd.DataFrame({
        "window": np.arange(n),
        "tp": total(att & (p == 1), w), "fp": total(nor & (p == 1), w),
        "fn": total(att & (p == 0), w), "tn": total(nor & (p == 0), w),
        "labelled": np.bincount(win[lab[:cut]], minlength=n),
        "records": window_size,
        "sw_attack": total(att, w), "sw2_attack": total(att, w * w),
        "sw_normal": total(nor, w), "sw2_normal": total(nor, w * w),
    })
