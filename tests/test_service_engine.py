"""Service engine (build step M1): same results as the offline thesis functions."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from nadmon import labels as lb
from nadmon import strategies as st
from nadmon_service.config import ServiceConfig, from_toml
from nadmon_service.engine import Monitor, MonitorError

ROOT = Path(__file__).resolve().parents[1]
W = 500  # small windows keep the tests fast

BASE = ServiceConfig(
    detector_id="test",
    attack_share=0.2,
    reference_f1_calibrated=0.95,
    reference_recall=0.95,
    n_min=20,
    m_min=100,
    max_span=5,
    drop=0.05,
    consecutive=2,
    rearm=2,
    window_size=W,
    label_delay=2,
)


def _stream(n_windows=30, onset=15, seed=0):
    """Predictions and truth: recall 0.95 before the onset, 0.70 after (harmful)."""
    rng = np.random.default_rng(seed)
    y = (rng.random(n_windows * W) < 0.2).astype(int)
    window = np.repeat(np.arange(n_windows), W)
    recall = np.where(window >= onset, 0.70, 0.95)
    p = np.where(y == 1, rng.random(y.size) < recall, rng.random(y.size) < 0.01).astype(int)
    return y, p


def _offline(y, p, mask, cfg):
    """The thesis pipeline (as in nadmon.experiment.run_stream)."""
    counts = lb.cohort_counts(y, p, mask, cfg.window_size)
    if cfg.weighted:
        ess = lb.pool_cohorts(
            counts, cfg.pooling_rule, cfg.label_delay, weights=(1 / cfg.p_alert, 1 / cfg.p_normal)
        )
        pooled = lb.ipw_cohorts(ess, cfg.p_alert, cfg.p_normal)
    else:
        pooled = lb.pool_cohorts(counts, cfg.pooling_rule, cfg.label_delay)
    return st.b_monitor(pooled, cfg.b_rule)


def _replay(y, p, mask, cfg):
    """Feed the same stream to the engine window by window, labels right after."""
    mon = Monitor(cfg)
    n = len(y) // cfg.window_size
    for w in range(n):
        sl = slice(w * cfg.window_size, (w + 1) * cfg.window_size)
        ids = [f"r{i}" for i in range(sl.start, sl.stop)]
        mon.add_window(w, list(zip(ids, p[sl].tolist(), strict=True)))
        labels = [
            {"id": ids[k], "label": int(y[sl][k]), "source": "alert" if p[sl][k] else "audit"}
            for k in np.flatnonzero(mask[sl])
        ]
        mon.add_labels(labels)
    mon.release(n - 1)
    return mon


@pytest.mark.parametrize(
    ("cfg", "mode", "availability"),
    [
        (BASE, "random", 1.0),
        (BASE, "random", 0.5),
        (replace(BASE, label_delay=0), "random", 1.0),
        (replace(BASE, labelling="alert_first", p_alert=0.9, p_normal=0.2), "alert_first", None),
    ],
)
def test_engine_matches_offline_thesis_pipeline(cfg, mode, availability):
    y, p = _stream()
    mask = lb.label_mask(
        len(y), availability or 1.0, seed=3, mode=mode, y_pred=p, p_alert=0.9, p_normal=0.2
    )
    offline = _offline(y, p, mask, cfg)
    mon = _replay(y, p, mask, cfg)
    live = mon.cohorts()

    # every cohort the engine judged is identical to the offline cohort
    key = ["first", "last", "available_at"]
    merged = live[key + ["value", "eligible_eval", "flagged", "alarm"]].merge(
        offline[key + ["value", "eligible_eval", "flagged", "alarm"]], on=key, suffixes=("", "_o")
    )
    assert len(merged) == len(live) > 0
    assert np.allclose(merged["value"], merged["value_o"], equal_nan=True)
    for c in ("eligible_eval", "flagged", "alarm"):
        assert (merged[c] == merged[c + "_o"]).all()
    # and the alarms are the same
    assert [a["raised_at"] for a in mon.alarms()] == st.b_alarm_times(offline)
    assert mon.alarms(), "the harmful change must raise an alarm"
    assert mon.alarms()[0]["raised_at"] >= 15


def test_labels_are_released_after_the_delay():
    mon = Monitor(BASE)  # label_delay 2
    released = []
    for w in range(6):
        released.append(mon.add_window(w, [(f"{w}-{i}", 0) for i in range(10)]))
    # window w + delay + 1 releases window w
    assert released == [[], [], [], [0], [1], [2]]
    assert mon.release(4) == [3, 4]


def test_late_labels_are_stored_but_not_used():
    mon = Monitor(replace(BASE, label_delay=0))
    mon.add_window(0, [("a", 1), ("b", 0)])
    mon.add_labels([{"id": "a", "label": 1, "source": "alert"}])
    mon.add_window(1, [("c", 0)])  # releases window 0
    result = mon.add_labels([{"id": "b", "label": 0, "source": "audit"}])
    assert result == {"accepted": 1, "unknown_ids": 0, "late": 1}
    frozen = mon.released[0]
    assert (frozen.tp, frozen.tn) == (1, 0)  # the late label did not change window 0


def test_pending_tail_and_insufficient_evidence():
    mon = Monitor(BASE)
    mon.add_window(0, [(f"x{i}", 0) for i in range(10)])
    mon.release(0)
    # one short window: the cohort could still grow, so it is pending, not judged
    assert mon.cohorts().empty
    for w in range(1, 5):
        mon.add_window(w, [(f"x{w}-{i}", 0) for i in range(10)])
    mon.release(4)
    out = mon.cohorts()  # five windows, still no labels: judged, but insufficient
    assert out["outcome"].tolist() == ["insufficient_evidence"]
    assert out["reason"].iloc[0].startswith("too few labelled attacks")


def test_status_reports_alarm():
    y, p = _stream()
    mask = np.ones(len(y), dtype=bool)
    mon = _replay(y, p, mask, BASE)
    status = mon.status()
    assert status["in_alarm"] is True
    assert status["alarm_since_window"] == mon.alarms()[-1]["raised_at"]
    assert status["last_judged_cohort"]["outcome"] == "degraded"
    assert status["threshold"] == pytest.approx(0.90)


def test_input_errors():
    mon = Monitor(BASE)
    mon.add_window(0, [("a", 1)])
    with pytest.raises(MonitorError, match="expected window 1"):
        mon.add_window(5, [("b", 0)])
    with pytest.raises(MonitorError, match="already used"):
        mon.add_window(1, [("a", 0)])
    with pytest.raises(MonitorError, match="unique"):
        mon.add_window(1, [("c", 0), ("c", 1)])
    with pytest.raises(MonitorError, match="prediction"):
        mon.add_window(1, [("d", 2)])
    with pytest.raises(MonitorError, match="source"):
        mon.add_labels([{"id": "a", "label": 1, "source": "guess"}])
    assert mon.add_labels([{"id": "zzz", "label": 1, "source": "alert"}])["unknown_ids"] == 1


def test_config_from_frozen_strategies_file():
    text = (ROOT / "configs" / "strategies.toml").read_text(encoding="utf-8")
    service = (
        '\n[service]\ndetector_id = "feb_rf"\nlabel_delay = 5\n'
        'labelling = "alert_first"\np_alert = 0.9\np_normal = 0.1\n'
    )
    cfg = from_toml(text + service)
    assert cfg.n_min == 68 and cfg.m_min == 500 and cfg.window_size == 5000
    assert cfg.reference_f1_calibrated == pytest.approx(0.972821)
    assert cfg.threshold == pytest.approx(0.922821)
    assert cfg.weighted
    with pytest.raises(ValueError, match="quick run"):
        from_toml("quick_run = true\n" + text.replace("quick_run = false", "") + service)
    with pytest.raises(ValueError, match="missing"):
        from_toml(text)  # no [service] section


def test_rejected_requests_change_nothing():
    mon = Monitor(BASE)
    with pytest.raises(MonitorError):
        mon.add_window(0, [("a", 1), ("b", 7)])
    assert mon.records == {} and mon.last_window is None
    mon.add_window(0, [("a", 1), ("b", 0)])
    with pytest.raises(MonitorError):
        mon.add_labels(
            [{"id": "a", "label": 1, "source": "alert"}, {"id": "b", "label": 5, "source": "audit"}]
        )
    assert mon.labels == {}


def test_status_reports_silence_instead_of_an_old_verdict():
    """A run of insufficient-evidence cohorts must not look healthy (thesis Table 9.1)."""
    y, p = _stream(n_windows=30, onset=100)  # no harm at all
    mask = np.ones(len(y), dtype=bool)
    mask[12 * W :] = False  # labels stop after window 11
    mon = _replay(y, p, mask, BASE)
    status = mon.status()
    assert status["last_judged_cohort"]["outcome"] == "healthy"  # the old verdict
    assert status["insufficient_evidence_since_window"] == 12  # ...is not current
    full = _replay(y, p, np.ones(len(y), dtype=bool), BASE).status()
    assert full["insufficient_evidence_since_window"] is None
