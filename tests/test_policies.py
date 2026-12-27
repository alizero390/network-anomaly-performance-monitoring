"""Labelling policies, probability sources and streams (Stage 0 refactor).

The refactor must not change any result. The ``_old_*`` functions below are verbatim
copies of label_mask, labelling_probabilities and triage_mask as they were at tag
v1.0-jnsm; the tests check that the new code gives exactly the same masks and
probabilities for many seeds, sizes and settings.
"""

import numpy as np
import pandas as pd
import pytest

from nadmon import anytime_valid as av
from nadmon import labels as lb
from nadmon import triage as tr
from nadmon.policies import (AlertFirstPolicy, RandomPolicy, TopKAuditPolicy,
                             from_condition, from_name)
from nadmon.propensity import AssumedRate, KnownProbabilities
from nadmon.streams import Stream


# ---- verbatim copies of the code at v1.0-jnsm --------------------------------------

def _old_label_mask(n_records, availability, seed, mode="random", y_pred=None,
                    p_alert=0.9, p_normal=0.1):
    rng = np.random.default_rng(seed)
    u = rng.random(n_records)
    if mode == "random":
        return u < availability
    p = np.where(np.asarray(y_pred) == 1, p_alert, p_normal)
    return u < p


def _old_labelling_probabilities(y_pred, policy, p_alert=0.9, p_normal=0.1):
    y_pred = np.asarray(y_pred)
    if policy == "alert_first":
        q = np.where(y_pred == 1, p_alert, p_normal).astype(float)
        return q, float(min(p_alert, p_normal))
    a = int(policy[1:]) / 100
    return np.full(len(y_pred), a), a


def _old_triage_mask(score, window_size, capacity, epsilon, seed):
    score = np.asarray(score, dtype=float)
    n = len(score) // window_size
    top = np.zeros(len(score), dtype=bool)
    for w in range(n):
        s = score[w * window_size:(w + 1) * window_size]
        order = np.argsort(-s, kind="stable")[:capacity]
        top[w * window_size + order] = True
    q = np.where(top, 1.0, epsilon)
    u = np.random.default_rng(seed).random(len(score))
    labelled = top | (u < epsilon)
    labelled[n * window_size:] = False
    return labelled, q


def _data(n, seed):
    rng = np.random.default_rng(seed)
    return rng.integers(0, 2, n), rng.random(n)


# ---- the refactor changes nothing ------------------------------------------------

@pytest.mark.parametrize("seed", [0, 1, 7, 12345, 2**31 - 2])
@pytest.mark.parametrize("availability", [0.0, 0.05, 0.2, 0.5, 1.0])
def test_random_mask_unchanged(seed, availability):
    n = 1003
    assert np.array_equal(lb.label_mask(n, availability, seed),
                          _old_label_mask(n, availability, seed))


@pytest.mark.parametrize("seed", [0, 3, 99, 2**31 - 2])
@pytest.mark.parametrize("pa,pn", [(0.9, 0.1), (1.0, 0.01), (0.5, 0.5), (0.7, 0.02)])
def test_alert_first_mask_unchanged(seed, pa, pn):
    y_pred, _ = _data(2500, seed + 1)
    new = lb.label_mask(len(y_pred), 0.3, seed, "alert_first", y_pred, pa, pn)
    assert np.array_equal(new, _old_label_mask(len(y_pred), 0.3, seed, "alert_first",
                                               y_pred, pa, pn))


@pytest.mark.parametrize("policy", ["alert_first", "p5", "p20", "p100"])
def test_labelling_probabilities_unchanged(policy):
    y_pred, _ = _data(777, 4)
    q, qmin = av.labelling_probabilities(y_pred, policy, 0.9, 0.1)
    q0, qmin0 = _old_labelling_probabilities(y_pred, policy, 0.9, 0.1)
    assert np.array_equal(q, q0) and qmin == qmin0


@pytest.mark.parametrize("seed", [0, 5, 2026])
@pytest.mark.parametrize("capacity,epsilon", [(0, 0.0), (40, 0.01), (100, 0.025), (100, 0.0)])
def test_triage_mask_unchanged(seed, capacity, epsilon):
    _, score = _data(5 * 200 + 37, seed)  # an incomplete last window too
    lab, q = tr.triage_mask(score, 200, capacity, epsilon, seed)
    lab0, q0 = _old_triage_mask(score, 200, capacity, epsilon, seed)
    assert np.array_equal(lab, lab0) and np.array_equal(q, q0)


# ---- policies ---------------------------------------------------------------------

def test_policy_names_and_factories():
    assert from_name("p20") == RandomPolicy(0.2) and from_name("p20").name == "p20"
    assert from_name("alert_first", 0.7, 0.05) == AlertFirstPolicy(0.7, 0.05)
    assert from_condition("random", 0.5) == RandomPolicy(0.5)
    assert from_condition("alert_first", 1.0, 0.9, 0.1).name == "alert_first"
    for bad in ("p0", "p101", "x20", "pp"):
        with pytest.raises(ValueError):
            from_name(bad)
    with pytest.raises(ValueError):
        from_condition("top", 0.5)


def test_policies_never_read_true_labels_and_frequencies_match():
    y_pred, score = _data(200_000, 11)
    pol = AlertFirstPolicy(0.9, 0.1)
    mask = pol.draw(y_pred, seed=3)
    assert abs(mask[y_pred == 1].mean() - 0.9) < 0.005
    assert abs(mask[y_pred == 0].mean() - 0.1) < 0.005
    assert pol.q_min == 0.1 and RandomPolicy(0.2).q_min == 0.2


def test_topk_policy_needs_score_and_counts_top_records():
    pol = TopKAuditPolicy(capacity=3, epsilon=0.0)
    score = np.array([0.1, 0.9, 0.5, 0.8, 0.2, 0.3, 0.7, 0.4, 0.95, 0.6])
    q = pol.probabilities(None, score, window_size=5)
    assert q.tolist() == [0, 1, 1, 1, 0, 0, 1, 0, 1, 1]
    assert pol.q_min == 0.0
    with pytest.raises(ValueError):
        pol.probabilities(None)
    with pytest.raises(ValueError):
        TopKAuditPolicy(capacity=6, epsilon=0.0).probabilities(None, score, 5)


@pytest.mark.parametrize("bad", [-0.1, 1.1])
def test_invalid_probabilities_rejected(bad):
    with pytest.raises(ValueError):
        RandomPolicy(bad)
    with pytest.raises(ValueError):
        AlertFirstPolicy(bad, 0.1)
    with pytest.raises(ValueError):
        TopKAuditPolicy(10, bad)


# ---- probability sources ----------------------------------------------------------

def test_known_probabilities_equal_the_policy():
    y_pred, _ = _data(1000, 2)
    pol = AlertFirstPolicy(0.9, 0.1)
    q, qmin = KnownProbabilities(pol).for_monitor(y_pred)
    q0, qmin0 = av.labelling_probabilities(y_pred, "alert_first")
    assert np.array_equal(q, q0) and qmin == qmin0
    assert KnownProbabilities(pol).name == "known:alert_first"


def test_assumed_rate_can_differ_from_the_truth():
    y_pred = np.array([1, 0, 0, 1])
    q, qmin = AssumedRate(0.8, 0.2).for_monitor(y_pred)
    assert q.tolist() == [0.8, 0.2, 0.2, 0.8] and qmin == 0.2
    q, _ = AssumedRate(0.2, 0.2).for_monitor(y_pred)
    assert q.tolist() == [0.2] * 4


def test_av_alarms_identical_with_known_source():
    """AV_ipw gives the same alarms whether q comes from the old function or the source."""
    rng = np.random.default_rng(8)
    W, n = 500, 12
    y = rng.integers(0, 2, W * n)
    p = np.where(rng.random(W * n) < 0.9, y, 1 - y)
    p[W * 6:][(y[W * 6:] == 1) & (rng.random(W * 6) < 0.4)] = 0  # a harmful change
    pol = AlertFirstPolicy(0.9, 0.1)
    mask = pol.draw(p, seed=1)
    thr = {"miss": 0.15, "fp": 0.15}
    q_old, qmin_old = av.labelling_probabilities(p, "alert_first")
    q_new, qmin_new = KnownProbabilities(pol).for_monitor(p)
    assert av.av_alarms(y, p, mask, q_old, qmin_old, W, thr) == \
        av.av_alarms(y, p, mask, q_new, qmin_new, W, thr)


# ---- streams ----------------------------------------------------------------------

def test_stream_from_predictions_cuts_to_whole_windows():
    table = pd.DataFrame({"TrueLabel": [0, 1] * 13, "Prediction": [0, 1] * 13,
                          "AttackProbability": np.linspace(0, 1, 26)})
    s = Stream.from_predictions(table, window_size=5, name="demo")
    assert len(s.y) == 25 and s.n_windows == 5 and s.window_of[-1] == 4
    assert s.score is not None and s.name == "demo"
    s2 = Stream.from_predictions(table.drop(columns="AttackProbability"), window_size=5)
    assert s2.score is None
    with pytest.raises(ValueError):
        Stream.from_predictions(table.drop(columns="Prediction"), window_size=5)
    with pytest.raises(ValueError):
        Stream(np.zeros(7, int), np.zeros(7, int), None, window_size=5)
