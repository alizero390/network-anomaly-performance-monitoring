"""Replay a recorded stream through the service's HTTP API (build step M5, S9).

The stream is sent window by window exactly as a live detector and analysts would send
it: a window of predictions, then the labels that analysts produced for it. The labels
are the same draws the offline thesis run used, so the service's alarms can be compared
with the committed offline results one to one.

Requests go through FastAPI's ``TestClient``: the full HTTP stack (routing, request
validation, JSON, API key) runs in the same process, so no server has to be started.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from nadmon import labels as lb
from nadmon import strategies as st
from nadmon_service.config import ServiceConfig

KEY = "replay-key"


def service_toml(
    base_toml: str,
    detector_id: str,
    delay: int,
    labelling: str,
    p_alert: float = 0.9,
    p_normal: float = 0.1,
) -> str:
    """The frozen config text plus the [service] section for one replay."""
    lines = [
        "",
        "[service]",
        f'detector_id = "{detector_id}"',
        f"label_delay = {delay}",
        f'labelling = "{labelling}"',
    ]
    if labelling == "alert_first":
        lines += [f"p_alert = {p_alert}", f"p_normal = {p_normal}"]
    return base_toml.rstrip() + "\n" + "\n".join(lines) + "\n"


def offline_alarm_windows(y, p, mask, cfg: ServiceConfig, window_size: int) -> list[int]:
    """The thesis pipeline on the same labels; alarm cohorts' last windows, 1-based."""
    counts = lb.cohort_counts(y, p, mask, window_size)
    if cfg.weighted:
        ess = lb.pool_cohorts(
            counts, cfg.pooling_rule, cfg.label_delay, weights=(1 / cfg.p_alert, 1 / cfg.p_normal)
        )
        pooled = lb.ipw_cohorts(ess, cfg.p_alert, cfg.p_normal)
    else:
        pooled = lb.pool_cohorts(counts, cfg.pooling_rule, cfg.label_delay)
    monitored = st.b_monitor(pooled, cfg.b_rule)
    return [int(w) + 1 for w in monitored.loc[monitored["alarm"], "last"]]


def replay(
    client,
    config_toml: str,
    y: np.ndarray,
    p: np.ndarray,
    category: np.ndarray,
    mask: np.ndarray,
    window_size: int,
    progress: Callable[[str], None] | None = None,
) -> dict:
    """Send the stream through the API; return the service's alarms, cohorts and status.

    Windows are numbered from 1, as in the thesis tables. Record ids are the record's
    position in the stream. The labels of a window are sent right after it, so with a
    label delay of 0 they are complete before the next window releases them.
    """
    headers = {"X-API-Key": KEY}
    r = client.post("/detectors", json={"config_toml": config_toml}, headers=headers)
    r.raise_for_status()
    detector = r.json()["detector_id"]
    n = len(y) // window_size
    for w in range(n):
        sl = slice(w * window_size, (w + 1) * window_size)
        ids = [str(i) for i in range(sl.start, sl.stop)]
        records = [{"id": i, "prediction": int(v)} for i, v in zip(ids, p[sl], strict=True)]
        r = client.post(
            f"/detectors/{detector}/windows",
            json={"window": w + 1, "records": records},
            headers=headers,
        )
        r.raise_for_status()
        yw, pw, cw = y[sl], p[sl], category[sl]
        labels = [
            {
                "id": ids[k],
                "label": int(yw[k]),
                "source": "alert" if pw[k] == 1 else "audit",
                "category": str(cw[k]) if yw[k] == 1 else None,
            }
            for k in np.flatnonzero(mask[sl])
        ]
        if labels:
            r = client.post(
                f"/detectors/{detector}/labels", json={"labels": labels}, headers=headers
            )
            r.raise_for_status()
        if progress and (w + 1) % 20 == 0:
            progress(f"{detector}: window {w + 1} of {n}")
    client.post(f"/detectors/{detector}/windows/{n}/release", headers=headers).raise_for_status()
    alarms = client.get(f"/detectors/{detector}/alarms").json()
    return {
        "detector": detector,
        "alarm_windows": [a["last"] for a in alarms],
        "alarms": alarms,
        "cohorts": client.get(f"/detectors/{detector}/cohorts").json(),
        "status": client.get(f"/detectors/{detector}/status").json(),
    }
