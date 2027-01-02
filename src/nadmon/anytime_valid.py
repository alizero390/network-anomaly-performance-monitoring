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

Doubly robust version AV_dr (D32): with a predictor m(s) of the chance that a record is
an attack given the detector's attack probability s (fitted on validation, fixed before
monitoring), every record contributes f_i + (L_i / q_i)(g_i - f_i), where g_i is the
unweighted increment and f_i its prediction, the cap c limiting the predicted class
probability. The conditional mean is unchanged, so the bound still holds; c = 0 is AV_ipw.

Windows are numbered from 0.
"""

from __future__ import annotations

import numpy as np
from scipy.special import logsumexp

from nadmon.policies import from_name

DELTA = 0.05
LAMBDAS = np.geomspace(0.005, 0.8, 12)


def labelling_probabilities(y_pred: np.ndarray, policy: str, p_alert: float = 0.9,
                            p_normal: float = 0.1) -> tuple[np.ndarray, float]:
    """Labelling probability of each record and its minimum, for a policy name.

    ``policy`` is "alert_first" or "pNN" (random labelling with availability NN%). The
    probabilities come from nadmon.policies; a monitor that is told them uses
    nadmon.propensity.KnownProbabilities.
    """
    pol = from_name(policy, p_alert, p_normal)
    return pol.probabilities(np.asarray(y_pred)), pol.q_min


def threshold_with_margin(theta: float, gamma: float) -> float:
    """Error rate at which the margin-Gamma monitor starts to gain evidence (Paper 2):
    Gamma^2 theta / (1 - theta + Gamma^2 theta); theta itself for Gamma = 1."""
    if gamma < 1:
        raise ValueError("gamma must be >= 1")
    g2 = gamma * gamma
    return g2 * theta / (1 - theta + g2 * theta)


def increments(y: np.ndarray, p: np.ndarray, q: np.ndarray, theta: float, cls: int,
               q_min, gamma=1.0) -> np.ndarray:
    """Scaled weighted increments of the records of class ``cls`` (all given records).

    Miss stream: cls = 1, error = prediction 0. False-positive stream: cls = 0,
    error = prediction 1. The result is >= -1 for every record.

    ``q_min`` is one number or one per record (fixed before the record's label, as with
    estimated probabilities). With a margin ``gamma`` > 1 (Paper 2) the increment is
    (1/q) [e (1 - theta) / gamma - (1 - e) gamma theta]: its mean is still <= 0 under
    the null whenever every true probability lies in [q / gamma, q * gamma]
    (docs/PAPER2_MARGIN.md). ``gamma`` = 1 gives Paper 1's increment exactly. ``gamma``
    may also be one value per record, fixed before the record's label (D36's M6).
    """
    theta = np.asarray(theta, dtype=float)  # one value, or one per record (D39's B3)
    if np.any(theta <= 0) or np.any(theta >= 1):
        raise ValueError("theta must be in (0, 1)")
    gamma = np.asarray(gamma, dtype=float)
    if np.any(gamma < 1) or not np.all(np.isfinite(gamma)):
        raise ValueError("gamma must be finite and >= 1")
    y, p, q = np.asarray(y), np.asarray(p), np.asarray(q, dtype=float)
    q_min = np.asarray(q_min, dtype=float)
    if np.any(q < q_min - 1e-12) or np.any(q_min <= 0):
        raise ValueError("every labelling probability must be >= q_min > 0")
    err = (p != cls).astype(float)
    if np.all(gamma == 1):
        out = (err - theta) / q * (q_min / theta)
    else:
        out = (err * (1 - theta) / gamma - (1 - err) * gamma * theta) / q \
            * (q_min / (gamma * theta))
    return np.where(y == cls, out, 0.0)


def dr_increments(y: np.ndarray, p: np.ndarray, labelled: np.ndarray, q: np.ndarray,
                  m: np.ndarray, theta: float, cls: int, cap: float,
                  q_by_prediction: dict[int, float]) -> np.ndarray:
    """Scaled doubly robust increments of every record (D32), each >= -1.

    ``m`` is the predicted chance that each record is an attack; the predicted class
    probability (m for the miss stream, 1 - m for the false-positive stream) is capped at
    ``cap``. ``q_by_prediction`` gives the labelling probability of predicted normal (0)
    and predicted attack (1) records, used for the worst-case scaling.
    """
    if not 0 < theta < 1:
        raise ValueError("theta must be in (0, 1)")
    if not 0 <= cap <= 1:
        raise ValueError("cap must be in [0, 1]")
    y, p = np.asarray(y), np.asarray(p)
    lab = np.asarray(labelled, dtype=bool)
    q, m = np.asarray(q, dtype=float), np.asarray(m, dtype=float)
    e = (p != cls).astype(float) - theta  # increment if the record is of class cls
    w = np.minimum(m if cls == 1 else 1.0 - m, cap)
    f = w * e
    g = np.where(y == cls, e, 0.0)
    safe_q = np.where(lab, q, 1.0)
    out = f + np.where(lab, (g - f) / safe_q, 0.0)
    return out / -dr_lower_bound(theta, cls, cap, q_by_prediction)


def dr_lower_bound(theta: float, cls: int, cap: float, q_by_prediction: dict[int, float]) -> float:
    """Smallest possible doubly robust increment (negative), over predictions and outcomes.

    Linear in the prediction f and the outcome g, so the minimum is at a corner:
    f in {0, cap * e}, g in {0, e}, labelled or not.
    """
    low = 0.0
    for pred, qv in q_by_prediction.items():
        e = float(pred != cls) - theta
        for f in (0.0, cap * e):
            low = min(low, f)
            for g in (0.0, e):
                low = min(low, f * (1 - 1 / qv) + g / qv)
    if low >= 0:
        raise ValueError("degenerate bound")
    return low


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
              stop_when=None, attack_chance: np.ndarray | None = None, cap: float = 0.0,
              q_by_prediction: dict[int, float] | None = None,
              gamma=1.0) -> list[int]:
    """Alarm data windows of AV_ipw, or of AV_dr with ``attack_chance`` (delay 0; delay is
    a shift of alarm times).

    ``thresholds`` holds theta for "miss" and "fp" (the D28 values U_S + eps_tol); a value
    may also be one threshold per record, fixed before the record's label (D39's B3).
    ``horizon`` is the number of windows H planned in advance (default: the stream).
    AV_dr needs ``attack_chance`` (m of each record), ``cap`` and ``q_by_prediction``.
    ``q_min`` may be one number per record (estimated probabilities, Paper 2) and
    ``gamma`` > 1 applies the Paper 2 margin (AV_ipw only).
    """
    if attack_chance is not None and q_by_prediction is None:
        raise ValueError("AV_dr needs q_by_prediction")
    if attack_chance is not None and np.any(np.asarray(gamma) != 1):
        raise ValueError("the margin gamma is defined for AV_ipw only")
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
    q_min_all = np.broadcast_to(np.asarray(q_min, dtype=float), (len(y),))
    gamma_all = np.broadcast_to(np.asarray(gamma, dtype=float), (len(y),))
    wealth = []
    for name, cls in (("miss", 1), ("fp", 0)):
        if attack_chance is None:
            theta = np.broadcast_to(np.asarray(thresholds[name], dtype=float), (len(y),))
            v = increments(y[:cut][m], p[:cut][m], q[:cut][m], theta[:cut][m], cls,
                           q_min_all[:cut][m], gamma_all[:cut][m])
            wealth.append(window_log_wealth(v, window[m], n_windows))
        else:
            v = dr_increments(y[:cut], p[:cut], m, q[:cut], attack_chance[:cut],
                              thresholds[name], cls, cap, q_by_prediction)
            wealth.append(window_log_wealth(v, window, n_windows))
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
