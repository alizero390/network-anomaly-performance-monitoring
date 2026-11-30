"""Service storage (build step M2): state survives a restart, failures change nothing."""

import numpy as np
import pytest

from nadmon import labels as lb
from nadmon_service.engine import MonitorError
from nadmon_service.service import MonitorService
from nadmon_service.store import StoreError

W = 500

CONFIG = """
quick_run = false
[reference]
attack_share = 0.2
recall = 0.95
f1_calibrated = 0.95
f1 = 0.95
[strategy_b]
n_min = 20
m_min = 100
max_span = 5
drop = 0.05
consecutive = 2
rearm = 2
[streams]
window_size = 500
[service]
detector_id = "det"
label_delay = 2
labelling = "alert_first"
p_alert = 0.9
p_normal = 0.2
"""


def _stream(n_windows=30, onset=15, seed=0):
    rng = np.random.default_rng(seed)
    y = (rng.random(n_windows * W) < 0.2).astype(int)
    window = np.repeat(np.arange(n_windows), W)
    recall = np.where(window >= onset, 0.70, 0.95)
    p = np.where(y == 1, rng.random(y.size) < recall, rng.random(y.size) < 0.01).astype(int)
    mask = lb.label_mask(
        y.size, 1.0, seed=3, mode="alert_first", y_pred=p, p_alert=0.9, p_normal=0.2
    )
    return y, p, mask


def _feed(svc, y, p, mask, windows):
    for w in windows:
        sl = slice(w * W, (w + 1) * W)
        ids = [f"r{i}" for i in range(sl.start, sl.stop)]
        svc.add_window("det", w, list(zip(ids, p[sl].tolist(), strict=True)))
        cats = ["Fuzzers" if k % 3 else "Generic" for k in range(W)]
        svc.add_labels(
            "det",
            [
                {
                    "id": ids[k],
                    "label": int(y[sl][k]),
                    "source": "alert" if p[sl][k] else "audit",
                    "category": cats[k] if y[sl][k] else None,
                }
                for k in np.flatnonzero(mask[sl])
            ],
        )


def _snapshot(svc):
    m = svc.monitor("det")
    cohorts = m.cohorts()[["first", "last", "value", "outcome", "alarm", "in_alarm"]]
    return cohorts.to_dict("records"), m.alarms(), m.status(), m.released


def test_restart_gives_the_same_state(tmp_path):
    y, p, mask = _stream()
    # one service runs the whole stream without stopping
    whole = MonitorService(tmp_path / "whole.db")
    whole.register(CONFIG)
    _feed(whole, y, p, mask, range(30))
    whole.release("det", 29)

    # another stops twice and is rebuilt from its database file each time
    path = tmp_path / "restarted.db"
    svc = MonitorService(path)
    svc.register(CONFIG)
    _feed(svc, y, p, mask, range(12))
    svc.close()
    svc = MonitorService(path)
    _feed(svc, y, p, mask, range(12, 22))
    svc.close()
    svc = MonitorService(path)
    _feed(svc, y, p, mask, range(22, 30))
    svc.release("det", 29)

    a, b = _snapshot(whole), _snapshot(svc)
    assert a[0] == b[0] and a[1] == b[1] and a[2] == b[2]
    assert a[3] == b[3]  # frozen window counts, categories included
    assert a[1], "the harmful change must raise an alarm"


def test_late_label_flag_survives_restart(tmp_path):
    path = tmp_path / "s.db"
    svc = MonitorService(path)
    svc.register(CONFIG)
    for w in range(4):
        svc.add_window("det", w, [(f"{w}-{i}", 0) for i in range(5)])
    # window 0 was released when window 3 arrived (delay 2): this label is late
    assert svc.add_labels("det", [{"id": "0-0", "label": 0, "source": "audit"}])["late"] == 1
    svc.close()
    svc = MonitorService(path)
    m = svc.monitor("det")
    assert m.labels["0-0"].late is True
    assert m.released[0].tn == 0


def test_rejected_request_saves_nothing(tmp_path):
    path = tmp_path / "s.db"
    svc = MonitorService(path)
    svc.register(CONFIG)
    svc.add_window("det", 0, [("a", 1)])
    with pytest.raises(MonitorError):
        svc.add_window("det", 3, [("b", 0)])  # wrong order
    with pytest.raises(MonitorError):
        svc.add_labels("det", [{"id": "a", "label": 1, "source": "nope"}])
    svc.close()
    svc = MonitorService(path)
    m = svc.monitor("det")
    assert m.last_window == 0 and list(m.records) == ["a"] and m.labels == {}


def test_storage_failure_rolls_back_memory(tmp_path):
    svc = MonitorService(tmp_path / "s.db")
    svc.register(CONFIG)
    svc.add_window("det", 0, [("a", 1)])

    def broken(*args, **kwargs):
        raise OSError("disk full")

    svc.store.save_window = broken
    with pytest.raises(OSError):
        svc.add_window("det", 1, [("b", 0)])
    # memory was rebuilt from the database: window 1 is not there
    assert svc.monitor("det").last_window == 0


def test_detectors_and_errors(tmp_path):
    svc = MonitorService(tmp_path / "s.db")
    svc.register(CONFIG)
    assert svc.detectors() == ["det"]
    with pytest.raises(StoreError, match="already registered"):
        svc.register(CONFIG)
    with pytest.raises(StoreError, match="unknown detector"):
        svc.add_window("other", 0, [("a", 1)])
    assert svc.store.config_text("det") == CONFIG
