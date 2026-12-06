"""Clean LUFlow and build the daily windows and the training pool (D27 and its amendment).

Usage (repository root, virtual environment active, LUFlow folder configured):

    python scripts/prepare_luflow.py

For every day file from 2020-06-19 to 2021-02-28 (the June 2022 files are not used):
the D27 cleaning rules (``nadmon.luflow.clean_day``) are applied to every flow; each
flow belongs to the UTC day of its ``time_start``. Then:

- every day with a file of its own gets one monitoring window: a uniform random sample of 5,000 of
  its cleaned flows (fixed seed per day, without replacement), kept in time order;
- training days (June-July 2020) also give a 5% uniform sample of their cleaned flows
  to the training pool, from which ``scripts/train_luflow.py`` draws at most 1,000,000.

Outputs (outside the repository, next to the data: ``<luflow_dir>_prepared/``):
    windows.csv.gz      the daily windows (features, time_start, day, y, window)
    train_pool.csv.gz   the training pool
Committed: ``results/luflow/cleaning.csv`` (what each rule did, per file) and
``results/luflow/days.csv`` (flows, attacks and window per day).
"""

from __future__ import annotations

import datetime as dt
import json
import time

import numpy as np
import pandas as pd

from nadmon import luflow as lf
from nadmon.config import PROJECT_DIR, load_luflow_dir
from nadmon.provenance import run_metadata

FIRST, LAST = dt.date(2020, 6, 19), dt.date(2021, 2, 28)
TRAIN_LAST = dt.date(2020, 7, 31)
VALIDATION = (dt.date(2020, 8, 1), dt.date(2020, 8, 31))
WINDOW = 5000
TRAIN_POOL_SHARE = 0.05
SEED = 20261206
OUT = PROJECT_DIR / "results" / "luflow"


def day_seed(day: dt.date, salt: int) -> int:
    return SEED + 1000 * salt + day.toordinal()


def window_sample(flows: pd.DataFrame, day: dt.date) -> pd.DataFrame:
    """5,000 flows of one day, uniform without replacement, in time order."""
    rng = np.random.default_rng(day_seed(day, 1))
    take = np.sort(rng.choice(len(flows), size=min(WINDOW, len(flows)), replace=False))
    return flows.iloc[take]


def main() -> None:
    start = time.time()
    root = load_luflow_dir()
    prepared = root.parent / f"{root.name}_prepared"
    prepared.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    files = lf.day_files(root, FIRST, LAST)
    print(f"{len(files)} day files from {FIRST} to {LAST} in {root}")
    cleaning, by_day, pool, windows, days = [], {}, [], [], []
    file_days = {lf.file_date(p) for p in files}
    stray = {}  # flows of days without a file of their own (seconds before midnight)

    def finish(d: dt.date) -> None:
        """Build the window of day ``d`` once no later file can add flows to it."""
        parts = by_day.pop(d)
        if d not in file_days:  # a missing day, or the day before the first file
            stray[d.isoformat()] = int(sum(len(x) for x in parts))
            return
        flows = pd.concat(parts).sort_values("time_start", kind="stable")
        if d <= TRAIN_LAST:
            period = "train"
        elif VALIDATION[0] <= d <= VALIDATION[1]:
            period = "validation"
        else:
            period = "test"
        sample = window_sample(flows, d)
        windows.append(sample.assign(window=len(days)))
        days.append({"day": d.isoformat(), "period": period, "window": len(days),
                     "flows": len(flows), "attacks": int(flows["y"].sum()),
                     "attack_share": float(flows["y"].mean()), "window_flows": len(sample),
                     "window_attacks": int(sample["y"].sum())})

    for n, path in enumerate(files, start=1):
        day = lf.file_date(path)
        clean, stats = lf.clean_day(lf.read_day(path), day)
        cleaning.append(stats)
        for d, part in clean.groupby("day", sort=True):
            by_day.setdefault(d, []).append(part)
        if day <= TRAIN_LAST:
            rng = np.random.default_rng(day_seed(day, 2))
            pool.append(clean[rng.random(len(clean)) < TRAIN_POOL_SHARE])
        # A file holds its own day plus the last seconds of the day before, so every
        # earlier day is complete once this file is read.
        for d in sorted(x for x in by_day if x < day - dt.timedelta(days=1)):
            finish(d)
        if n % 20 == 0:
            print(f"   {n}/{len(files)} files ({path.name})", flush=True)
    for d in sorted(by_day):
        finish(d)

    pd.concat(windows).to_csv(prepared / "windows.csv.gz", index=False, lineterminator="\n")
    pd.concat(pool).to_csv(prepared / "train_pool.csv.gz", index=False, lineterminator="\n")
    pd.DataFrame(cleaning).to_csv(OUT / "cleaning.csv", index=False, lineterminator="\n")
    days = pd.DataFrame(days)
    days.to_csv(OUT / "days.csv", index=False, lineterminator="\n")

    clean_total = pd.DataFrame(cleaning).drop(columns="file_day").sum()
    info = {
        "files": len(files),
        "first_file": FIRST.isoformat(),
        "last_file": LAST.isoformat(),
        "window_flows": WINDOW,
        "train_pool_share": TRAIN_POOL_SHARE,
        "seed": SEED,
        "cleaning_totals": {k: int(v) for k, v in clean_total.items()},
        "windows_by_period": days["period"].value_counts().to_dict(),
        "short_windows": int((days["window_flows"] < WINDOW).sum()),
        "days_without_file": sorted(set(pd.date_range(FIRST, LAST).date) - file_days),
        "stray_flows_dropped": stray,
        "days_without_attacks": days.loc[days["attacks"] == 0, "day"].tolist(),
        "train_pool_flows": int(sum(len(p) for p in pool)),
        "minutes": round((time.time() - start) / 60, 1),
        **run_metadata(),
    }
    (OUT / "prepare.json").write_text(json.dumps(info, indent=2, default=str) + "\n",
                                      encoding="utf-8")
    print(json.dumps({k: info[k] for k in ("cleaning_totals", "windows_by_period",
                                          "short_windows", "train_pool_flows")}, indent=2))
    print(f"Done in {info['minutes']} minutes. Prepared data in {prepared}")


if __name__ == "__main__":
    main()
