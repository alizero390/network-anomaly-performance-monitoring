"""LUFlow day files and the cleaning rules fixed in RESEARCH_DECISIONS.md D27.

LUFlow (Lancaster University; github.com/ruzzzzz/LUFlow) publishes one zipped CSV per
day, ``<year>/<month>/<YYYY.MM.DD>.zip``, with flow features, ``time_start`` /
``time_end`` in microseconds since 1970 (UTC) and ``label`` in {benign, malicious,
outlier}. The cleaning, fixed before any model was trained:

1. flows labelled ``outlier`` are excluded (and counted);
2. timestamps written with too few digits are multiplied by the power of 10 that brings
   them into the file's day (the day before to the day after are accepted); a
   ``time_start`` that no power of 10 repairs drops the flow (counted);
3. exact duplicate rows are dropped (counted);
4. missing ports (ICMP, GRE and other protocols without ports) are set to -1.

Features are the numeric flow columns without IP addresses, timestamps and the label.
Each flow belongs to the UTC calendar day of its repaired ``time_start`` (one monitoring
window per day).
"""

from __future__ import annotations

import datetime as dt
import re
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

FEATURES = [
    "avg_ipt", "bytes_in", "bytes_out", "dest_port", "entropy", "num_pkts_out",
    "num_pkts_in", "proto", "src_port", "total_entropy", "duration",
]
NOT_FEATURES = ["src_ip", "dest_ip", "time_start", "time_end", "label"]
LABELS = ("benign", "malicious", "outlier")
US_PER_DAY = 86_400_000_000
_DAY_FILE = re.compile(r"(\d{4})\.(\d{2})\.(\d{2})\.zip$")


def file_date(path: Path | str) -> dt.date:
    """The day a LUFlow file is named after (``2020.06.19.zip`` -> 2020-06-19)."""
    m = _DAY_FILE.search(str(path))
    if m is None:
        raise ValueError(f"not a LUFlow day file: {path}")
    return dt.date(int(m[1]), int(m[2]), int(m[3]))


def day_files(root: Path, first: dt.date, last: dt.date) -> list[Path]:
    """Day files from ``first`` to ``last`` (inclusive), in date order."""
    files = [p for p in Path(root).glob("*/*/*.zip") if _DAY_FILE.search(p.name)]
    return sorted((p for p in files if first <= file_date(p) <= last), key=file_date)


def read_day(path: Path) -> pd.DataFrame:
    """The raw CSV inside one zipped day file."""
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.endswith(".csv")]
        if len(names) != 1:
            raise ValueError(f"{path} should hold exactly one CSV, holds {names}")
        with z.open(names[0]) as handle:
            return pd.read_csv(handle)


def day_start_us(day: dt.date) -> int:
    """Microseconds since 1970 at 00:00 UTC of ``day``."""
    return int(dt.datetime(day.year, day.month, day.day, tzinfo=dt.UTC).timestamp()) * 10**6


def repair_times(values: np.ndarray, day: dt.date) -> tuple[np.ndarray, np.ndarray]:
    """Rescale timestamps written with too few digits (rule 2).

    A value is multiplied by the smallest power of 10 (from 10**0 to 10**9) that brings it
    between the start of the day before ``day`` and the end of the day after it. Returns
    (repaired values, mask of values that no power of 10 repairs).
    """
    v = np.asarray(values, dtype=float)
    lo = day_start_us(day) - US_PER_DAY
    hi = day_start_us(day) + 2 * US_PER_DAY
    out = np.full(len(v), np.nan)
    for k in range(10):
        scaled = v * 10**k
        ok = np.isnan(out) & (scaled >= lo) & (scaled < hi)
        out[ok] = scaled[ok]
    bad = np.isnan(out)
    return out, bad


def clean_day(raw: pd.DataFrame, day: dt.date) -> tuple[pd.DataFrame, dict]:
    """Apply the D27 cleaning rules to one day file.

    Returns the cleaned flows (features, ``y`` = 1 for malicious, ``time_start`` in
    microseconds, ``day`` = UTC date of ``time_start``), sorted by ``time_start``, and
    the counts of what each rule removed or changed.
    """
    unknown = set(raw["label"].unique()) - set(LABELS)
    if unknown:
        raise ValueError(f"unexpected labels {sorted(unknown)}")
    stats = {"file_day": day.isoformat(), "raw": len(raw)}
    for label in LABELS:
        stats[label] = int((raw["label"] == label).sum())
    df = raw[raw["label"] != "outlier"].copy()
    stats["outliers_excluded"] = len(raw) - len(df)

    start, bad = repair_times(df["time_start"].to_numpy(), day)
    end, _ = repair_times(df["time_end"].to_numpy(), day)
    raw_start = df["time_start"].to_numpy(dtype=float)
    stats["time_start_repaired"] = int(((start != raw_start) & ~bad).sum())
    stats["time_start_unrepairable"] = int(bad.sum())
    df["time_start"], df["time_end"] = start, end
    df = df[~bad]

    before = len(df)
    df = df.drop_duplicates()
    stats["duplicates_dropped"] = before - len(df)

    ports = ["src_port", "dest_port"]
    stats["missing_ports_set"] = int(df[ports].isna().any(axis=1).sum())
    df[ports] = df[ports].fillna(-1)

    df["y"] = (df["label"] == "malicious").astype(int)
    df["day"] = pd.to_datetime(df["time_start"], unit="us", utc=True).dt.date
    df = df.sort_values("time_start", kind="stable").reset_index(drop=True)
    stats["kept"] = len(df)
    return df[[*FEATURES, "time_start", "day", "y"]], stats
