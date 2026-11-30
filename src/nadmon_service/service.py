"""The monitoring service: engine plus storage (build step M2).

Every request is checked by the engine and saved in one database transaction. If the
engine rejects a request, nothing is saved; if saving fails, the transaction is rolled
back and the detector's monitor is rebuilt from the database, so memory and disk never
disagree. The HTTP layer (M3) calls only this class.
"""

from __future__ import annotations

from pathlib import Path

from nadmon_service.config import ServiceConfig
from nadmon_service.engine import Monitor
from nadmon_service.store import Store, StoreError


class MonitorService:
    def __init__(self, database: str | Path) -> None:
        self.store = Store(database)
        self._monitors: dict[str, Monitor] = {}

    def close(self) -> None:
        self.store.close()

    # --- detectors -----------------------------------------------------------------
    def register(self, config_toml: str) -> ServiceConfig:
        with self.store.transaction():
            config = self.store.add_detector(config_toml)
        return config

    def detectors(self) -> list[str]:
        return self.store.detector_ids()

    def monitor(self, detector: str) -> Monitor:
        """The detector's monitor, loaded from the database the first time it is used."""
        if detector not in self._monitors:
            if not self.store.has_detector(detector):
                raise StoreError(f"unknown detector {detector!r}")
            self._monitors[detector] = self.store.load_monitor(detector)
        return self._monitors[detector]

    def _run(self, detector: str, change):
        """Apply ``change(monitor)`` and save it atomically; rebuild memory on failure."""
        monitor = self.monitor(detector)
        try:
            with self.store.transaction():
                return change(monitor)
        except Exception:
            # The engine may have changed memory before the failure: reload from disk.
            self._monitors.pop(detector, None)
            raise

    # --- requests ------------------------------------------------------------------
    def add_window(self, detector: str, window: int, records: list[tuple[str, int]]) -> list[int]:
        def change(monitor: Monitor) -> list[int]:
            released = monitor.add_window(window, records)
            self.store.save_window(detector, window, records)
            self.store.save_release(detector, [monitor.released[w] for w in released])
            return released

        return self._run(detector, change)

    def add_labels(self, detector: str, labels: list[dict]) -> dict[str, int]:
        def change(monitor: Monitor) -> dict[str, int]:
            summary, accepted = monitor.accept_labels(labels)
            self.store.save_labels(detector, accepted)
            return summary

        return self._run(detector, change)

    def release(self, detector: str, window: int) -> list[int]:
        def change(monitor: Monitor) -> list[int]:
            released = monitor.release(window)
            self.store.save_release(detector, [monitor.released[w] for w in released])
            return released

        return self._run(detector, change)
