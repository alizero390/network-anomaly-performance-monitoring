"""Paper 2 runner (D35): settings file and one synthetic stream."""

from dataclasses import replace

import numpy as np
import pytest

from nadmon import paper2 as p2
from nadmon.config import PROJECT_DIR


def test_config_matches_the_approved_design():
    s, n_hist = p2.read_settings(PROJECT_DIR / "configs" / "paper2.toml")
    assert s == p2.Settings() and n_hist == 10
    assert list(p2.processes(s)) == ["L1", "L2", "L3", "L4", "L5_g1.25", "L5_g1.5", "L5_g2"]


def test_run_stream_gives_every_monitor_and_error_rows():
    s = replace(p2.Settings(), window_size=1000, capacity=200)
    rng = np.random.default_rng(0)
    n = 20 * 1000
    y = (rng.random(n) < 0.2).astype(int)
    score = np.where(y == 1, rng.beta(6, 1.5, n), rng.beta(1, 12, n))
    p = (score >= 0.5).astype(int)
    hy = y[:5000].copy()
    alarms, errors = p2.run_stream(y, p, score, (hy, p[:5000], score[:5000]), 1,
                                   {"miss": 0.1288, "fp": 0.0332}, s, only=["L1", "L3"])
    monitors = {m for (_, m) in alarms}
    assert monitors == {"M0", "M1", "M2", "M3", "M4_g1.05", "M4_g1.1", "M4_g1.25", "M4_g1.5"}
    assert {e["process"] for e in errors} == {"L1", "L3"}
    assert all(e["gamma_hat"] >= 1 and e["true_gamma"] >= 1 for e in errors)
    # same seed, same result
    again, _ = p2.run_stream(y, p, score, (hy, p[:5000], score[:5000]), 1,
                             {"miss": 0.1288, "fp": 0.0332}, s, only=["L1", "L3"])
    assert again == alarms


def _synthetic(n_windows=20, W=1000, seed=0):
    rng = np.random.default_rng(seed)
    n = n_windows * W
    y = (rng.random(n) < 0.2).astype(int)
    score = np.where(y == 1, rng.beta(6, 1.5, n), rng.beta(1, 12, n))
    return y, (score >= 0.5).astype(int), score


def test_d36_config_and_processes():
    s, _ = p2.read_settings(PROJECT_DIR / "configs" / "paper2_d36.toml")
    assert s.design == "D36" and s.gamma_true == (1.5, 2.0, 3.0)
    assert s == replace(p2.Settings(), design="D36", gamma_true=(1.5, 2.0, 3.0))
    assert list(p2.processes(s))[-3:] == ["L5s_g1.5", "L5s_g2", "L5s_g3"]


def test_d36_reproduces_d35_monitors_and_adds_m5_m6():
    W = 1000
    y, p, score = _synthetic(20, W)
    hist = _synthetic(6, W, seed=1)
    base = replace(p2.Settings(), window_size=W, capacity=200)
    thr = {"miss": 0.1288, "fp": 0.0332}
    a35, _ = p2.run_stream(y, p, score, hist, 3, thr, base, only=["L1", "L3"])
    a36, e36 = p2.run_stream(y, p, score, hist, 3, thr, replace(base, design="D36"),
                             only=["L1", "L3"])
    for key, val in a35.items():
        assert a36[key] == val  # M0-M4 unchanged on the same draws
    assert {m for (_, m) in a36} - {m for (_, m) in a35} == {"M5", "M6"}
    cum = [e["gamma_cum"] for e in e36 if e["estimator"] == "flexible"]
    assert cum and all(g >= 1 for g in cum)


def test_flexible_model_follows_the_triage_step():
    from nadmon.policies import TopKAuditPolicy
    from nadmon.propensity_estimation import rolling_probabilities
    W = 5000
    y, p, score = _synthetic(20, W, seed=11)
    hist = _synthetic(10, W, seed=12)
    pol = TopKAuditPolicy(1000, 0.025)
    # label seeds differ from the data seeds: equal seeds would tie labels to classes
    lab, h_lab = pol.draw(p, 101, score, W), pol.draw(hist[1], 102, hist[2], W)
    q_true = pol.probabilities(p, score, W)
    flex = rolling_probabilities("flexible", p, score, lab, W, 5, (hist[1], hist[2], h_lab))
    logi = rolling_probabilities("logistic", p, score, lab, W, 5, (hist[1], hist[2], h_lab))
    audited = q_true < 1
    err_flex = np.median(np.abs(np.log(flex.q[audited] / 0.025)))
    err_logi = np.median(np.abs(np.log(logi.q[audited] / 0.025)))
    assert err_flex < err_logi and err_flex < np.log(1.1)


def test_hidden_factor_both_ways():
    from nadmon.policies import AlertFirstPolicy, HiddenFactorPolicy
    pol = HiddenFactorPolicy(AlertFirstPolicy(0.9, 0.1), 2.0, normals_down=True)
    q = pol.probabilities(np.array([0, 0, 1, 1]), y_true=np.array([0, 1, 0, 1]))
    assert q.tolist() == [0.05, 0.2, 0.9, 0.9] and pol.q_min == 0.05


def test_d38_config_and_reproduction_of_m5_m6():
    s38, _ = p2.read_settings(PROJECT_DIR / "configs" / "paper2_d38.toml")
    s36, _ = p2.read_settings(PROJECT_DIR / "configs" / "paper2_d36.toml")
    assert replace(s38, design="D36") == s36
    W = 1000
    y, p, score = _synthetic(20, W)
    hist = _synthetic(6, W, seed=1)
    base = replace(s36, window_size=W, capacity=200)
    thr = {"miss": 0.1288, "fp": 0.0332}
    a36, _ = p2.run_stream(y, p, score, hist, 3, thr, base, only=["L1"])
    a38, _ = p2.run_stream(y, p, score, hist, 3, thr, replace(base, design="D38"), only=["L1"])
    assert {m for (_, m) in a38} == {"M0", "M1", "M7", "M8"}
    both, _ = p2.run_stream(y, p, score, hist, 3, thr, replace(base, design="D38+M5"),
                            only=["L1"])
    for m in ("M0", "M1", "M5", "M6"):  # D38's code reproduces D36 on the same draws
        assert both[("L1", m)] == a36[("L1", m)]
    for m in ("M0", "M1", "M7", "M8"):
        assert both[("L1", m)] == a38[("L1", m)]


def test_position_feature_follows_ties_broken_by_arrival():
    from nadmon.policies import TopKAuditPolicy
    from nadmon.propensity_estimation import rolling_probabilities
    W = 5000
    y, p, score = _synthetic(15, W, seed=31)
    hist = _synthetic(10, W, seed=32)
    score, hs = score.copy(), hist[2].copy()
    score[score > 0.8], hs[hs > 0.8] = 1.0, 1.0  # many tied top scores, as LUFlow rf
    pol = TopKAuditPolicy(500, 0.025)
    lab, h_lab = pol.draw(p, 103, score, W), pol.draw(hist[1], 104, hs, W)
    q_true = pol.probabilities(p, score, W)
    tied = score == 1.0
    out = {}
    for est in ("flexible", "flexible_tw"):
        r = rolling_probabilities(est, p, score, lab, W, 5, (hist[1], hs, h_lab))
        out[est] = np.median(np.abs(np.log(r.q[tied] / q_true[tied])))
    assert out["flexible_tw"] < out["flexible"] / 2


def test_time_weighting_adapts_faster_after_a_habit_change():
    from nadmon.policies import AlertFirstPolicy, HabitChangePolicy
    from nadmon.propensity_estimation import rolling_probabilities
    W = 5000
    y, p, score = _synthetic(40, W, seed=41)
    hist = _synthetic(10, W, seed=42)
    pol = HabitChangePolicy(AlertFirstPolicy(0.9, 0.1), 10, 0.5)
    lab = pol.draw(p, 105, score, W)
    h_lab = AlertFirstPolicy(0.9, 0.1).draw(hist[1], 106)
    q_true = pol.probabilities(p, score, W)
    late = np.zeros(len(p), bool)
    late[25 * W:40 * W] = True
    late &= p == 0  # predicted normal: the records whose audit rate halved
    errs = {}
    for est in ("flexible", "flexible_tw"):
        q = rolling_probabilities(est, p, score, lab, W, 5, (hist[1], hist[2], h_lab)).q
        errs[est] = np.median(np.abs(np.log(q[late] / q_true[late])))
    # typical error after the change: time weighting moves towards the new rate faster
    # (worst-record ratios are too noisy for this comparison)
    assert errs["flexible_tw"] < errs["flexible"]


def test_envelope_threshold_and_cs_radius():
    from nadmon import baselines_p2 as bp2
    theta = 0.1288
    assert bp2.envelope_threshold(theta, 0.0) == pytest.approx(theta)
    t = float(bp2.envelope_threshold(theta, 0.2))
    # at the raised threshold the worst-case mean of the weighted increment is zero
    assert 1.2 * theta * (1 - t) - 0.8 * (1 - theta) * t == pytest.approx(0, abs=1e-12)
    r1 = bp2.normal_mixture_radius(1000, 1.0, 0.01, 1e-4)
    r2 = bp2.normal_mixture_radius(100000, 1.0, 0.01, 1e-4)
    assert r2 < r1 and np.isinf(bp2.normal_mixture_radius(1, 1.0, 0.01, 1e-4))


def test_d39_runs_all_comparison_methods_and_reproduces_d36():
    W = 1000
    y, p, score = _synthetic(20, W)
    hist = _synthetic(6, W, seed=1)
    s36, _ = p2.read_settings(PROJECT_DIR / "configs" / "paper2_d36.toml")
    s39, _ = p2.read_settings(PROJECT_DIR / "configs" / "paper2_d39.toml")
    assert replace(s39, design="D36") == s36
    base = replace(s36, window_size=W, capacity=200)
    thr = {"miss": 0.1288, "fp": 0.0332}
    a36, _ = p2.run_stream(y, p, score, hist, 3, thr, base, only=["L1"])
    a39, _ = p2.run_stream(y, p, score, hist, 3, thr, replace(base, design="D39"), only=["L1"])
    assert {m for (_, m) in a39} == {"M0", "M1", "M5", "M6", "B1", "B3"}  # B2 needs b_inputs
    for m in ("M0", "M1", "M5", "M6"):
        assert a39[("L1", m)] == a36[("L1", m)]


def test_b1_rarely_alarms_on_a_healthy_stream_and_catches_a_big_drop():
    from nadmon import baselines_p2 as bp2
    rng = np.random.default_rng(5)
    W, n_w = 1000, 30
    n = W * n_w
    y = (rng.random(n) < 0.3).astype(int)
    p = np.where(rng.random(n) < 0.95, y, 1 - y)
    lab = rng.random(n) < 0.3
    q = np.full(n, 0.3)
    thr = {"miss": 0.12, "fp": 0.08}
    assert bp2.asymptotic_cs_alarms(y, p, lab, q, W, thr) == []
    p2_ = p.copy()
    late = (np.arange(n) >= 15 * W) & (y == 1) & (rng.random(n) < 0.4)
    p2_[late] = 0
    assert bp2.asymptotic_cs_alarms(y, p2_, lab, q, W, thr)[0] >= 15
