"""Tests for the Podkopaev-Ramdas baseline of D28 (nadmon.sequential_risk)."""

from __future__ import annotations

import numpy as np
import pytest

from nadmon import sequential_risk as sr
from nadmon import theory as th


def test_lower_sequence_rarely_crosses_the_true_mean_at_any_time():
    rng = np.random.default_rng(0)
    alpha, crossed = 0.05, 0
    for _ in range(300):
        x = (rng.random(3000) < 0.1).astype(float)
        crossed += bool((sr.pm_eb_lower(x, alpha) > 0.1).any())
    assert crossed / 300 <= alpha  # time-uniform: at most alpha of runs ever cross


def test_lower_sequence_tightens_and_detects_a_higher_mean():
    rng = np.random.default_rng(1)
    x = (rng.random(20000) < 0.3).astype(float)
    lower = sr.pm_eb_lower(x, 0.05)
    assert lower[-1] > 0.28 and lower[-1] < 0.3
    assert lower[100] < lower[-1]
    with pytest.raises(ValueError):
        sr.pm_eb_lower(np.array([1.5]), 0.05)


def test_upper_bound_covers_the_reference_mean():
    rng = np.random.default_rng(2)
    x = (rng.random(50000) < 0.02).astype(float)
    ub = sr.upper_bound(x, 0.025)
    assert x.mean() < ub < x.mean() + 0.005
    assert sr.upper_bound(np.array([]), 0.025) == 1.0


def test_tolerances_match_the_calibrated_f1_margin():
    pi0, r0, f1 = 0.198035, 0.967868, 0.972821
    fpr0 = th.fpr_from_reference(f1, r0, pi0)
    tol = sr.tolerances(pi0, r0, fpr0, 0.05)
    assert tol["miss"] == pytest.approx(0.0924, abs=1e-4)
    assert tol["fp"] == pytest.approx(0.0266, abs=1e-4)
    assert tol["err"] == pytest.approx(0.0183, abs=1e-4)
    assert th.calibrated_f1(r0 - tol["miss"], fpr0, pi0) == pytest.approx(f1 - 0.05)
    assert th.calibrated_f1(r0, fpr0 + tol["fp"], pi0) == pytest.approx(f1 - 0.05)


def _stream(miss_before: float, miss_after: float, n_windows=40, W=2000, onset=20, seed=3):
    rng = np.random.default_rng(seed)
    y = (rng.random(n_windows * W) < 0.2).astype(int)
    window = np.arange(len(y)) // W
    miss = np.where(window < onset, miss_before, miss_after)
    p = np.where(y == 1, (rng.random(len(y)) >= miss).astype(int),
                 (rng.random(len(y)) < 0.005).astype(int))
    return y, p, W


def test_per_class_test_detects_a_recall_drop_after_onset_and_not_before():
    y, p, W = _stream(0.03, 0.20)
    ref = sr.reference_bounds(y[: 20 * W], p[: 20 * W], 0.025, 0.0125)
    thr = {k: ref[k] + v for k, v in {"err": 0.018, "miss": 0.092, "fp": 0.027}.items()}
    alarms = sr.pr_alarms(y, p, np.ones(len(y), bool), W, "per_class", thr)
    assert alarms and min(alarms) >= 20


def test_error_form_misses_a_recall_drop_hidden_by_fewer_attacks():
    # Proposition 1: recall falls but attacks become rare, so the error rate does not rise.
    rng = np.random.default_rng(4)
    W, n_w, onset = 2000, 40, 20
    window = np.arange(W * n_w) // W
    share = np.where(window < onset, 0.2, 0.03)
    y = (rng.random(W * n_w) < share).astype(int)
    miss = np.where(window < onset, 0.03, 0.25)
    p = np.where(y == 1, (rng.random(len(y)) >= miss).astype(int),
                 (rng.random(len(y)) < 0.005).astype(int))
    lab = np.ones(len(y), bool)
    ref = sr.reference_bounds(y[: onset * W], p[: onset * W], 0.025, 0.0125)
    thr = {k: ref[k] + v for k, v in {"err": 0.018, "miss": 0.092, "fp": 0.027}.items()}
    assert sr.pr_alarms(y, p, lab, W, "error", thr) == []
    assert sr.pr_alarms(y, p, lab, W, "per_class", thr)  # per-class sees it


def test_resets_and_stopping_rule():
    y, p, W = _stream(0.30, 0.30)  # degraded from the start
    lab = np.ones(len(y), bool)
    thr = {"err": 0.0, "miss": 0.05, "fp": 0.5}
    alarms = sr.pr_alarms(y, p, lab, W, "per_class", thr)
    assert len(alarms) > 3 and alarms == sorted(set(alarms))
    assert sr.pr_alarms(y, p, lab, W, "per_class", thr, stop_when=lambda w: True) == alarms[:1]
    with pytest.raises(ValueError):
        sr.pr_alarms(y, p, lab, W, "other", thr)


def test_script_thresholds_add_the_tolerance_to_the_reference_bound():
    import importlib.util
    import sys

    from nadmon.config import PROJECT_DIR

    sys.path.insert(0, str(PROJECT_DIR / "scripts"))
    spec = importlib.util.spec_from_file_location(
        "run_pr_baseline", PROJECT_DIR / "scripts" / "run_pr_baseline.py")
    pr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pr)
    rng = np.random.default_rng(5)
    y = (rng.random(100_000) < 0.2).astype(int)
    p = np.where(y == 1, rng.random(len(y)) < 0.97, rng.random(len(y)) < 0.005).astype(int)
    thr = pr.thresholds_from(y, p)
    for k in ("err", "miss", "fp"):
        assert thr[k] == pytest.approx(thr[f"ub_{k}"] + thr[f"tol_{k}"])
    assert thr["ub_miss"] > 1 - thr["recall0"] and thr["ub_fp"] > thr["fpr0"]
    assert set(pr.FORMS) == {"PR_error", "PR_per_class"}
