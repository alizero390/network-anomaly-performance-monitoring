"""Tests for the self-updating-detector helpers (D34)."""

import numpy as np
import pytest

from nadmon import retraining as rt


def test_released_windows_and_holdout():
    assert rt.released_windows(6, 0) == [0, 1, 2, 3, 4, 5]
    assert rt.released_windows(6, 5) == [0]
    assert rt.released_windows(3, 5) == []
    train, hold = rt.split_released(list(range(10)), 3)
    assert train == list(range(7)) and hold == [7, 8, 9]
    assert rt.split_released([0, 1], 3) == ([], [0, 1])
    with pytest.raises(ValueError):
        rt.split_released([0], 0)


def test_weighted_rates_recover_true_rates_under_alert_first():
    rng = np.random.default_rng(0)
    n = 200_000
    y = (rng.random(n) < 0.3).astype(int)
    p = np.where(y == 1, rng.random(n) < 0.8, rng.random(n) < 0.05).astype(int)
    q = np.where(p == 1, 0.9, 0.1)
    lab = rng.random(n) < q
    w = np.where(lab, 1 / q, 0.0)
    r = rt.weighted_rates(y, p, w)
    assert abs(r["recall"] - 0.8) < 0.01 and abs(r["fpr"] - 0.05) < 0.005
    raw = rt.weighted_rates(y, p, lab.astype(float))
    assert raw["fpr"] > 0.2  # unweighted alert-first labels inflate the false-positive rate
    with pytest.raises(ValueError):
        rt.weighted_rates(y, p, np.zeros(n))


def test_thresholds_are_above_reference_and_valid():
    t = rt.thresholds(0.95, 0.01, 0.2)
    assert 0.05 < t["miss"] < 1 and 0.01 < t["fp"] < 1
    t0 = rt.thresholds(1.0, 0.0, 0.48)
    assert 0 < t0["miss"] < 1 and 0 < t0["fp"] < 1
