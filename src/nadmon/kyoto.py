"""Kyoto 2006+ (AnoShift subset files): loading and monthly windows (D33).

Columns of the AnoShift files (all stored as strings): 0 duration (binned), 1 service,
2 source bytes (binned), 3 destination bytes (binned), 4 count, 5-12 connection rates
and counts, 13 flag, 14 start time, 15-17 outputs of the honeypot's IDS, malware and
Ashula detectors, 18 label (1 normal, -1 known attack, -2 unknown attack), 19 protocol.

Kyoto's labels are derived from columns 15-17, so they are never features (leakage),
nor is the start time.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

CATEGORICAL = ["0", "1", "2", "3", "13", "19"]
NUMERIC = [str(i) for i in range(4, 13)]
FEATURES = CATEGORICAL + NUMERIC
TIME, LABEL = "14", "18"
EXCLUDED = ["15", "16", "17"]
WINDOW_SIZE = 5000


def read_year(folder: Path, year: int) -> pd.DataFrame:
    """One year's subset file: FEATURES (numeric as float), ``time`` and ``y`` (1 = attack)."""
    raw = pd.read_parquet(Path(folder) / f"{year}_subset.parquet",
                          columns=FEATURES + [TIME, LABEL])
    out = pd.DataFrame({c: raw[c].astype(str) for c in CATEGORICAL})
    for c in NUMERIC:
        out[c] = pd.to_numeric(raw[c], errors="raise").astype(float)
    out["time"] = pd.to_datetime(raw[TIME], format="%Y%m%d %H:%M:%S", errors="raise")
    label = raw[LABEL].astype(str)
    if not set(label.unique()) <= {"1", "-1", "-2"}:
        raise ValueError(f"{year}: unexpected labels {sorted(label.unique())}")
    out["y"] = (label != "1").astype(int)
    return out


def monthly_windows(data: pd.DataFrame, size: int = WINDOW_SIZE,
                    seed: int = 42) -> tuple[pd.DataFrame, pd.DataFrame]:
    """A uniform random sample of ``size`` records per calendar month, in time order.

    Returns (windows, months): ``windows`` holds the sampled records with ``month``
    ("YYYY-MM") and ``window`` (0, 1, ... in month order); ``months`` the records and
    attack share of every month and whether it has a window. A month with fewer than
    ``size`` records gets no window. The seed of a month is ``seed`` + YYYYMM.
    """
    month = data["time"].dt.strftime("%Y-%m")
    parts, rows = [], []
    for m in sorted(month.unique()):
        g = data[month == m]
        has = len(g) >= size
        rows.append({"month": m, "records": len(g), "attack_share": float(g["y"].mean()),
                     "window": has})
        if has:
            rng = np.random.default_rng(seed + int(m.replace("-", "")))
            pick = np.sort(rng.choice(len(g), size, replace=False))
            sample = g.iloc[pick].sort_values("time", kind="stable")
            parts.append(sample.assign(month=m))
    windows = pd.concat(parts, ignore_index=True)
    ids = {m: i for i, m in enumerate(sorted(windows["month"].unique()))}
    windows["window"] = windows["month"].map(ids)
    return windows, pd.DataFrame(rows)
