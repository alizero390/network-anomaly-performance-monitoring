"""SQLite storage of the monitoring service (build step M2, API_DESIGN_SPEC.md section 5).

Everything the engine knows is stored, so a ``Monitor`` can be rebuilt exactly after a
restart: the detector's frozen config, every window, every record's prediction, every
label (with its source and the ``late`` flag) and the counts frozen at release. The
frozen counts are stored, not recomputed, because labels that arrived late must never
change a window that was already judged (S4).

Uses only Python's built-in ``sqlite3``: one file, no server.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from nadmon_service.config import ServiceConfig, from_toml
from nadmon_service.engine import Label, Monitor, Record, WindowCounts

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS detectors (
    detector TEXT PRIMARY KEY,
    config_toml TEXT NOT NULL,
    registered_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS windows (
    detector TEXT NOT NULL REFERENCES detectors(detector),
    window INTEGER NOT NULL,
    records INTEGER NOT NULL,
    flagged INTEGER NOT NULL,
    received_at TEXT NOT NULL,
    PRIMARY KEY (detector, window)
);
CREATE TABLE IF NOT EXISTS records (
    detector TEXT NOT NULL,
    record_id TEXT NOT NULL,
    window INTEGER NOT NULL,
    position INTEGER NOT NULL,
    prediction INTEGER NOT NULL CHECK (prediction IN (0, 1)),
    PRIMARY KEY (detector, record_id),
    FOREIGN KEY (detector, window) REFERENCES windows(detector, window)
);
CREATE INDEX IF NOT EXISTS records_by_window ON records (detector, window, position);
CREATE TABLE IF NOT EXISTS labels (
    detector TEXT NOT NULL,
    record_id TEXT NOT NULL,
    label INTEGER NOT NULL CHECK (label IN (0, 1)),
    source TEXT NOT NULL CHECK (source IN ('alert', 'audit')),
    category TEXT,
    late INTEGER NOT NULL,
    received_at TEXT NOT NULL,
    PRIMARY KEY (detector, record_id),
    FOREIGN KEY (detector, record_id) REFERENCES records(detector, record_id)
);
CREATE TABLE IF NOT EXISTS window_counts (
    detector TEXT NOT NULL,
    window INTEGER NOT NULL,
    tp INTEGER NOT NULL, fp INTEGER NOT NULL, fn INTEGER NOT NULL, tn INTEGER NOT NULL,
    categories TEXT NOT NULL,
    released_at TEXT NOT NULL,
    PRIMARY KEY (detector, window),
    FOREIGN KEY (detector, window) REFERENCES windows(detector, window)
);
"""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class StoreError(ValueError):
    """A storage request that cannot be met (unknown or duplicate detector)."""


class Store:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        self.db = sqlite3.connect(self.path, isolation_level=None, check_same_thread=False)
        self.db.execute("PRAGMA foreign_keys = ON")
        if self.path != ":memory:":
            self.db.execute("PRAGMA journal_mode = WAL")
        self.db.executescript(SCHEMA)
        row = self.db.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
        if row is None:
            self.db.execute("INSERT INTO meta VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
        elif int(row[0]) != SCHEMA_VERSION:
            raise StoreError(f"database schema {row[0]}, this code needs {SCHEMA_VERSION}")

    def close(self) -> None:
        """Close the database; on a file database, fold the WAL journal back in first."""
        if self.path != ":memory:":
            self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        self.db.close()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Everything inside is saved together, or not at all."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        self.db.execute("COMMIT")

    # --- detectors -----------------------------------------------------------------
    def add_detector(self, config_toml: str) -> ServiceConfig:
        config = from_toml(config_toml)
        if self.has_detector(config.detector_id):
            raise StoreError(f"detector {config.detector_id!r} is already registered")
        self.db.execute(
            "INSERT INTO detectors VALUES (?, ?, ?)", (config.detector_id, config_toml, _now())
        )
        return config

    def has_detector(self, detector: str) -> bool:
        row = self.db.execute("SELECT 1 FROM detectors WHERE detector = ?", (detector,))
        return row.fetchone() is not None

    def detector_ids(self) -> list[str]:
        rows = self.db.execute("SELECT detector FROM detectors ORDER BY detector")
        return [r[0] for r in rows]

    def config_text(self, detector: str) -> str:
        row = self.db.execute(
            "SELECT config_toml FROM detectors WHERE detector = ?", (detector,)
        ).fetchone()
        if row is None:
            raise StoreError(f"unknown detector {detector!r}")
        return row[0]

    # --- saving engine changes -----------------------------------------------------
    def save_window(self, detector: str, window: int, records: list[tuple[str, int]]) -> None:
        flagged = sum(p for _, p in records)
        self.db.execute(
            "INSERT INTO windows VALUES (?, ?, ?, ?, ?)",
            (detector, window, len(records), flagged, _now()),
        )
        self.db.executemany(
            "INSERT INTO records VALUES (?, ?, ?, ?, ?)",
            ((detector, rid, window, i, int(p)) for i, (rid, p) in enumerate(records)),
        )

    def save_labels(self, detector: str, labels: list[tuple[str, Label]]) -> None:
        now = _now()
        self.db.executemany(
            "INSERT OR REPLACE INTO labels VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                (detector, rid, lab.label, lab.source, lab.category, int(lab.late), now)
                for rid, lab in labels
            ),
        )

    def save_release(self, detector: str, counts: list[WindowCounts]) -> None:
        now = _now()
        self.db.executemany(
            "INSERT INTO window_counts VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                (detector, c.window, c.tp, c.fp, c.fn, c.tn, json.dumps(c.categories), now)
                for c in counts
            ),
        )

    # --- rebuilding a monitor ------------------------------------------------------
    def load_monitor(self, detector: str) -> Monitor:
        """Rebuild the detector's monitor exactly as it was."""
        monitor = Monitor(from_toml(self.config_text(detector)))
        for window, records, flagged in self.db.execute(
            "SELECT window, records, flagged FROM windows WHERE detector = ? ORDER BY window",
            (detector,),
        ):
            monitor.window_sizes[window] = records
            monitor.window_flagged[window] = flagged
            monitor.window_records[window] = []
        for rid, window, prediction in self.db.execute(
            "SELECT record_id, window, prediction FROM records WHERE detector = ? "
            "ORDER BY window, position",
            (detector,),
        ):
            monitor.records[rid] = Record(window, prediction)
            monitor.window_records[window].append(rid)
        for rid, label, source, category, late in self.db.execute(
            "SELECT record_id, label, source, category, late FROM labels WHERE detector = ?",
            (detector,),
        ):
            monitor.labels[rid] = Label(label, source, category, bool(late))
        for window, tp, fp, fn, tn, categories in self.db.execute(
            "SELECT window, tp, fp, fn, tn, categories FROM window_counts "
            "WHERE detector = ? ORDER BY window",
            (detector,),
        ):
            monitor.released[window] = WindowCounts(
                window=window,
                records=monitor.window_sizes[window],
                flagged=monitor.window_flagged[window],
                tp=tp,
                fp=fp,
                fn=fn,
                tn=tn,
                categories=json.loads(categories),
            )
        return monitor
