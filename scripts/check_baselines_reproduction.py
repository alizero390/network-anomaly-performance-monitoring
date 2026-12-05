"""Check that Strategy B inside run_baselines.py equals the D14 code path (ex.run_stream).

Usage (repository root):

    python scripts/check_baselines_reproduction.py validation --streams 5

For the first ``--streams`` streams of every scenario, rebuilds the stream exactly as
``ex.run_grid`` does, runs ``ex.run_stream`` and compares its B rows (every label
condition) with the B rows saved by scripts/run_baselines.py. Prints the result and writes
it to results/baselines/<partition>/reproduction.txt.

(The stored D23 validation rerun cannot serve as the reference: it was made before the
hash-seed fix of 2026-11-26, and its own run.json records that it did not reproduce.)
"""

from __future__ import annotations

import argparse
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))

import run_baselines as rb  # noqa: E402
from nadmon import experiment as ex  # noqa: E402
from nadmon import frozen  # noqa: E402
from nadmon import scenarios as sc  # noqa: E402

COLS = ["detected", "detection_delay", "false_alerts", "any_false_alert", "alarms"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("partition", choices=("validation", "test"))
    parser.add_argument("--streams", type=int, default=5)
    args = parser.parse_args()
    out = rb.OUT_ROOT / args.partition
    saved = pd.read_csv(out / "stream_results.csv.gz")
    saved = saved[saved["method"] == "B"]

    scfg = frozen.read_config(rb.STRATEGIES)
    cal = frozen.calibration_from_config(scfg)
    s = frozen.settings_from_config(scfg)
    part, _ = rb.load(args.partition)
    if args.partition == "validation":
        _, pool_idx = ex.split_validation(len(part.y), s.seed)
        pool = part.subset(pool_idx)
    else:
        pool = part
    scenarios = rb.scenarios_for(pool, cal)
    index = sc.stratum_index(pool.strata)
    rows = []
    for j, scen in enumerate(scenarios):
        for k in range(args.streams):
            rng = ex._stream_rng(s, j, k, salt=3)
            idx = sc.build_stream(scen, index, rng, s.window_size, s.n_windows, s.onset)
            seed = int(rng.integers(0, 2**31 - 1))
            for r in ex.run_stream(pool, idx, scen, k, ex.label_conditions(s), cal, s, None, seed):
                if r["strategy"] == "B":
                    rows.append(r)
    ref = pd.DataFrame(rows)
    m = ref.merge(saved, on=["scenario", "stream", "condition"], suffixes=("_ref", ""))
    same = np.ones(len(m), dtype=bool)
    for c in COLS:
        a, b = m[c].to_numpy(dtype=float), m[c + "_ref"].to_numpy(dtype=float)
        same &= (a == b) | (np.isnan(a) & np.isnan(b))
    text = (
        f"B in run_baselines.py against ex.run_stream (D14 code path), first {args.streams} "
        f"streams of each of {len(scenarios)} scenarios, all label conditions: "
        + (f"identical ({len(m)} rows)" if same.all() and len(m) == len(ref)
           else f"DIFFERENT in {int((~same).sum())} of {len(m)} rows (reference {len(ref)})")
    )
    (out / "reproduction.txt").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
