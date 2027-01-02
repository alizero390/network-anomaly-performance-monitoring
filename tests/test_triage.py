"""Tests for capacity-limited triage labelling (D30)."""

import numpy as np
import pytest

from nadmon import labels as lb
from nadmon import triage as tr


def test_triage_mask_labels_top_k_and_audits_the_rest():
    rng = np.random.default_rng(0)
    score = rng.random(4000)
    lab, q = tr.triage_mask(score, 1000, 100, 0.0, seed=1)
    assert lab.reshape(4, 1000).sum(axis=1).tolist() == [100] * 4
    for w in range(4):
        s = score[w * 1000:(w + 1) * 1000]
        assert s[lab[w * 1000:(w + 1) * 1000]].min() >= np.sort(s)[-100]
    lab, q = tr.triage_mask(score, 1000, 100, 0.1, seed=1)
    rest = q < 1
    assert set(np.unique(q)) == {0.1, 1.0}
    assert abs(lab[rest].mean() - 0.1) < 0.02
    with pytest.raises(ValueError):
        tr.triage_mask(score, 1000, 2000, 0.1, seed=1)


def test_weighted_counts_are_unbiased_and_ess_pools():
    rng = np.random.default_rng(2)
    n, W = 200_000, 5000
    y = (rng.random(n) < 0.2).astype(int)
    score = np.where(y == 1, rng.beta(5, 2, n), rng.beta(2, 5, n))
    p = (score > 0.6).astype(int)
    lab, q = tr.triage_mask(score, W, 1000, 0.05, seed=3)
    c = tr.weighted_window_counts(y, p, lab, q, W)
    true_fn = ((y == 1) & (p == 0)).sum()
    assert abs(c["fn"].sum() / true_fn - 1) < 0.15  # about 470 audited misses
    unweighted_miss = ((y == 1) & (p == 0) & lab).sum() / ((y == 1) & lab).sum()
    assert unweighted_miss < 0.5 * true_fn / (y == 1).sum()
    pooled = lb.pool_cohorts(c, lb.PoolingRule(n_min=50, m_min=500, max_span=5), delay=5)
    ess = c["sw_attack"] ** 2 / c["sw2_attack"]
    assert (ess <= ((y == 1) & lab).reshape(-1, W).sum(axis=1)[: len(c)] + 1e-9).all()
    assert pooled["available_at"].iloc[0] == pooled["last"].iloc[0] + 5


def test_unlabelled_zero_probability_is_allowed_but_labelled_is_not():
    y, p = np.array([1, 0] * 5), np.array([0, 1] * 5)
    with pytest.raises(ValueError):
        tr.weighted_window_counts(y, p, np.ones(10, bool), np.zeros(10), 5)
    c = tr.weighted_window_counts(y, p, np.zeros(10, bool), np.zeros(10), 5)
    assert c["tp"].sum() == 0
