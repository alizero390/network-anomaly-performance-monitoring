"""Paper 2 step 1: labelling processes L1-L5, estimated probabilities and the margin."""

import numpy as np
import pytest

from nadmon import anytime_valid as av
from nadmon.policies import (AlertFirstPolicy, HabitChangePolicy, HiddenFactorPolicy,
                             ScorePolicy, WorkloadAlertFirstPolicy)
from nadmon.propensity import Unweighted
from nadmon.propensity_estimation import (gamma_hat, rolling_probabilities,
                                          true_gamma)

W = 1000


def _stream(n_windows=20, seed=0, alert_share=0.2):
    rng = np.random.default_rng(seed)
    n = n_windows * W
    y = (rng.random(n) < alert_share).astype(int)
    score = np.clip(np.where(y == 1, rng.beta(5, 2, n), rng.beta(2, 5, n)), 0, 1)
    pred = (score >= 0.5).astype(int)
    return y, pred, score


# ---- margin ------------------------------------------------------------------------

def test_margin_one_is_paper1_exactly():
    y, p, _ = _stream(3)
    q = AlertFirstPolicy().probabilities(p)
    for cls, th in ((1, 0.1288), (0, 0.0332)):
        a = av.increments(y, p, q, th, cls, 0.1)
        b = av.increments(y, p, q, th, cls, 0.1, gamma=1.0)
        assert np.array_equal(a, b)


@pytest.mark.parametrize("gamma", [1.05, 1.25, 1.5, 2.0])
def test_margin_increments_bounded_below_and_threshold(gamma):
    theta = 0.1288
    e = np.array([0, 1])
    q = np.array([0.05, 0.05])
    v = av.increments(np.array([1, 1]), 1 - e, q, theta, 1, 0.05, gamma)
    assert v.min() == pytest.approx(-1.0)
    m = av.threshold_with_margin(theta, gamma)
    # expected increment (pi = q) changes sign exactly at the raised threshold
    assert m * v[1] + (1 - m) * v[0] == pytest.approx(0.0, abs=1e-12)
    assert av.threshold_with_margin(theta, 1.0) == theta


@pytest.mark.parametrize("gamma", [1.1, 1.25, 1.5])
def test_lemma_worst_case_mean_not_positive(gamma):
    """At the null boundary (miss rate theta) the expected increment is <= 0 for any
    true/estimated ratios in [1/G, G], chosen separately for misses and detections."""
    theta = 0.1288
    ratios = np.linspace(1 / gamma, gamma, 11)
    for r_miss in ratios:
        for r_det in ratios:
            mean = theta * r_miss * (1 - theta) / gamma - (1 - theta) * r_det * gamma * theta
            assert mean <= 1e-15


def test_av_alarms_accepts_per_record_floor_and_margin():
    y, p, score = _stream(12, 1)
    pol = AlertFirstPolicy()
    lab = pol.draw(p, 3)
    q = pol.probabilities(p)
    thr = {"miss": 0.1288, "fp": 0.0332}
    a = av.av_alarms(y, p, lab, q, 0.1, W, thr)
    b = av.av_alarms(y, p, lab, q, np.full(len(y), 0.1), W, thr)
    assert a == b
    c = av.av_alarms(y, p, lab, q, 0.1, W, thr, gamma=1.25)
    assert len(c) <= len(a) + 1  # runs; a wider margin never needs more evidence here


# ---- labelling processes --------------------------------------------------------------

def test_score_policy_end_points_and_monotone():
    pol = ScorePolicy(0.02, 0.95)
    q = pol.probabilities(None, np.array([0.0, 0.5, 1.0]))
    assert q[0] == pytest.approx(0.02) and q[2] == pytest.approx(0.95)
    assert q[0] < q[1] < q[2] and pol.q_min == 0.02
    with pytest.raises(ValueError):
        pol.probabilities(None)


def test_workload_policy_scales_down_busy_windows():
    pol = WorkloadAlertFirstPolicy(0.9, 0.1, capacity=100, window_size=W)
    pred = np.zeros(2 * W, int)
    pred[:50] = 1  # quiet window: 50 alerts
    pred[W:W + 400] = 1  # busy window: 400 alerts
    q = pol.probabilities(pred)
    assert q[60] == pytest.approx(0.1) and q[W + 500] == pytest.approx(0.1 * 100 / 400)
    assert q[0] == 0.9 and pol.q_min == pytest.approx(0.1 * 100 / W)


def test_habit_change_halves_audit_from_window_10():
    base = AlertFirstPolicy(0.9, 0.1)
    pol = HabitChangePolicy(base, start_window=10, factor=0.5)
    pred = np.zeros(12 * W, int)
    q = pol.probabilities(pred, window_size=W)
    assert q[9 * W] == 0.1 and q[10 * W] == 0.05 and pol.q_min == 0.05


def test_hidden_factor_uses_true_labels_only_for_missed_attacks():
    pol = HiddenFactorPolicy(AlertFirstPolicy(0.9, 0.1), gamma_true=1.5)
    pred = np.array([0, 0, 1, 1])
    y = np.array([0, 1, 0, 1])
    assert pol.probabilities(pred, y_true=y).tolist() == pytest.approx([0.1, 0.15, 0.9, 0.9])
    with pytest.raises(ValueError):
        pol.probabilities(pred)
    assert pol.draw(pred, 1, y_true=y).shape == (4,)


def test_unweighted_source():
    q, qmin = Unweighted().for_monitor(np.zeros(5))
    assert q.tolist() == [1.0] * 5 and qmin == 1.0


# ---- estimation ----------------------------------------------------------------------

def test_logistic_recovers_score_policy():
    y, pred, score = _stream(30, 2)
    pol = ScorePolicy()
    q_true = pol.probabilities(pred, score)
    lab = pol.draw(pred, 5, score)
    hist = _stream(10, 3)
    h_lab = pol.draw(hist[1], 6, hist[2])
    est = rolling_probabilities("logistic", pred, score, lab, W, delay=5,
                                history=(hist[1], hist[2], h_lab))
    g_true = true_gamma(q_true, est.q)
    assert g_true < 1.25
    # the measured value is an upper confidence bound: never below the truth here, but
    # wide when few low-probability records are labelled (about 1.5 on 30 windows)
    assert g_true <= gamma_hat(est.q, lab) < 2


def test_counted_rates_miss_score_dependence():
    y, pred, score = _stream(30, 2)
    pol = ScorePolicy()
    lab = pol.draw(pred, 5, score)
    est = rolling_probabilities("counted", pred, score, lab, W, delay=5,
                                history=(pred[:5 * W], score[:5 * W], lab[:5 * W]))
    assert true_gamma(pol.probabilities(pred, score), est.q) > 1.5


def test_rolling_uses_only_the_past():
    y, pred, score = _stream(20, 4)
    lab = ScorePolicy().draw(pred, 1, score)
    hist = (pred[:3 * W], score[:3 * W], lab[:3 * W])
    a = rolling_probabilities("logistic", pred, score, lab, W, 5, history=hist)
    lab2 = lab.copy()
    lab2[8 * W:] = ~lab2[8 * W:]  # change every decision from window 8 on
    b = rolling_probabilities("logistic", pred, score, lab2, W, 5, history=hist)
    # fits at windows 0, 5 and 10 use decisions of windows < 5 only; the fit at 15 sees 8, 9
    assert np.array_equal(a.q[:15 * W], b.q[:15 * W])
    assert not np.array_equal(a.q[15 * W:], b.q[15 * W:])
    assert np.all(a.q >= a.q_min) and np.all(a.q_min >= 0.01)


def test_gamma_hat_flags_a_wrong_model():
    rng = np.random.default_rng(0)
    q_true = np.full(50_000, 0.1)
    lab = rng.random(50_000) < q_true
    assert gamma_hat(q_true, lab) < 1.25  # an upper bound: about 1.2 at 5,000 per group
    assert gamma_hat(q_true * 2, lab) > 1.8
