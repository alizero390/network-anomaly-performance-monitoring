"""Estimated labelling probabilities and the check of their error (Paper 2, step 1).

Paper 1 told AV_ipw the true labelling probabilities. Here the monitor learns them from
the labelling history: for every past record it knows whether it was labelled, its
attack score, whether it raised an alert and how many alerts its window held.

- :class:`CountedRates` (monitor M2): the share of alerts labelled and the share of other
  records labelled.
- :class:`LogisticPropensity` (monitor M3): logistic regression of "labelled or not" on
  the score, the alert flag and the window's alert share.

:func:`rolling_probabilities` applies an estimator in time order. The probability of a
record of window w comes from a fit that used only labelling decisions released before
window w starts (window j's decisions are released with its labels, at the end of window
j + delay), refitted every ``refit_every`` windows, so every weight is fixed before the
record's label can be seen. Estimates are clipped to [q_floor, 1]; the floor of each
period (``q_min``) is fixed when the period's model is fitted, from the history alone.

:func:`gamma_hat` measures the estimation error from data a team has (Q2), and
:func:`true_gamma` gives the exact error in a simulation, where the truth is known.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import numpy as np
from scipy.stats import beta
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression

Q_FLOOR = 0.01  # design D35 (approved 2026-12-27): probabilities kept at or above 1%
REFIT_EVERY = 5
FLEX_MAX_RECORDS = 50_000  # D36: the flexible model is fitted on at most this many records
GAMMA_CAP = 10.0  # D36: M6's margin is capped here (no detection is possible beyond it)
HALF_LIFE = 10  # D38: a decision this many windows old counts half in M7's fits


def features(y_pred: np.ndarray, score: np.ndarray | None, window_size: int,
             rank: bool = False, position: bool = False) -> np.ndarray:
    """Columns: attack score (the prediction if no score), alert flag, the window's
    share of alerts and, with ``rank`` (D36), the share of the window's records with a
    lower score. Everything is known before any label of the window is released."""
    y_pred = np.asarray(y_pred)
    s = y_pred.astype(float) if score is None else np.asarray(score, dtype=float)
    win = np.arange(len(y_pred)) // window_size
    share = np.bincount(win, weights=(y_pred == 1).astype(float)) / window_size
    cols = [s, (y_pred == 1).astype(float), share[win]]
    if rank:
        r = np.empty(len(s))
        for w in range(int(win.max()) + 1 if len(s) else 0):
            rows = np.flatnonzero(win == w)
            order = np.argsort(s[rows], kind="stable")
            r[rows[order]] = np.arange(len(rows)) / window_size
        cols.append(r)
    if position:  # D38: the record's position in its window
        cols.append((np.arange(len(s)) % window_size) / window_size)
    return np.column_stack(cols)


class PropensityEstimator(ABC):
    """Learns P(labelled | features) from past records."""

    name: str

    @abstractmethod
    def fit(self, x: np.ndarray, labelled: np.ndarray, weight=None) -> "PropensityEstimator":
        ...

    @abstractmethod
    def predict(self, x: np.ndarray) -> np.ndarray:
        ...


@dataclass
class CountedRates(PropensityEstimator):
    """M2: two counted rates, one for alerts and one for other records."""

    name: str = "counted"
    rates: dict = field(default_factory=dict)

    def fit(self, x, labelled, weight=None):
        alert = x[:, 1] == 1
        lab = np.asarray(labelled, dtype=float)
        overall = lab.mean() if len(lab) else 0.0
        self.rates = {a: (lab[alert == a].mean() if np.any(alert == a) else overall)
                      for a in (True, False)}
        return self

    def predict(self, x):
        return np.where(x[:, 1] == 1, self.rates[True], self.rates[False])


@dataclass
class LogisticPropensity(PropensityEstimator):
    """M3: logistic regression on score, alert flag and the window's alert share."""

    name: str = "logistic"
    model: LogisticRegression | None = None

    def fit(self, x, labelled, weight=None):
        lab = np.asarray(labelled, dtype=int)
        if lab.min() == lab.max():  # one class only: a constant rate
            self.model, self._const = None, float(lab[0])
            return self
        self.model = LogisticRegression(C=1.0, max_iter=1000).fit(x, lab)
        return self

    def predict(self, x):
        if self.model is None:
            return np.full(len(x), self._const)
        return self.model.predict_proba(x)[:, 1]


@dataclass
class FlexiblePropensity(PropensityEstimator):
    """D36 M5: histogram gradient boosting on the features with the window rank; fitted
    on at most FLEX_MAX_RECORDS records sampled with a fixed seed. Monotone: the chance
    never falls as score, alert flag or rank rise, never rises with the alert share."""

    name: str = "flexible"
    model: HistGradientBoostingClassifier | None = None

    def fit(self, x, labelled, weight=None):
        lab = np.asarray(labelled, dtype=int)
        if weight is not None:  # D38: sample in proportion to the weights, fit unweighted
            w = np.asarray(weight, dtype=float)
            keep = np.sort(np.random.default_rng(0).choice(len(lab), FLEX_MAX_RECORDS,
                                                           replace=True, p=w / w.sum()))
            x, lab = x[keep], lab[keep]
        elif len(lab) > FLEX_MAX_RECORDS:
            keep = np.sort(np.random.default_rng(0).choice(len(lab), FLEX_MAX_RECORDS,
                                                           replace=False))
            x, lab = x[keep], lab[keep]
        if lab.min() == lab.max():
            self.model, self._const = None, float(lab[0])
            return self
        # score, alert, window alert share (workload), rank; position (D38) unconstrained
        mono = [1, 1, -1, 1] + [0] * (x.shape[1] - 4)
        self.model = HistGradientBoostingClassifier(
            max_iter=100, learning_rate=0.05, max_depth=3, min_samples_leaf=2000,
            monotonic_cst=mono, early_stopping=False, random_state=0).fit(x, lab)
        return self

    def predict(self, x):
        if self.model is None:
            return np.full(len(x), self._const)
        return self.model.predict_proba(x)[:, 1]


@dataclass
class TimeWeightedPropensity(FlexiblePropensity):
    """D38 M7: FlexiblePropensity with the window-position feature and weights
    0.5^(age / HALF_LIFE) (rolling_probabilities passes them; the fit samples records in
    proportion to them)."""

    name: str = "flexible_tw"


ESTIMATORS = {"counted": CountedRates, "logistic": LogisticPropensity,
              "flexible": FlexiblePropensity, "flexible_tw": TimeWeightedPropensity}
USES_RANK = {"flexible", "flexible_tw"}
USES_POSITION = {"flexible_tw"}
TIME_WEIGHTED = {"flexible_tw"}


@dataclass
class RollingEstimate:
    """Output of :func:`rolling_probabilities` for the whole windows of a stream."""

    q: np.ndarray  # estimated probability of each record
    q_min: np.ndarray  # the floor of each record's period (fixed at its fit)
    fits: list  # (first window, last window, records used) per period
    gamma_cum: np.ndarray | None = None  # D36: cumulative gamma_hat of each record's period


def rolling_probabilities(estimator: str, y_pred: np.ndarray, score: np.ndarray | None,
                          labelled: np.ndarray, window_size: int, delay: int,
                          history: tuple[np.ndarray, np.ndarray | None, np.ndarray] | None = None,
                          refit_every: int = REFIT_EVERY, q_floor: float = Q_FLOOR,
                          cumulative: bool = False) -> RollingEstimate:
    """Estimated labelling probability of every record, using only the past.

    ``history`` = (y_pred, score, labelled) of earlier records (the validation windows),
    used in every fit. A period's model is fitted at its first window w on the history
    plus stream windows j with j + delay < w.

    With ``cumulative`` (D36) every period also gets the gamma_hat of all records
    released before it, each with the probability it was given out of sample: stream
    records keep their period's estimate, history records get 2-fold cross-fitted
    estimates (first and second half of the history windows).
    """
    if not 0 < q_floor <= 1:
        raise ValueError("q_floor must be in (0, 1]")
    if refit_every < 1 or delay < 0:
        raise ValueError("refit_every >= 1 and delay >= 0 are required")
    y_pred, lab = np.asarray(y_pred), np.asarray(labelled, dtype=bool)
    n_windows = len(y_pred) // window_size
    cut = n_windows * window_size
    rank, pos = estimator in USES_RANK, estimator in USES_POSITION
    x = features(y_pred[:cut], None if score is None else np.asarray(score)[:cut], window_size,
                 rank, pos)
    if history is not None:
        hy, hs, hl = history
        n_h = (len(hy) // window_size) * window_size
        hx = features(np.asarray(hy)[:n_h], None if hs is None else np.asarray(hs)[:n_h],
                      window_size, rank, pos)
        hl = np.asarray(hl, dtype=bool)[:n_h]
    else:
        hx, hl = np.empty((0, x.shape[1])), np.empty(0, dtype=bool)
    q, q_min, fits = np.empty(cut), np.empty(cut), []
    gamma_cum = np.empty(cut) if cumulative else None
    if cumulative:
        half = (len(hl) // window_size // 2) * window_size
        if half == 0:
            raise ValueError("cumulative gamma_hat needs at least 2 history windows")
        h_oos = np.empty(len(hl))
        for fit_rows, pred_rows in ((slice(half, None), slice(0, half)),
                                    (slice(0, half), slice(half, None))):
            m = ESTIMATORS[estimator]().fit(hx[fit_rows], hl[fit_rows])
            h_oos[pred_rows] = np.clip(m.predict(hx[pred_rows]), q_floor, 1.0)
    for start in range(0, n_windows, refit_every):
        stop = min(start + refit_every, n_windows)
        known = max(0, start - delay) * window_size  # windows j < start - delay
        fx = np.vstack([hx, x[:known]])
        fl = np.concatenate([hl, lab[:known]])
        if len(fl) == 0:
            raise ValueError("no labelling history before the first window")
        weight = None
        if estimator in TIME_WEIGHTED:  # D38: age in windows from this period's start
            n_hw = len(hl) // window_size
            win = np.concatenate([np.arange(len(hl)) // window_size - n_hw,
                                  np.arange(known) // window_size])
            weight = 0.5 ** ((start - win) / HALF_LIFE)
        model = ESTIMATORS[estimator]().fit(fx, fl, weight)
        floor = max(q_floor, float(np.clip(model.predict(fx), 0, 1).min()))
        rows = slice(start * window_size, stop * window_size)
        q[rows] = np.clip(model.predict(x[rows]), floor, 1.0)
        q_min[rows] = floor
        if cumulative:
            gamma_cum[rows] = gamma_hat(np.concatenate([h_oos, q[:known]]),
                                        np.concatenate([hl, lab[:known]]))
        fits.append((start, stop - 1, len(fl)))
    return RollingEstimate(q, q_min, fits, gamma_cum)


def gamma_hat(q_hat: np.ndarray, labelled: np.ndarray, n_groups: int = 10,
              level: float = 0.95) -> float:
    """Measured estimation error (Q2): records are grouped by estimated probability
    (equal-count groups); in each group the labelled share's Clopper-Pearson interval at
    ``level`` (Bonferroni over groups) is compared with the mean estimate. Returns the
    largest ratio max(upper / estimate, estimate / lower), at least 1. Group averages can
    hide errors of single records, which the simulations measure with true_gamma."""
    q_hat, lab = np.asarray(q_hat, dtype=float), np.asarray(labelled, dtype=bool)
    order = np.argsort(q_hat, kind="stable")
    alpha = (1 - level) / n_groups
    worst = 1.0
    for g in np.array_split(order, n_groups):
        if len(g) == 0:
            continue
        n, k, qbar = len(g), int(lab[g].sum()), float(q_hat[g].mean())
        lo = beta.ppf(alpha / 2, k, n - k + 1) if k > 0 else 0.0
        hi = beta.ppf(1 - alpha / 2, k + 1, n - k) if k < n else 1.0
        worst = max(worst, hi / qbar, qbar / lo if lo > 0 else np.inf)
    return float(worst)


def true_gamma(q_true: np.ndarray, q_hat: np.ndarray) -> float:
    """Exact estimation error in a simulation: the largest ratio between true and
    estimated probability, either way, over records."""
    q_true, q_hat = np.asarray(q_true, dtype=float), np.asarray(q_hat, dtype=float)
    if np.any(q_true <= 0) or np.any(q_hat <= 0):
        return float("inf")
    return float(max(np.max(q_true / q_hat), np.max(q_hat / q_true)))
