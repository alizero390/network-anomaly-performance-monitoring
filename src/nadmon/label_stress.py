"""Imperfect labelling for the robustness tests of D26.

Both functions act after the usual label draw (``labels.label_mask``) with a seed of
their own, so the records that would be labelled, and every other draw, stay exactly as
in the earlier runs; only the stress itself is added. Nothing here tells the monitor:
the weights of B_ipw / B_ipw_ess keep the original labelling probabilities.
"""

from __future__ import annotations

import numpy as np

NOISE_RATES = (0.01, 0.05, 0.10)
AUDIT_DRIFT_START = 10  # 0-based: window 11 of 40, before the change at window 21
AUDIT_DRIFT_KEEP = 0.5  # the labelling probability halves


def flip_labels(y_true: np.ndarray, labelled: np.ndarray, rate: float, seed: int) -> np.ndarray:
    """Released labels with errors: each labelled record's label is flipped with
    probability ``rate``, independently and in both directions (attack to normal and
    normal to attack). Unlabelled records keep their true label, which is never read."""
    if not 0 <= rate <= 1:
        raise ValueError("rate must be in [0, 1]")
    y = np.asarray(y_true).astype(int, copy=True)
    flip = np.asarray(labelled, dtype=bool) & (np.random.default_rng(seed).random(len(y)) < rate)
    y[flip] = 1 - y[flip]
    return y


def thin_labels(
    labelled: np.ndarray,
    y_pred: np.ndarray,
    window_size: int,
    seed: int,
    mode: str,
    start_window: int = AUDIT_DRIFT_START,
    keep: float = AUDIT_DRIFT_KEEP,
) -> np.ndarray:
    """Audit-rate drift: from ``start_window`` on, a labelled record keeps its label with
    probability ``keep``. Under ``mode="random"`` every record is thinned (the share
    labelled halves); under ``mode="alert_first"`` only records without an alert
    (predicted normal) are thinned, and alerts stay labelled as before."""
    if mode not in ("random", "alert_first"):
        raise ValueError("mode must be 'random' or 'alert_first'")
    lab = np.asarray(labelled, dtype=bool).copy()
    eligible = np.zeros(len(lab), dtype=bool)
    eligible[start_window * window_size :] = True
    if mode == "alert_first":
        eligible &= np.asarray(y_pred) == 0
    drop = eligible & lab & (np.random.default_rng(seed).random(len(lab)) >= keep)
    lab[drop] = False
    return lab
