"""Core monitoring engine of the service, without HTTP or storage (build step M1).

One ``Monitor`` watches one detector. It receives windows of predictions and labels as
they arrive, and judges the labels of a window once they are released (S4). Judging
reuses the thesis functions unchanged (S2):

    rule B (random labels)          pool_cohorts -> b_monitor
    rule B_ipw_ess (alert-first)    pool_cohorts(weights=1/p) -> ipw_cohorts -> b_monitor

exactly as ``nadmon.experiment.run_stream`` does, so the service gives the same cohorts
and alarms as an offline run on the same labels.

Timing (S4). The labels of window w are released when window w + label_delay + 1
arrives (or when ``release`` is called). Their cohort counts as judged at time
w + label_delay, the same ``available_at`` as in the experiments. With label_delay 0,
send the labels of a window before the next window.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from nadmon import labels as lb
from nadmon import strategies as st
from nadmon_service import explain
from nadmon_service.config import ServiceConfig

LABEL_SOURCES = ("alert", "audit")


@dataclass
class Record:
    window: int
    prediction: int  # 1 = flagged (alert), 0 = unflagged


@dataclass
class Label:
    label: int  # 1 = attack, 0 = normal
    source: str  # "alert" or "audit"
    category: str | None = None
    late: bool = False  # arrived after its window was released (stored, not used)


@dataclass
class WindowCounts:
    """Frozen at release: everything a cohort needs from one window."""

    window: int
    records: int
    flagged: int
    tp: int
    fp: int
    fn: int
    tn: int
    # attack categories of labelled attacks: category -> [flagged, unflagged]
    categories: dict[str, list[int]] = field(default_factory=dict)

    @property
    def labelled_flagged(self) -> int:
        return self.tp + self.fp

    @property
    def labelled_unflagged(self) -> int:
        return self.fn + self.tn


class MonitorError(ValueError):
    """A request the monitor cannot accept (reported to the client as an error)."""


class Monitor:
    def __init__(self, config: ServiceConfig) -> None:
        self.config = config
        self.records: dict[str, Record] = {}
        self.labels: dict[str, Label] = {}
        self.window_sizes: dict[int, int] = {}
        self.window_flagged: dict[int, int] = {}
        self.window_records: dict[int, list[str]] = {}
        self.released: dict[int, WindowCounts] = {}

    # --- input ---------------------------------------------------------------------
    @property
    def last_window(self) -> int | None:
        return max(self.window_sizes) if self.window_sizes else None

    def add_window(self, window: int, records: list[tuple[str, int]]) -> list[int]:
        """Store one window of predictions; return the windows whose labels it releases."""
        last = self.last_window
        if last is not None and window != last + 1:
            raise MonitorError(f"expected window {last + 1}, got {window}")
        if not records:
            raise MonitorError("a window needs at least one record")
        ids = [r for r, _ in records]
        if len(set(ids)) != len(ids):
            raise MonitorError("record ids must be unique within a window")
        known = [r for r in ids if r in self.records]
        if known:
            raise MonitorError(f"record id already used in an earlier window: {known[0]}")
        if any(prediction not in (0, 1) for _, prediction in records):
            raise MonitorError("prediction must be 0 or 1")
        flagged = 0
        for record_id, prediction in records:
            self.records[record_id] = Record(window, int(prediction))
            flagged += int(prediction)
        self.window_sizes[window] = len(records)
        self.window_records[window] = ids
        self.window_flagged[window] = flagged
        due = window - self.config.label_delay - 1
        return self._release_up_to(due)

    def add_labels(self, labels: list[dict]) -> dict[str, int]:
        """Store labels. Each: id, label (0/1), source ("alert"/"audit"), optional category.

        Returns counts of accepted, unknown (no such record) and late labels.
        """
        return self.accept_labels(labels)[0]

    def accept_labels(self, labels: list[dict]) -> tuple[dict[str, int], list[tuple[str, Label]]]:
        """As ``add_labels``, and also return the accepted labels (for storage).

        All labels are checked before any is stored, so a bad label rejects the whole
        request and changes nothing.
        """
        for item in labels:
            if item.get("label") not in (0, 1):
                raise MonitorError("label must be 0 or 1")
            if item.get("source") not in LABEL_SOURCES:
                raise MonitorError(f"source must be one of {LABEL_SOURCES}")
        accepted: list[tuple[str, Label]] = []
        unknown = late = 0
        for item in labels:
            record = self.records.get(item["id"])
            if record is None:
                unknown += 1
                continue
            is_late = record.window in self.released
            label = Label(int(item["label"]), item["source"], item.get("category"), is_late)
            self.labels[item["id"]] = label
            accepted.append((item["id"], label))
            late += int(is_late)
        summary = {"accepted": len(accepted), "unknown_ids": unknown, "late": late}
        return summary, accepted

    def release(self, window: int) -> list[int]:
        """Release the labels of ``window`` and all earlier windows now (S4, early release)."""
        if window not in self.window_sizes:
            raise MonitorError(f"window {window} has not been received")
        return self._release_up_to(window)

    def _release_up_to(self, window: int) -> list[int]:
        done = []
        for w in sorted(self.window_sizes):
            if w > window or w in self.released:
                continue
            self.released[w] = self._freeze(w)
            done.append(w)
        return done

    def _freeze(self, window: int) -> WindowCounts:
        c = Counter()
        categories: dict[str, list[int]] = {}
        for record_id in self.window_records[window]:
            record = self.records[record_id]
            label = self.labels.get(record_id)
            if label is None or label.late:
                continue
            key = {(1, 1): "tp", (0, 1): "fp", (1, 0): "fn", (0, 0): "tn"}[
                (label.label, record.prediction)
            ]
            c[key] += 1
            if label.label == 1 and label.category:
                slot = categories.setdefault(label.category, [0, 0])
                slot[0 if record.prediction == 1 else 1] += 1
        return WindowCounts(
            window=window,
            records=self.window_sizes[window],
            flagged=self.window_flagged[window],
            tp=c["tp"],
            fp=c["fp"],
            fn=c["fn"],
            tn=c["tn"],
            categories=categories,
        )

    # --- judging (thesis functions) ------------------------------------------------
    def window_counts(self) -> pd.DataFrame:
        """Released windows in the format of nadmon.labels.cohort_counts."""
        rows = [
            {"window": w.window, "tp": w.tp, "fp": w.fp, "fn": w.fn, "tn": w.tn}
            for w in sorted(self.released.values(), key=lambda x: x.window)
        ]
        return pd.DataFrame(rows, columns=["window", "tp", "fp", "fn", "tn"])

    def _pooled(self) -> pd.DataFrame:
        counts = self.window_counts()
        if counts.empty:
            return pd.DataFrame()
        cfg = self.config
        if cfg.weighted:
            ess = lb.pool_cohorts(
                counts,
                cfg.pooling_rule,
                cfg.label_delay,
                weights=(1 / cfg.p_alert, 1 / cfg.p_normal),
            )
            return lb.ipw_cohorts(ess, cfg.p_alert, cfg.p_normal)
        return lb.pool_cohorts(counts, cfg.pooling_rule, cfg.label_delay)

    def cohorts(self) -> pd.DataFrame:
        """Judged cohorts with value, outcome and alarm state, in order of judgement.

        A last cohort that is not yet eligible and could still grow (fewer than max_span
        windows, ending at the last released window) is *pending*: it is not judged yet,
        because the next released window may join it.
        """
        pooled = self._pooled()
        if pooled.empty:
            return pooled
        last_released = max(self.released)
        tail = pooled.iloc[-1]
        if (
            not tail["eligible"]
            and tail["span"] < self.config.max_span
            and tail["last"] == last_released
        ):
            pooled = pooled.iloc[:-1]
        if pooled.empty:
            return pooled
        out = st.b_monitor(pooled, self.config.b_rule)
        out["outcome"] = np.where(
            ~out["eligible_eval"],
            "insufficient_evidence",
            np.where(out["flagged"], "degraded", "healthy"),
        )
        out["reason"] = [self._reason(row) for row in out.itertuples(index=False)]
        return out

    def _reason(self, row) -> str:
        if row.eligible_eval:
            return ""
        what = "effective " if self.config.weighted else ""
        if row.attacks < self.config.n_min:
            return f"too few {what}labelled attacks ({row.attacks:.0f} of {self.config.n_min})"
        if row.normals < self.config.m_min:
            return (
                f"too few {what}labelled normal records ({row.normals:.0f} of {self.config.m_min})"
            )
        return "metric undefined"

    def alarms(self) -> list[dict]:
        """Alarms in order, each with its explanation (S7, ``explain.explain_alarms``)."""
        return explain.explain_alarms(self)

    def status(self) -> dict:
        cohorts = self.cohorts()
        judged = cohorts[cohorts["eligible_eval"]] if not cohorts.empty else cohorts
        in_alarm = bool(cohorts["in_alarm"].iloc[-1]) if not cohorts.empty else False
        alarm_since = None
        if in_alarm:
            alarm_since = int(cohorts.loc[cohorts["alarm"], "available_at"].iloc[-1])
        last = None
        if not judged.empty:
            r = judged.iloc[-1]
            last = {
                "first": int(r["first"]),
                "last": int(r["last"]),
                "value": float(r["value"]),
                "outcome": str(r["outcome"]),
            }
        # Silence is not health (thesis Table 9.1): if the newest cohorts could not be
        # judged, say since when, so a client never shows an old verdict as current.
        insufficient_since = None
        if not cohorts.empty:
            outcomes = cohorts["outcome"].tolist()
            k = len(outcomes)
            while k > 0 and outcomes[k - 1] == "insufficient_evidence":
                k -= 1
            if k < len(outcomes):
                insufficient_since = int(cohorts["first"].iloc[k])
        return {
            "detector_id": self.config.detector_id,
            "in_alarm": in_alarm,
            "insufficient_evidence_since_window": insufficient_since,
            "alarm_since_window": alarm_since,
            "last_judged_cohort": last,
            "reference": self.config.reference_f1_calibrated,
            "threshold": self.config.threshold,
            "windows_received": len(self.window_sizes),
            "windows_released": len(self.released),
            "last_window": self.last_window,
            "labelling": explain.labelling_check(self),
        }
