"""Sequential harmful-shift test of Podkopaev and Ramdas (ICLR 2022), RESEARCH_DECISIONS.md D28.

The test alarms when a time-uniform lower confidence bound on the risk of the monitored
records exceeds an upper confidence bound on the reference risk plus a tolerance:

    alarm at window w  <=>  L_T(w) > U_S + eps_tol

Risks are means of a loss in [0, 1] (here 0/1 indicators). Both bounds use the
predictably-mixed empirical-Bernstein (PM-EB) confidence sequence of Waudby-Smith and
Ramdas (2020), as in the paper's experiments:

    mu_hat_t   = (1/2 + sum_{i<=t} x_i) / (t + 1)
    sig2_hat_t = (1/4 + sum_{i<=t} (x_i - mu_hat_i)^2) / (t + 1)
    lambda_t   = min( sqrt(2 log(1/alpha) / (sig2_hat_{t-1} t log(1 + t))), 1/2 )
    psi(l)     = (-log(1 - l) - l) / 4,   v_t = 4 (x_t - mu_hat_{t-1})^2
    L_t        = (sum lambda_i x_i - log(1/alpha) - sum v_i psi(lambda_i)) / sum lambda_i

L_t is a one-sided level-alpha lower bound that holds at all times at once (for
independent observations it covers the lambda-weighted running mean of their means).
The upper bound on the reference risk is the same sequence on 1 - x at the last
record, which is a valid fixed-sample bound.

To detect a change rather than test once, a new test starts at every window (Lorden's
construction, suggested by the paper). After an alarm, every running test stops and new
tests start from the next window, as a drift detector resets after a detection.
"""

from __future__ import annotations

import numpy as np

DELTA = 0.05  # total false-alarm level of one test (the paper's default)
LAMBDA_MAX = 0.5


def pm_eb_lower(x: np.ndarray, alpha: float) -> np.ndarray:
    """Lower confidence sequence after each observation of ``x`` (values in [0, 1])."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n == 0:
        return np.empty(0)
    if np.any((x < 0) | (x > 1)):
        raise ValueError("values must lie in [0, 1]")
    t = np.arange(1, n + 1, dtype=float)
    mu = (0.5 + np.cumsum(x)) / (t + 1)
    mu_prev = np.concatenate(([0.5], mu[:-1]))
    sig2 = (0.25 + np.cumsum((x - mu) ** 2)) / (t + 1)
    sig2_prev = np.concatenate(([0.25], sig2[:-1]))
    log_term = np.log(1.0 / alpha)
    lam = np.minimum(np.sqrt(2 * log_term / (sig2_prev * t * np.log1p(t))), LAMBDA_MAX)
    psi = (-np.log1p(-lam) - lam) / 4
    v = 4 * (x - mu_prev) ** 2
    lam_sum = np.cumsum(lam)
    return (np.cumsum(lam * x) - log_term - np.cumsum(v * psi)) / lam_sum


def upper_bound(x: np.ndarray, alpha: float, seed: int = 0) -> float:
    """Level-alpha upper confidence bound on the mean of ``x`` (reference risk).

    The order of a fixed sample is arbitrary for this bound, so the values are put in a
    random order with a fixed seed.
    """
    x = np.random.default_rng(seed).permutation(np.asarray(x, dtype=float))
    if len(x) == 0:
        return 1.0
    return float(1.0 - pm_eb_lower(1.0 - x, alpha)[-1])


def window_lower_bounds(values: np.ndarray, window_of: np.ndarray, start: int,
                        n_windows: int, alpha: float) -> np.ndarray:
    """L_T at the end of each window for a test started at window ``start``.

    ``values`` are the losses of the labelled records in time order and ``window_of``
    their windows. Windows before ``start``, or without a record yet, give -inf.
    """
    out = np.full(n_windows, -np.inf)
    keep = window_of >= start
    x, w = values[keep], window_of[keep]
    if len(x) == 0:
        return out
    lower = pm_eb_lower(x, alpha)
    last = np.searchsorted(w, np.arange(n_windows), side="right") - 1
    has = last >= 0
    out[has] = lower[last[has]]
    out[:start] = -np.inf
    return out


def test_alarms(streams: list[tuple[np.ndarray, np.ndarray, float]], n_windows: int,
                alpha: float, stop_when=None) -> list[int]:
    """Alarm windows of one or more simultaneous tests with restarts.

    ``streams`` holds, per test, (losses in time order, their windows, threshold
    U_S + eps_tol). At each window, an alarm is raised if any test started at or after
    the last reset has a lower bound above its threshold; then all tests restart from
    the next window. ``stop_when(w)`` ends the run after an alarm at window w.
    """
    bounds = [[window_lower_bounds(v, wd, k, n_windows, alpha) for k in range(n_windows)]
              for v, wd, _ in streams]
    alarms, reset = [], 0
    for w in range(n_windows):
        fired = any(
            bounds[s][k][w] > thr
            for s, (_, _, thr) in enumerate(streams)
            for k in range(reset, w + 1)
        )
        if fired:
            alarms.append(w)
            reset = w + 1
            if stop_when is not None and stop_when(w):
                break
    return alarms


def tolerances(pi0: float, recall0: float, fpr0: float, margin: float) -> dict[str, float]:
    """Risk tolerances that match a drop of ``margin`` in calibrated F1 (D28)."""
    from nadmon import theory as th

    f1_ref = th.calibrated_f1(recall0, fpr0, pi0)
    recall1 = th.recall_at_drop(margin, recall0, fpr0, pi0)
    target = f1_ref - margin
    fpr1 = (2 * pi0 * recall0 / target - pi0 * (1 + recall0)) / (1 - pi0)
    eps_miss = recall0 - recall1
    return {"err": pi0 * eps_miss, "miss": eps_miss, "fp": fpr1 - fpr0}


def reference_bounds(y: np.ndarray, p: np.ndarray, alpha_err: float, alpha_class: float,
                     seed: int = 0) -> dict[str, float]:
    """Upper confidence bounds on the reference error, miss and false-positive rates."""
    y, p = np.asarray(y), np.asarray(p)
    return {
        "err": upper_bound((y != p).astype(float), alpha_err, seed),
        "miss": upper_bound((p[y == 1] == 0).astype(float), alpha_class, seed),
        "fp": upper_bound((p[y == 0] == 1).astype(float), alpha_class, seed),
    }


def pr_alarms(y: np.ndarray, p: np.ndarray, labelled: np.ndarray, window_size: int,
              form: str, thresholds: dict[str, float], stop_when=None) -> list[int]:
    """Alarm data windows of PR-error (``form="error"``) or PR-per-class (``"per_class"``).

    ``thresholds`` holds U_S + eps_tol for "err", "miss" and "fp". Labels are used as
    released (alert-first labels unweighted). Delay is a shift of the alarm times.
    """
    y, p, lab = np.asarray(y), np.asarray(p), np.asarray(labelled, dtype=bool)
    n_windows = len(y) // window_size
    window = np.arange(len(y)) // window_size
    if form == "error":
        m = lab
        streams = [((y[m] != p[m]).astype(float), window[m], thresholds["err"])]
        alpha = DELTA / 2
    elif form == "per_class":
        a, n = lab & (y == 1), lab & (y == 0)
        streams = [((p[a] == 0).astype(float), window[a], thresholds["miss"]),
                   ((p[n] == 1).astype(float), window[n], thresholds["fp"])]
        alpha = DELTA / 4
    else:
        raise ValueError("form must be 'error' or 'per_class'")
    return test_alarms(streams, n_windows, alpha, stop_when)
