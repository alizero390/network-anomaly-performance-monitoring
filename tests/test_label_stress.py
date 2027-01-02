"""Tests for the imperfect-labelling stress of D26 (nadmon.label_stress)."""

from __future__ import annotations

import numpy as np
import pytest

from nadmon import label_stress as ls

N = 200_000


def test_flip_labels_flips_only_labelled_records_at_the_rate_both_ways():
    rng = np.random.default_rng(0)
    y = (rng.random(N) < 0.2).astype(int)
    labelled = rng.random(N) < 0.5
    original = y.copy()
    out = ls.flip_labels(y, labelled, 0.05, seed=1)
    np.testing.assert_array_equal(y, original)  # the input is not changed in place
    flipped = out != y
    assert not flipped[~labelled].any()
    assert flipped[labelled].mean() == pytest.approx(0.05, abs=0.003)
    assert flipped[labelled & (y == 1)].mean() == pytest.approx(0.05, abs=0.006)  # 1 -> 0
    assert flipped[labelled & (y == 0)].mean() == pytest.approx(0.05, abs=0.003)  # 0 -> 1
    np.testing.assert_array_equal(ls.flip_labels(y, labelled, 0.0, seed=1), y)


def test_flip_labels_is_reproducible_and_rejects_bad_rates():
    y = np.zeros(100, dtype=int)
    lab = np.ones(100, dtype=bool)
    np.testing.assert_array_equal(ls.flip_labels(y, lab, 0.1, 3), ls.flip_labels(y, lab, 0.1, 3))
    with pytest.raises(ValueError):
        ls.flip_labels(y, lab, 1.5, 3)


def test_thin_labels_random_halves_labels_from_the_start_window_only():
    W, n_windows = 1000, 40
    lab = np.ones(W * n_windows, dtype=bool)
    p = np.zeros(W * n_windows, dtype=int)
    out = ls.thin_labels(lab, p, W, seed=2, mode="random")
    before, after = out[: ls.AUDIT_DRIFT_START * W], out[ls.AUDIT_DRIFT_START * W :]
    assert before.all()
    assert after.mean() == pytest.approx(0.5, abs=0.01)


def test_thin_labels_alert_first_keeps_every_alert():
    W = 1000
    rng = np.random.default_rng(4)
    p = (rng.random(40 * W) < 0.2).astype(int)
    lab = rng.random(40 * W) < np.where(p == 1, 0.9, 0.1)
    out = ls.thin_labels(lab, p, W, seed=5, mode="alert_first")
    start = ls.AUDIT_DRIFT_START * W
    np.testing.assert_array_equal(out[p == 1], lab[p == 1])  # alerts untouched
    np.testing.assert_array_equal(out[:start], lab[:start])  # nothing before window 11
    assert not (out & ~lab).any()  # never adds a label
    kept = out[start:][(p[start:] == 0) & lab[start:]].mean()
    assert kept == pytest.approx(0.5, abs=0.03)
    with pytest.raises(ValueError):
        ls.thin_labels(lab, p, W, seed=5, mode="other")


def test_stress_script_applies_each_stress_to_the_right_thing():
    import importlib.util
    from types import SimpleNamespace

    from nadmon import experiment as ex
    from nadmon.config import PROJECT_DIR

    path = PROJECT_DIR / "scripts" / "run_label_stress.py"
    spec = importlib.util.spec_from_file_location("run_label_stress", path)
    rls = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rls)
    assert rls.STRESSES == ["noise01", "noise05", "noise10", "audit_half"]

    W = 1000
    rng = np.random.default_rng(6)
    y = (rng.random(40 * W) < 0.2).astype(int)
    p = y.copy()
    mask = rng.random(40 * W) < 0.5
    rls.G["settings"] = SimpleNamespace(window_size=W)
    cond = ex.Condition("d0_p50", 0, 0.5)
    y_obs, m = rls.stressed(2, y, p, mask, cond, seed=1)  # noise10
    assert (m == mask).all() and (y_obs != y)[mask].mean() == pytest.approx(0.10, abs=0.01)
    y_obs, m = rls.stressed(3, y, p, mask, cond, seed=1)  # audit_half
    assert (y_obs == y).all() and m.sum() < mask.sum() and not (m & ~mask).any()
    rls.G.clear()
