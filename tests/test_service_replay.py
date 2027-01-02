"""Replay through the HTTP API (build step M5) on a synthetic stream."""

import numpy as np
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from nadmon import labels as lb  # noqa: E402
from nadmon_service import replay as rp  # noqa: E402
from nadmon_service.app import create_app  # noqa: E402
from nadmon_service.config import from_toml  # noqa: E402

W = 500
BASE = """
quick_run = false
[reference]
attack_share = 0.2
recall = 0.95
f1_calibrated = 0.957
f1 = 0.957
[strategy_b]
n_min = 20
m_min = 100
max_span = 5
drop = 0.05
consecutive = 2
rearm = 2
[streams]
window_size = 500
"""


def _stream(n=24, onset=12, seed=1):
    rng = np.random.default_rng(seed)
    y = (rng.random(n * W) < 0.2).astype(int)
    after = np.repeat(np.arange(n), W) >= onset
    cat = np.where(rng.random(y.size) < np.where(after, 0.6, 0.1), "Fuzzers", "Generic")
    recall = np.where(cat == "Fuzzers", 0.6, 1.0)
    p = np.where(y == 1, rng.random(y.size) < recall, rng.random(y.size) < 0.005).astype(int)
    return y, p, cat.astype(object)


@pytest.mark.parametrize(
    ("delay", "mode", "availability", "labelling"),
    [
        (0, "random", 1.0, "random"),
        (3, "random", 0.5, "random"),
        (2, "alert_first", 1.0, "random"),
        (2, "alert_first", 1.0, "alert_first"),
    ],
)
def test_replay_equals_offline_pipeline(tmp_path, delay, mode, availability, labelling):
    y, p, cat = _stream()
    mask = lb.label_mask(
        y.size, availability, seed=5, mode=mode, y_pred=p, p_alert=0.9, p_normal=0.2
    )
    toml = rp.service_toml(BASE, "det", delay, labelling, 0.9, 0.2)
    with TestClient(create_app(tmp_path / "r.db", rp.KEY)) as client:
        result = rp.replay(client, toml, y, p, cat, mask, W)
    offline = rp.offline_alarm_windows(y, p, mask, from_toml(toml), W)
    assert result["alarm_windows"] == offline
    if labelling == "alert_first" or mode == "random":
        assert offline, "the harmful change should raise an alarm"
    if mode == "alert_first" and labelling == "random":
        codes = [w["code"] for w in result["status"]["labelling"]["warnings"]]
        assert "labels_look_alert_first" in codes
