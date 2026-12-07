"""Weighted anytime-valid monitor AV_ipw (RESEARCH_DECISIONS.md D29).

The monitor bets against the claim "the detector is still healthy". Each labelled record
of class c (attacks for the miss rate, normal records for the false-positive rate) gives
an inverse-probability-weighted increment

    Y_i = (1 / q_i) * (e_i - theta)

where e_i = 1 if the record was misclassified, q_i is its known chance of being labelled
and theta is the largest error rate that still counts as healthy. Because
E[L_i / q_i | record] = 1 for any labelling rule that depends only on the prediction,
Y_i has mean <= 0 whenever the true error rate is <= theta, even with alert-first labels.

Increments are scaled by q_min / theta so that they are >= -1. The wealth of a bettor who
bets a fraction lambda is prod(1 + lambda * Y_i); the average over a fixed grid of bets is
a non-negative supermartingale with initial value 1 under the null, so by Ville's
inequality it reaches 1/alpha with probability at most alpha, at any time.

To detect a change, a bettor starts at every window k of a horizon of H windows; the
e-detector E_t = (1/H) * sum_k wealth_{k,t} is again a non-negative supermartingale under
the null. The monitor alarms when (E_miss + E_fp) / 2 >= 2 / delta. Together with the
reference bounds of D28 (delta/4 each), the chance of any false alarm within the horizon
is at most delta.

Windows are numbered from 0.
"""

from __future__ import annotations

import numpy as np
from scipy.special import logsumexp

DELTA = 0.05
LAMBDAS = np.geomspace(0.005, 0.8, 12)


def labelling_probabilities(y_pred: np.ndarray, policy: str, p_alert: float = 0.9,
                            p_normal: float = 0.1) -> tuple[np.ndarray, float]:
    """Labelling probability of each record and its minimum, for a policy name.

    ``policy`` is "alert_first" or "pNN" (random labelling with availability NN%).
    """
    y_pred = np.asarray(y_pred)
    if policy == "alert_first":
        q = np.where(y_pred == 1, p_alert, p_normal).astype(float)
        return q, float(min(p_alert, p_normal))
    if policy.startswith("p"):
        a = int(policy[1:]) / 100
        if not 0 < a <= 1:
            raise ValueError("availability must be in (0, 1]")
        return np.full(len(y_pred), a), a
    raise ValueError(f"unknown policy {policy!r}")


def increments(y: np.ndarray, p: np.ndarray, q: np.ndarray, theta: float, cls: int,
               q_min: float) -> np.ndarray:
    """Scaled weighted increments of the records of class ``cls`` (all given records).

    Miss stream: cls = 1, error = prediction 0. False-positive stream: cls = 0,
    error = prediction 1. The result is >= -1 for every record.
    """
    if not 0 < theta < 1:
        raise ValueError("theta must be in (0, 1)")
    y, p, q = np.asarray(y), np.asarray(p), np.asarray(q, dtype=float)
    if np.any(q < q_min - 1e-12) or q_min <= 0:
        raise ValueError("every labelling probability must be >= q_min > 0")
    err = (p != cls).astype(float)
    out = (err - theta) / q * (q_min / theta)
    return np.where(y == cls, out, 0.0)


def window_log_wealth(values: np.ndarray, window_of: np.ndarray, n_windows: int,
                      lambdas: np.ndarray = LAMBDAS) -> np.ndarray:
    """Sum of log(1 + lambda * value) per window, for each bet: shape (bets, windows)."""
    values = np.asarray(values, dtype=float)
    if np.any(values < -1 - 1e-9):
        raise ValueError("scaled increments must be >= -1")
    values = np.maximum(values, -1.0)  # rounding only
    out = np.zeros((len(lambdas), n_windows))
    if len(values) == 0:
        return out
    logs = np.log1p(np.outer(lambdas, values))
    for j in range(len(lambdas)):
        out[j] = np.bincount(window_of, weights=logs[j], minlength=n_windows)[:n_windows]
    return out


def log_e_detector(log_wealth: np.ndarray, t: int, reset: int, horizon: int) -> float:
    """log E_t: average over bets, sum over starts k in [reset, t] weighted 1/H."""
    c = np.concatenate([np.zeros((log_wealth.shape[0], 1)),
                        np.cumsum(log_wealth, axis=1)], axis=1)
    per_start = c[:, t + 1][:, None] - c[:, reset:t + 1]  # (bets, starts)
    per_start = logsumexp(per_start, axis=0) - np.log(log_wealth.shape[0])
    return float(logsumexp(per_start) - np.log(horizon))


def av_alarms(y: np.ndarray, p: np.ndarray, labelled: np.ndarray, q: np.ndarray,
              q_min: float, window_size: int, thresholds: dict[str, float],
              horizon: int | None = None, delta: float = DELTA,
              stop_when=None) -> list[int]:
    """Alarm data windows of AV_ipw (delay 0; delay is a shift of alarm times).

    ``thresholds`` holds theta for "miss" and "fp" (the D28 values U_S + eps_tol).
    ``horizon`` is the number of windows H planned in advance (default: the stream).
    """
    y, p = np.asarray(y), np.asarray(p)
    lab = np.asarray(labelled, dtype=bool)
    q = np.asarray(q, dtype=float)
    n_windows = len(y) // window_size
    horizon = n_windows if horizon is None else horizon
    if horizon < n_windows:
        raise ValueError("the horizon must cover the stream")
    cut = n_windows * window_size
    window = np.arange(cut) // window_size
    m = lab[:cut]
    wealth = []
    for name, cls in (("miss", 1), ("fp", 0)):
        v = increments(y[:cut][m], p[:cut][m], q[:cut][m], thresholds[name], cls, q_min)
        wealth.append(window_log_wealth(v, window[m], n_windows))
    log_level = np.log(4 / delta)  # E_miss + E_fp >= 4 / delta
    alarms, reset = [], 0
    for t in range(n_windows):
        logs = [log_e_detector(w, t, reset, horizon) for w in wealth]
        if logsumexp(logs) >= log_level:
            alarms.append(t)
            reset = t + 1
            if stop_when is not None and stop_when(t):
                break
    return alarms
