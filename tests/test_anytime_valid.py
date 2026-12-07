"""Tests for the weighted anytime-valid monitor (D29)."""

import numpy as np
import pytest

from nadmon import anytime_valid as av

W = 1000
THETA = {"miss": 0.10, "fp": 0.02}


def _stream(rng, n_windows, miss, fpr, pi=0.2, change_at=None, miss_after=None):
    n = n_windows * W
    y = (rng.random(n) < pi).astype(int)
    m = np.full(n, miss)
    if change_at is not None:
        m[change_at * W:] = miss_after
    p = np.where(y == 1, (rng.random(n) >= m).astype(int), (rng.random(n) < fpr).astype(int))
    return y, p


def _alert_first(rng, p):
    q, q_min = av.labelling_probabilities(p, "alert_first")
    return rng.random(len(p)) < q, q, q_min


def test_labelling_probabilities():
    q, q_min = av.labelling_probabilities(np.array([1, 0, 1]), "alert_first")
    assert q.tolist() == [0.9, 0.1, 0.9] and q_min == 0.1
    q, q_min = av.labelling_probabilities(np.array([1, 0]), "p20")
    assert q.tolist() == [0.2, 0.2] and q_min == 0.2
    with pytest.raises(ValueError):
        av.labelling_probabilities(np.array([1]), "top_k")


def test_increments_are_bounded_and_unbiased_under_alert_first():
    rng = np.random.default_rng(0)
    y, p = _stream(rng, 200, miss=0.10, fpr=0.02)
    lab, q, q_min = _alert_first(rng, p)
    for name, cls in (("miss", 1), ("fp", 0)):
        v = av.increments(y[lab], p[lab], q[lab], THETA[name], cls, q_min)
        assert v.min() >= -1
        # Mean over all records (unlabelled contribute 0) is ~0 when the rate equals theta.
        assert abs(v.sum() / len(y)) < 0.01
    # The unweighted false-positive rate among labelled normal records is inflated.
    n = lab & (y == 0)
    assert (p[n] == 1).mean() > 3 * THETA["fp"]


def test_no_labels_no_alarm():
    y, p = _stream(np.random.default_rng(1), 10, 0.5, 0.5)
    q, q_min = av.labelling_probabilities(p, "p50")
    assert av.av_alarms(y, p, np.zeros(len(y), bool), q, q_min, W, THETA) == []


def test_false_alarm_rate_is_controlled_under_alert_first():
    rng = np.random.default_rng(2)
    fired = 0
    for _ in range(60):
        y, p = _stream(rng, 20, miss=THETA["miss"], fpr=THETA["fp"])
        lab, q, q_min = _alert_first(rng, p)
        fired += bool(av.av_alarms(y, p, lab, q, q_min, W, THETA))
    assert fired / 60 <= 0.10  # the bound is 5%; small-sample slack


def test_detects_a_recall_drop_under_alert_first():
    rng = np.random.default_rng(3)
    y, p = _stream(rng, 20, miss=0.03, fpr=0.005, change_at=10, miss_after=0.40)
    lab, q, q_min = _alert_first(rng, p)
    alarms = av.av_alarms(y, p, lab, q, q_min, W, THETA)
    assert alarms and 10 <= alarms[0] <= 13


def test_horizon_must_cover_stream_and_stop_when():
    rng = np.random.default_rng(4)
    y, p = _stream(rng, 10, miss=0.6, fpr=0.2)
    q, q_min = av.labelling_probabilities(p, "p100")
    lab = np.ones(len(y), bool)
    with pytest.raises(ValueError):
        av.av_alarms(y, p, lab, q, q_min, W, THETA, horizon=5)
    assert len(av.av_alarms(y, p, lab, q, q_min, W, THETA, stop_when=lambda w: True)) == 1
