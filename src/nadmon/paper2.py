"""Paper 2 (RESEARCH_DECISIONS.md D35): monitors M0-M4 under labelling processes L1-L5.

One function, :func:`run_stream`, takes one stream (true labels, predictions, attack
scores) and a labelling history, draws the labels of every process and returns the alarm
windows of every monitor, plus the measured and the true estimation error of each refit
period. ``scripts/run_paper2.py`` applies it to Paper 1's controlled streams.

Labels of window w are released at the end of window w + delay; AV_ipw reads them in
release order, so delay is a shift of alarm times (as in D24-D30). Settings are read from
``configs/paper2.toml``; the defaults below are the approved values.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

import numpy as np

from nadmon import anytime_valid as av
from nadmon import baselines_p2 as bp2
from nadmon.policies import (HabitChangePolicy, HiddenFactorPolicy, LabellingPolicy,
                             ScorePolicy, TopKAuditPolicy, WorkloadAlertFirstPolicy)
from nadmon.propensity_estimation import (GAMMA_CAP, gamma_hat, rolling_probabilities,
                                          true_gamma)


@dataclass(frozen=True)
class Settings:
    window_size: int = 5000
    delay: int = 5
    capacity: int = 1000
    score_low: float = 0.02
    score_high: float = 0.95
    audit: float = 0.025
    habit_start: int = 10
    habit_factor: float = 0.5
    gamma_true: tuple = (1.25, 1.5, 2.0)
    gammas: tuple = (1.05, 1.1, 1.25, 1.5)
    refit_every: int = 5
    q_floor: float = 0.01
    design: str = "D35"  # "D36": L5s instead of L5, monitors M5 and M6, cumulative gamma_hat;
    # "D38": as D36 but only M0, M1 and the time-weighted M7, M8 ("D38+M5" also runs M5, M6:
    # used by the test that D38's code reproduces D36); "D39": M0, M1, M5, M6 and the
    # published comparison methods B1-B3


def read_settings(path: Path) -> tuple[Settings, int]:
    """Settings and the number of history windows from configs/paper2.toml."""
    raw = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    known = {f.name for f in fields(Settings)}
    extra = set(raw) - known - {"history_windows"}
    if extra:
        raise ValueError(f"unknown settings: {sorted(extra)}")
    vals = {k: tuple(v) if isinstance(v, list) else v for k, v in raw.items() if k in known}
    if vals.get("design", "D35") not in ("D35", "D36", "D38", "D38+M5", "D39"):
        raise ValueError("design must be D35, D36 or D38")
    return Settings(**vals), int(raw.get("history_windows", 10))


def processes(s: Settings) -> dict[str, LabellingPolicy]:
    """The labelling processes L1-L5 of D35, by name."""
    l2 = WorkloadAlertFirstPolicy(0.9, 0.1, s.capacity, s.window_size)
    out = {"L1": ScorePolicy(s.score_low, s.score_high), "L2": l2,
           "L3": TopKAuditPolicy(s.capacity, s.audit),
           "L4": HabitChangePolicy(l2, s.habit_start, s.habit_factor)}
    for g in s.gamma_true:
        if s.design in ("D36", "D38", "D38+M5", "D39"):
            out[f"L5s_g{g:g}"] = HiddenFactorPolicy(l2, g, normals_down=True)
        else:
            out[f"L5_g{g:g}"] = HiddenFactorPolicy(l2, g)
    return out


def _probabilities(pol: LabellingPolicy, y, p, score, W) -> np.ndarray:
    if isinstance(pol, HiddenFactorPolicy):
        return pol.probabilities(p, score, W, y_true=y)
    return pol.probabilities(p, score, W)


def _draw(pol: LabellingPolicy, y, p, score, W, seed) -> np.ndarray:
    if isinstance(pol, TopKAuditPolicy):
        return pol.draw(p, seed, score, W)
    q = _probabilities(pol, y, p, score, W)
    return np.random.default_rng(seed).random(len(q)) < q


def _history_policy(pol: LabellingPolicy) -> LabellingPolicy:
    """History comes from before the stream: a habit change has not happened yet."""
    return pol.base if isinstance(pol, HabitChangePolicy) else pol


def run_stream(y, p, score, history, seed: int, thresholds: dict, s: Settings = Settings(),
               stop_when=None, only: list[str] | None = None, b_inputs=None):
    """Alarms and estimation errors of one stream.

    ``history`` = (y, p, score) of earlier records (whole windows), labelled here with
    each process's own rule. Returns (alarms, errors): alarms maps (process, monitor) to
    alarm data windows (delay 0); errors is a list of dicts, one per process, estimator
    and refit period, with gamma_hat and true_gamma. D39's B2 needs ``b_inputs`` =
    (calibration, settings with m_min, max_span, drop, consecutive, rearm); without it B2
    is skipped.
    """
    W = s.window_size
    y, p, score = np.asarray(y), np.asarray(p), np.asarray(score, dtype=float)
    hy, hp, hs = (np.asarray(a) for a in history)
    cut = (len(y) // W) * W
    alarms, errors = {}, []
    for c, (name, pol) in enumerate(processes(s).items()):
        if only is not None and name not in only:
            continue
        lab = _draw(pol, y, p, score, W, seed + 100 * c)
        h_lab = _draw(_history_policy(pol), hy, hp, hs, W, seed + 100 * c + 50)
        q_true = _probabilities(pol, y, p, score, W)
        run = lambda q, qmin, g=1.0: av.av_alarms(  # noqa: E731
            y, p, lab, q, qmin, W, thresholds, stop_when=stop_when, gamma=g)
        if pol.q_min > 0:
            alarms[(name, "M0")] = run(q_true, pol.q_min)
        alarms[(name, "M1")] = run(np.ones(len(y)), 1.0)
        d36 = s.design in ("D36", "D38", "D38+M5", "D39")
        if s.design == "D39":
            ests = [("flexible", "M5")]
        elif s.design == "D38":
            ests = [("flexible_tw", "M7")]
        elif s.design == "D38+M5":
            ests = [("flexible", "M5"), ("flexible_tw", "M7")]
        else:
            ests = [("counted", "M2"), ("logistic", "M3")] + ([("flexible", "M5")] if d36 else [])
        margin_name = {"flexible": "M6", "flexible_tw": "M8"}
        for est, mon in ests:
            r = rolling_probabilities(est, p, score, lab, W, s.delay, (hp, hs, h_lab),
                                      s.refit_every, s.q_floor,
                                      cumulative=d36 and est != "counted")
            alarms[(name, mon)] = run(r.q, r.q_min)
            if est == "logistic":
                for g in s.gammas:
                    alarms[(name, f"M4_g{g:g}")] = run(r.q, r.q_min, g)
            if est in margin_name:
                margin = np.minimum(np.maximum(r.gamma_cum, 1.0), GAMMA_CAP)
                alarms[(name, margin_name[est])] = run(r.q, r.q_min, margin)
            if s.design == "D39" and est == "flexible":
                # full-length arrays (records after the last whole window are never used)
                tail = len(y) - len(r.q)
                qf = np.concatenate([r.q, np.ones(tail)])
                qminf = np.concatenate([r.q_min, np.ones(tail)])
                alarms[(name, "B1")] = bp2.asymptotic_cs_alarms(
                    y, p, lab, qf, W, thresholds, stop_when=stop_when)
                if b_inputs is not None:
                    alarms[(name, "B2")] = bp2.b_ipw_ess_alarms(
                        y, p, lab, qf, W, b_inputs[0], b_inputs[1], s.delay)
                eps = np.minimum(np.maximum(r.gamma_cum, 1.0) - 1.0, bp2.EPS_CAP)
                thr_eps = {k: np.concatenate([bp2.envelope_threshold(v, eps), np.full(tail, v)])
                           for k, v in thresholds.items()}
                alarms[(name, "B3")] = av.av_alarms(y, p, lab, qf, qminf, W, thr_eps,
                                                    stop_when=stop_when)
            for first, last, n_fit in r.fits:
                rows = slice(first * W, (last + 1) * W)
                row = {"process": name, "estimator": est, "first_window": first,
                       "last_window": last, "fit_records": n_fit,
                       "gamma_hat": gamma_hat(r.q[rows], lab[:cut][rows]),
                       "true_gamma": true_gamma(q_true[:cut][rows], r.q[rows])}
                if r.gamma_cum is not None:
                    row["gamma_cum"] = float(r.gamma_cum[first * W])
                errors.append(row)
    return alarms, errors
