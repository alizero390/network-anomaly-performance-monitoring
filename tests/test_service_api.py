"""HTTP API of the service (build step M3): every endpoint and its error cases."""

import numpy as np
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from nadmon import labels as lb  # noqa: E402
from nadmon import strategies as st  # noqa: E402
from nadmon_service.app import create_app  # noqa: E402
from nadmon_service.config import from_toml  # noqa: E402

KEY = {"X-API-Key": "test-key"}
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
labelling = "random"
"""


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "api.db", "test-key")) as c:
        yield c


def _register(client):
    r = client.post("/detectors", json={"config_toml": CONFIG}, headers=KEY)
    assert r.status_code == 201, r.text
    return r.json()


def _stream(n_windows=30, onset=15, seed=0):
    rng = np.random.default_rng(seed)
    y = (rng.random(n_windows * W) < 0.2).astype(int)
    window = np.repeat(np.arange(n_windows), W)
    recall = np.where(window >= onset, 0.70, 0.95)
    p = np.where(y == 1, rng.random(y.size) < recall, rng.random(y.size) < 0.01).astype(int)
    return y, p


def test_health_register_and_config(client):
    assert client.get("/health").json() == {"status": "ok", "detectors": 0}
    cfg = _register(client)
    assert cfg["detector_id"] == "det" and cfg["threshold"] == pytest.approx(0.90)
    assert client.get("/detectors").json() == ["det"]
    assert client.get("/detectors/det/config").json() == cfg
    # the same detector twice: conflict; a bad config: 422
    assert client.post("/detectors", json={"config_toml": CONFIG}, headers=KEY).status_code == 409
    bad = client.post("/detectors", json={"config_toml": "x = ["}, headers=KEY)
    assert bad.status_code == 422 and "invalid config" in bad.json()["detail"]


def test_writes_need_the_api_key(client):
    assert client.post("/detectors", json={"config_toml": CONFIG}).status_code == 401
    wrong = {"X-API-Key": "nope"}
    assert client.post("/detectors", json={"config_toml": CONFIG}, headers=wrong).status_code == 401
    _register(client)
    body = {"window": 0, "records": [{"id": "a", "prediction": 1}]}
    assert client.post("/detectors/det/windows", json=body).status_code == 401
    # reading needs no key
    assert client.get("/detectors/det/status").status_code == 200


def test_full_stream_matches_offline_pipeline(client):
    """Through HTTP the service still gives exactly the thesis result."""
    _register(client)
    y, p = _stream()
    mask = lb.label_mask(y.size, 0.5, seed=3)
    for w in range(30):
        sl = slice(w * W, (w + 1) * W)
        ids = [f"r{i}" for i in range(sl.start, sl.stop)]
        records = [{"id": i, "prediction": int(v)} for i, v in zip(ids, p[sl], strict=True)]
        r = client.post(
            "/detectors/det/windows", json={"window": w, "records": records}, headers=KEY
        )
        assert r.status_code == 200, r.text
        assert r.json()["released"] == ([w - 3] if w >= 3 else [])
        labels = [
            {"id": ids[k], "label": int(y[sl][k]), "source": "alert" if p[sl][k] else "audit"}
            for k in np.flatnonzero(mask[sl])
        ]
        r = client.post("/detectors/det/labels", json={"labels": labels}, headers=KEY)
        assert r.json() == {"accepted": len(labels), "unknown_ids": 0, "late": 0}
    assert client.post("/detectors/det/windows/29/release", headers=KEY).json() == {
        "released": [27, 28, 29]
    }

    cfg = from_toml(CONFIG)
    counts = lb.cohort_counts(y, p, mask, W)
    offline = st.b_monitor(lb.pool_cohorts(counts, cfg.pooling_rule, cfg.label_delay), cfg.b_rule)
    alarms = client.get("/detectors/det/alarms").json()
    assert [a["raised_at"] for a in alarms] == st.b_alarm_times(offline)
    assert alarms and alarms[0]["raised_at"] >= 15
    assert alarms[0]["cause"] == "missed_attacks" and alarms[0]["summary"]
    lab = client.get("/detectors/det/status").json()["labelling"]
    assert lab["policy"] == "random" and lab["observed"]["p_normal"] == pytest.approx(0.5, abs=0.03)

    cohorts = client.get("/detectors/det/cohorts").json()
    assert {c["outcome"] for c in cohorts} <= {"healthy", "degraded", "insufficient_evidence"}
    assert any(c["outcome"] == "degraded" for c in cohorts)
    for c in cohorts:
        assert (c["value"] is None) == (c["outcome"] == "insufficient_evidence")
    status = client.get("/detectors/det/status").json()
    assert status["in_alarm"] is True and status["windows_released"] == 30


def test_request_errors(client):
    _register(client)
    ok = {"window": 0, "records": [{"id": "a", "prediction": 1}]}
    assert client.post("/detectors/det/windows", json=ok, headers=KEY).status_code == 200
    # out of order and reused id: conflict with stored state
    later = {"window": 5, "records": [{"id": "b", "prediction": 0}]}
    r = client.post("/detectors/det/windows", json=later, headers=KEY)
    assert r.status_code == 409 and "expected window 1" in r.json()["detail"]
    reused = {"window": 1, "records": [{"id": "a", "prediction": 0}]}
    assert client.post("/detectors/det/windows", json=reused, headers=KEY).status_code == 409
    # malformed bodies: 422 from request validation
    for body in (
        {"window": 1, "records": []},
        {"window": 1, "records": [{"id": "c", "prediction": 2}]},
        {"window": -1, "records": [{"id": "c", "prediction": 0}]},
    ):
        assert client.post("/detectors/det/windows", json=body, headers=KEY).status_code == 422
    bad_source = {"labels": [{"id": "a", "label": 1, "source": "guess"}]}
    assert client.post("/detectors/det/labels", json=bad_source, headers=KEY).status_code == 422
    # unknown detector and unknown window
    assert client.get("/detectors/nope/status").status_code == 404
    assert client.post("/detectors/nope/windows", json=ok, headers=KEY).status_code == 404
    assert client.post("/detectors/det/windows/9/release", headers=KEY).status_code == 404


def test_state_survives_an_app_restart(tmp_path):
    path = tmp_path / "keep.db"
    with TestClient(create_app(path, "test-key")) as c:
        _register(c)
        c.post(
            "/detectors/det/windows",
            json={"window": 0, "records": [{"id": "a", "prediction": 1}]},
            headers=KEY,
        )
    with TestClient(create_app(path, "test-key")) as c:
        assert c.get("/detectors").json() == ["det"]
        assert c.get("/detectors/det/status").json()["windows_received"] == 1


def test_openapi_documentation_lists_every_endpoint(client):
    paths = client.get("/openapi.json").json()["paths"]
    for p in (
        "/health",
        "/detectors",
        "/detectors/{detector_id}/config",
        "/detectors/{detector_id}/windows",
        "/detectors/{detector_id}/labels",
        "/detectors/{detector_id}/windows/{window}/release",
        "/detectors/{detector_id}/status",
        "/detectors/{detector_id}/cohorts",
        "/detectors/{detector_id}/alarms",
    ):
        assert p in paths
    assert client.get("/docs").status_code == 200


def test_app_requires_a_key(tmp_path):
    with pytest.raises(ValueError, match="API key"):
        create_app(tmp_path / "x.db", "")


def test_database_is_closed_when_the_app_stops(tmp_path):
    """On Windows an open database file cannot be deleted (found in the M5 replay)."""
    path = tmp_path / "closed.db"
    app = create_app(path, "test-key")
    with TestClient(app) as c:
        _register(c)
    path.unlink()  # fails if the file were still open on Windows; here: closed and checkpointed
    assert not (tmp_path / "closed.db-wal").exists()
