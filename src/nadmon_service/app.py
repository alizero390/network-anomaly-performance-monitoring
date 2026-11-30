"""HTTP layer of the monitoring service (build step M3, API_DESIGN_SPEC.md section 4).

FastAPI turns the ``MonitorService`` methods into web requests, checks every request
body (Pydantic models below) and generates interactive documentation at ``/docs``.
Requests that change data need the header ``X-API-Key``; reading does not.

Errors are returned as ``{"detail": "..."}`` with these status codes:
401 missing or wrong API key, 404 unknown detector or window, 409 a request that
conflicts with the stored state (window out of order, record id already used,
detector already registered), 422 a malformed request or config.
"""

from __future__ import annotations

import math
import secrets
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from nadmon_service.config import ServiceConfig
from nadmon_service.engine import MonitorError
from nadmon_service.service import MonitorService
from nadmon_service.store import StoreError

DASHBOARD_DIR = Path(__file__).parent / "dashboard"

# --- request bodies ---------------------------------------------------------------


class DetectorIn(BaseModel):
    config_toml: str = Field(
        description="Frozen config: configs/strategies.toml plus a [service] section"
    )


class RecordIn(BaseModel):
    id: str = Field(min_length=1, max_length=200, description="Unique record (flow) id")
    prediction: Literal[0, 1] = Field(description="1 = detector raised an alert")


class WindowIn(BaseModel):
    window: int = Field(ge=0, description="Window number; windows must arrive in order")
    records: list[RecordIn] = Field(min_length=1)


class LabelIn(BaseModel):
    id: str = Field(min_length=1, max_length=200)
    label: Literal[0, 1] = Field(description="1 = attack, 0 = normal")
    source: Literal["alert", "audit"] = Field(
        description="alert = from triage of a flagged record; audit = random audit sample"
    )
    category: str | None = Field(default=None, max_length=100, description="Attack category")


class LabelsIn(BaseModel):
    labels: list[LabelIn] = Field(min_length=1)


# --- responses --------------------------------------------------------------------


class WindowOut(BaseModel):
    window: int
    records: int
    flagged: int
    released: list[int] = Field(description="Windows whose labels this window released")


class LabelsOut(BaseModel):
    accepted: int
    unknown_ids: int
    late: int = Field(description="Labels for windows already judged: stored, not used")


class ReleaseOut(BaseModel):
    released: list[int]


class CohortOut(BaseModel):
    first: int
    last: int
    span: int
    judged_at: int = Field(description="Window at which the cohort's labels were judged")
    value: float | None = Field(description="Calibrated F1; null if not judged")
    outcome: Literal["healthy", "degraded", "insufficient_evidence"]
    reason: str
    attacks: float = Field(description="Labelled attacks (effective sample size if weighted)")
    normals: float = Field(description="Labelled normal records (effective if weighted)")
    alarm: bool = Field(description="This cohort raised an alarm")
    in_alarm: bool = Field(description="The monitor is in alarm after this cohort")


class CategoryOut(BaseModel):
    category: str
    share: float = Field(description="Share of the alarm cohorts' labelled attacks")
    reference_share: float | None = Field(description="Share on validation, if configured")
    recall: float | None
    reference_recall: float | None
    missed: float = Field(description="Missed attacks of this category (weighted if alert-first)")


class AlarmOut(BaseModel):
    raised_at: int = Field(description="Window at which the alarm was raised")
    first: int
    last: int
    value: float = Field(description="Calibrated F1 of the alarming cohort")
    cohorts: list[list[int]] = Field(description="The flagged cohorts that raised the alarm")
    recall: float
    fpr: float
    reference_recall: float
    reference_fpr: float
    cause: Literal["missed_attacks", "false_positive_burst", "attack_share_effect"]
    categories: list[CategoryOut]
    summary: str = Field(description="The explanation in one or two sentences")


def _config_out(cfg: ServiceConfig) -> dict:
    return {
        "detector_id": cfg.detector_id,
        "reference_f1_calibrated": cfg.reference_f1_calibrated,
        "threshold": cfg.threshold,
        "attack_share": cfg.attack_share,
        "reference_recall": cfg.reference_recall,
        "n_min": cfg.n_min,
        "m_min": cfg.m_min,
        "max_span": cfg.max_span,
        "drop": cfg.drop,
        "consecutive": cfg.consecutive,
        "rearm": cfg.rearm,
        "window_size": cfg.window_size,
        "label_delay": cfg.label_delay,
        "labelling": cfg.labelling,
        "p_alert": cfg.p_alert,
        "p_normal": cfg.p_normal,
    }


def _clean(value):
    """NaN is not valid JSON: send null instead."""
    return None if isinstance(value, float) and math.isnan(value) else value


# --- the application --------------------------------------------------------------


def create_app(database: str | Path, api_key: str) -> FastAPI:
    """Build the web application around one database file."""
    if not api_key:
        raise ValueError("an API key is required (set NADMON_API_KEY)")
    service = MonitorService(database)
    lock = threading.Lock()  # one request at a time changes or reads the monitors

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        service.close()  # release the database file when the app stops (needed on Windows)

    app = FastAPI(
        lifespan=lifespan,
        title="Intrusion detector monitoring service",
        version="1.0",
        description=(
            "Monitors a deployed intrusion detector with delayed, partial and "
            "alert-first labels (Strategy B of the thesis; API_DESIGN_SPEC.md)."
        ),
    )
    app.state.service = service

    def require_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
        if x_api_key is None or not secrets.compare_digest(x_api_key, api_key):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing or wrong X-API-Key")

    def call(fn, *args):
        """Run a service call and turn its errors into HTTP errors."""
        with lock:
            try:
                return fn(*args)
            except StoreError as e:
                code = 409 if "already registered" in str(e) else 404
                raise HTTPException(code, str(e)) from None
            except MonitorError as e:
                code = 404 if "has not been received" in str(e) else 409
                raise HTTPException(code, str(e)) from None

    write = [Depends(require_key)]

    @app.get("/health", tags=["service"])
    def health() -> dict:
        return {"status": "ok", "detectors": len(call(service.detectors))}

    @app.post("/detectors", status_code=201, dependencies=write, tags=["detectors"])
    def register(body: DetectorIn) -> dict:
        try:
            cfg = call(service.register, body.config_toml)
        except ValueError as e:  # invalid TOML or config values
            raise HTTPException(422, f"invalid config: {e}") from None
        return _config_out(cfg)

    @app.get("/detectors", tags=["detectors"])
    def detectors() -> list[str]:
        return call(service.detectors)

    @app.get("/detectors/{detector_id}/config", tags=["detectors"])
    def config(detector_id: str) -> dict:
        return _config_out(call(service.monitor, detector_id).config)

    @app.post("/detectors/{detector_id}/windows", dependencies=write, tags=["monitoring"])
    def add_window(detector_id: str, body: WindowIn) -> WindowOut:
        records = [(r.id, r.prediction) for r in body.records]
        released = call(service.add_window, detector_id, body.window, records)
        return WindowOut(
            window=body.window,
            records=len(records),
            flagged=sum(p for _, p in records),
            released=released,
        )

    @app.post("/detectors/{detector_id}/labels", dependencies=write, tags=["monitoring"])
    def add_labels(detector_id: str, body: LabelsIn) -> LabelsOut:
        labels = [item.model_dump() for item in body.labels]
        return LabelsOut(**call(service.add_labels, detector_id, labels))

    @app.post(
        "/detectors/{detector_id}/windows/{window}/release",
        dependencies=write,
        tags=["monitoring"],
    )
    def release(detector_id: str, window: int) -> ReleaseOut:
        return ReleaseOut(released=call(service.release, detector_id, window))

    @app.get("/detectors/{detector_id}/status", tags=["results"])
    def get_status(detector_id: str) -> dict:
        return call(lambda: service.monitor(detector_id).status())

    @app.get("/detectors/{detector_id}/cohorts", tags=["results"])
    def cohorts(detector_id: str) -> list[CohortOut]:
        table = call(lambda: service.monitor(detector_id).cohorts())
        return [
            CohortOut(
                first=int(r.first),
                last=int(r.last),
                span=int(r.span),
                judged_at=int(r.available_at),
                value=_clean(float(r.value)) if r.eligible_eval else None,
                outcome=r.outcome,
                reason=r.reason,
                attacks=float(r.attacks),
                normals=float(r.normals),
                alarm=bool(r.alarm),
                in_alarm=bool(r.in_alarm),
            )
            for r in table.itertuples(index=False)
        ]

    @app.get("/detectors/{detector_id}/alarms", tags=["results"])
    def alarms(detector_id: str) -> list[AlarmOut]:
        return [AlarmOut(**a) for a in call(lambda: service.monitor(detector_id).alarms())]

    # The dashboard (DASHBOARD_DESIGN_SPEC.md, DS1): static files, read-only (DS2)
    app.mount("/dashboard", StaticFiles(directory=DASHBOARD_DIR, html=True), name="dashboard")

    @app.get("/", include_in_schema=False)
    def home() -> RedirectResponse:
        return RedirectResponse("/dashboard/")

    return app
