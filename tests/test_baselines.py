"""Tests for the published baselines (D24)."""

from __future__ import annotations

import numpy as np
import pytest

from nadmon import baselines as bl


class FireOnSecondError:
    """Tiny stand-in detector: signals drift when it has seen two errors in a row."""

    def __init__(self):
        self.last = 0
        self.drift_detected = False

    def update(self, x):
        self.drift_detected = bool(x and self.last)
        self.last = x


def test_error_stream_uses_only_labelled_records_and_shifts_by_delay():
    W = 4
    y = np.array([1, 1, 1, 1, 0, 0, 0, 0, 1, 1, 1, 1])
    p = np.array([1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 1, 1])  # window 1: two errors; window 2: two
    labelled = np.array([1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 1, 1], dtype=bool)
    data, times = bl.error_stream_alarms(y, p, labelled, 3, W, FireOnSecondError())
    # Window 1 has errors at its first two records -> alarm; in window 2 the second
    # error is unlabelled, so the two labelled errors are not consecutive.
    assert data == [1]
    assert times == [4]


def test_error_stream_one_alarm_per_window_at_most():
    W = 6
    y = np.ones(W, dtype=int)
    p = np.zeros(W, dtype=int)
    data, times = bl.error_stream_alarms(y, p, np.ones(W, bool), 0, W, FireOnSecondError())
    assert data == [0] and times == [0]


def test_stopping_rule_keeps_false_alarms_and_first_detection():
    W = 2
    y = np.ones(10, dtype=int)
    p = np.zeros(10, dtype=int)  # every record wrong: an alarm in every window
    lab = np.ones(10, bool)
    data, _ = bl.error_stream_alarms(y, p, lab, 0, W, FireOnSecondError(), bl.decided(3, True))
    assert data == [0, 1, 2, 3]
    data, _ = bl.error_stream_alarms(y, p, lab, 0, W, FireOnSecondError(), bl.decided(3, False))
    assert data == [0]


def test_every_detector_builds_and_runs_with_every_grid_value():
    errors = (np.random.default_rng(0).random(2000) < 0.02).astype(int)
    for spec in bl.DETECTORS.values():
        assert spec.default in spec.grid
        for v in spec.grid:
            det = spec.make(v)
            for e in errors:
                det.update(int(e))


def test_pick_sensitivity():
    grid = (1, 2, 3)
    assert bl.pick_sensitivity([0.3, 0.05, 0.0], grid) == (2.0, True)
    assert bl.pick_sensitivity([0.3, 0.2, 0.1], grid) == (3.0, False)


def test_rule_alarms_needs_two_degraded_and_two_healthy_to_rearm():
    flags = [1, 1, 1, 0, 1, 1, 0, 0, 1, 1]
    assert bl.rule_alarms(np.array(flags)) == [1, 9]


def test_calibrated_f1_matches_the_thesis_example():
    assert bl.calibrated_f1(0.968, 0.0054, 0.198) == pytest.approx(0.9729, abs=1e-3)


def test_cbpe_with_perfect_probabilities_gives_the_true_calibrated_f1():
    rng = np.random.default_rng(1)
    W = 1000
    y = (rng.random(W) < 0.2).astype(int)
    p = np.where(rng.random(W) < 0.95, y, 1 - y)
    est = bl.cbpe_windows(y.astype(float), p, W, 0.198)[0]
    tp, fn = ((y == 1) & (p == 1)).sum(), ((y == 1) & (p == 0)).sum()
    fp, tn = ((y == 0) & (p == 1)).sum(), ((y == 0) & (p == 0)).sum()
    assert est == pytest.approx(bl.calibrated_f1(tp / (tp + fn), fp / (fp + tn), 0.198))


def test_calibrator_is_monotone_and_bounded():
    rng = np.random.default_rng(2)
    s = rng.random(5000)
    y = (rng.random(5000) < s).astype(int)
    iso = bl.fit_calibrator(s, y)
    out = iso.predict(np.linspace(-1, 2, 50))
    assert np.all(np.diff(out) >= 0) and out.min() >= 0 and out.max() <= 1


def test_atc_reproduces_reference_accuracy():
    rng = np.random.default_rng(3)
    conf = rng.random(10_000) * 0.5 + 0.5
    correct = rng.random(10_000) < conf
    t = bl.atc_threshold(conf, correct)
    assert np.mean(conf > t) == pytest.approx(np.mean(correct), abs=1e-3)
    assert bl.atc_windows(conf, t, 5000).shape == (2,)


def test_confidence_is_probability_of_predicted_class():
    assert bl.confidence(np.array([0.1, 0.5, 0.8])).tolist() == pytest.approx([0.9, 0.5, 0.8])


def test_ks_windows_small_for_same_distribution_large_for_shift():
    rng = np.random.default_rng(4)
    ref = rng.random(20_000)
    same = bl.ks_windows(rng.random(5000), ref, 5000)
    shifted = bl.ks_windows(rng.random(5000) ** 3, ref, 5000)
    assert same[0] < 0.05 < shifted[0]


def test_threshold_rule_and_calibration_follow_strategy_a():
    stable = [np.array([0.1, 0.2, 0.1]), np.array([0.3, 0.3, 0.1])]
    q = bl.calibrate_threshold(stable, target=0.0)
    assert q > 0.3
    assert bl.threshold_alarms(np.array([0.4, 0.4, 0.0]), 0.35) == [1]


def test_per_class_streams_separate_misses_from_false_positives():
    W = 4
    # Window 0: misses on two attacks that sit between normal records, so in one mixed
    # error stream the two errors are not consecutive; on the miss stream they are.
    y = np.array([1, 0, 1, 0, 0, 0, 0, 0])
    p = np.array([0, 0, 0, 0, 0, 0, 0, 0])
    labelled = np.ones(8, dtype=bool)
    mixed, _ = bl.error_stream_alarms(y, p, labelled, 0, W, FireOnSecondError())
    data, times = bl.per_class_alarms(y, p, labelled, 2, W, FireOnSecondError)
    assert mixed == []
    assert data == [0] and times == [2]


def test_per_class_merges_both_streams_once_per_window():
    W = 4
    # Window 0: two misses (miss stream); window 1: two false positives (FP stream)
    # and two misses as well, which is still one alarm on window 1.
    y = np.array([1, 1, 0, 0, 1, 1, 0, 0])
    p = np.array([0, 0, 0, 0, 0, 0, 1, 1])
    data, times = bl.per_class_alarms(y, p, np.ones(8, bool), 0, W, FireOnSecondError)
    assert data == [0, 1] and times == [0, 1]


def test_per_class_ignores_unlabelled_records_and_respects_stopping_rule():
    W = 4
    y = np.array([1, 1, 0, 0, 1, 1, 0, 0, 1, 1, 0, 0])
    p = np.zeros(12, dtype=int)
    labelled = np.ones(12, dtype=bool)
    labelled[1] = False  # window 0 keeps only one labelled miss: no alarm
    data, _ = bl.per_class_alarms(y, p, labelled, 0, W, FireOnSecondError)
    assert data == [1, 2]
    # Harmless stream: the first alarm decides it, later ones are not counted.
    data, _ = bl.per_class_alarms(y, p, labelled, 0, W, FireOnSecondError, bl.decided(0, False))
    assert data == [1]


def _run_baselines_script():
    import importlib.util

    from nadmon.config import PROJECT_DIR

    path = PROJECT_DIR / "scripts" / "run_baselines.py"
    spec = importlib.util.spec_from_file_location("run_baselines", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_script_switches_between_one_stream_and_per_class_streams():
    from types import SimpleNamespace

    rb = _run_baselines_script()
    spec = bl.DetectorSpec("fake", lambda v: FireOnSecondError(), "none", 0, (0,))
    y = np.array([1, 0, 1, 0, 0, 0, 0, 0])
    p = np.zeros(8, dtype=int)
    mask = np.ones(8, dtype=bool)
    rb.G.clear()
    rb.G["settings"] = SimpleNamespace(window_size=4)
    assert rb.detector_alarms(y, p, mask, spec, 0, None) == []  # D24: one mixed stream
    rb.G["per_class"] = True
    assert rb.detector_alarms(y, p, mask, spec, 0, None) == [0]  # D25: miss stream
    rb.G.clear()


def test_same_label_free_detects_any_difference():
    rb = _run_baselines_script()
    keys = ("cbpe_reference", "atc_threshold", "atc_reference", "atc_margin", "ks_threshold")
    a = {"label_free": dict.fromkeys(keys, 0.5)}
    b = {"label_free": {**a["label_free"], "ks_threshold": 0.51}}
    assert rb.same_label_free(a, a) and not rb.same_label_free(a, b)
