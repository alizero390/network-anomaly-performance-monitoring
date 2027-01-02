"""Published comparison methods for Paper 2 (RESEARCH_DECISIONS.md D39).

All three receive the same estimated labelling probabilities q-hat as M5 (D36); none
changes M5 or M6.

- :func:`asymptotic_cs_alarms` (B1): asymptotic confidence sequences with estimated
  probabilities (Waudby-Smith, Arbour, Sinha, Kennedy and Ramdas, Annals of Statistics
  2024), Gaussian-mixture boundary, one sequence started at every window as AV_ipw's
  bettors are, each at level delta / (4H).
- :func:`b_ipw_ess_alarms` (B2): Paper 1's B_ipw_ess with per-record weights 1 / q-hat.
- :func:`envelope_threshold` (B3): the threshold implied by the multiplicative envelope
  1 - eps <= q / q-hat <= 1 + eps of Bai, Fang and Chen (Axioms 2026, SOWRC); B3 is AV_ipw
  run against it (nadmon.anytime_valid accepts one threshold per record).
"""

from __future__ import annotations

import numpy as np

from nadmon import labels as lb
from nadmon import strategies as st
from nadmon import triage as tr
from nadmon.anytime_valid import DELTA

T_STAR_WINDOWS = 5  # D39: B1's boundary is tightest after about 5 windows of records
EPS_CAP = 0.99  # D39: B3's envelope half-width is capped below 1


def envelope_threshold(theta, eps):
    """Smallest threshold whose weighted increment (L / q-hat)(e - theta') has
    non-positive mean for every ratio q / q-hat in [1 - eps, 1 + eps] when the error rate
    is theta: theta (1 + eps) / (theta (1 + eps) + (1 - theta)(1 - eps))."""
    theta, eps = np.asarray(theta, dtype=float), np.asarray(eps, dtype=float)
    if np.any(eps < 0) or np.any(eps >= 1):
        raise ValueError("eps must be in [0, 1)")
    up = theta * (1 + eps)
    return up / (up + (1 - theta) * (1 - eps))


def normal_mixture_radius(n, var, alpha, rho2):
    """Half-width of the Gaussian-mixture asymptotic confidence sequence after n values
    with running variance var (Waudby-Smith et al. 2024): sqrt(2 (n var rho^2 + 1) /
    (n^2 rho^2) log(sqrt(n var rho^2 + 1) / alpha))."""
    n = np.asarray(n, dtype=float)
    a = n * var * rho2 + 1.0
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.sqrt(2.0 * a / (n * n * rho2) * np.log(np.sqrt(a) / alpha))
    return np.where(n > 1, r, np.inf)


def asymptotic_cs_alarms(y, p, labelled, q, window_size, thresholds, delta=DELTA,
                         horizon=None, stop_when=None, t_star_windows=T_STAR_WINDOWS):
    """Alarm data windows of B1 (delay 0; delay is a shift of alarm times).

    For class stream c (miss: c = 1, error = prediction 0; false positive: c = 0, error =
    prediction 1) every record i of the stream gets phi_i = (L_i / q_i) 1[y_i = c](e_i -
    theta): mean <= 0 while the error rate is at most theta. A confidence sequence starts
    at every window k; the monitor alarms at window t when the lower bound of any sequence
    started since the last alarm exceeds 0. Each sequence has level delta / (4H).
    """
    y, p = np.asarray(y), np.asarray(p)
    lab = np.asarray(labelled, dtype=bool)
    q = np.asarray(q, dtype=float)
    n_windows = len(y) // window_size
    horizon = n_windows if horizon is None else horizon
    if horizon < n_windows:
        raise ValueError("the horizon must cover the stream")
    cut = n_windows * window_size
    alpha = delta / (4 * horizon)
    t_star = t_star_windows * window_size
    rho2 = (-2 * np.log(alpha) + np.log(-2 * np.log(alpha) + 1)) / t_star
    sums = []
    for name, cls in (("miss", 1), ("fp", 0)):
        theta = thresholds[name]
        err = (p[:cut] != cls).astype(float)
        phi = np.where(lab[:cut] & (y[:cut] == cls),
                       (err - theta) / np.where(lab[:cut], q[:cut], 1.0), 0.0)
        per_w = phi.reshape(n_windows, window_size)
        s1 = np.concatenate([[0.0], np.cumsum(per_w.sum(axis=1))])
        s2 = np.concatenate([[0.0], np.cumsum((per_w ** 2).sum(axis=1))])
        sums.append((s1, s2))
    alarms, reset = [], 0
    for t in range(n_windows):
        fired = False
        for s1, s2 in sums:
            starts = np.arange(reset, t + 1)
            n = (t + 1 - starts) * window_size
            total = s1[t + 1] - s1[starts]
            mean = total / n
            var = np.maximum((s2[t + 1] - s2[starts]) / n - mean ** 2, 0.0)
            lower = mean - normal_mixture_radius(n, var, alpha, rho2)
            if np.any(lower > 0):
                fired = True
        if fired:
            alarms.append(t)
            reset = t + 1
            if stop_when is not None and stop_when(t):
                break
    return alarms


def b_ipw_ess_alarms(y, p, labelled, q, window_size, cal, rule_settings, delay):
    """Alarm data windows (the last window of each alarming cohort) of B2: Paper 1's
    B_ipw_ess with per-record weights 1 / q-hat (as D30 with estimated q)."""
    from nadmon import experiment as ex  # local import: experiment imports much of nadmon

    counts = tr.weighted_window_counts(y, p, labelled, q, window_size)
    rule = lb.PoolingRule(cal.n_min, rule_settings.m_min, rule_settings.max_span)
    mon = st.b_monitor(lb.pool_cohorts(counts, rule, delay),
                       ex._b_rule(cal, rule_settings, "f1_calibrated"))
    return mon.loc[mon["alarm"], "last"].astype(int).tolist()
