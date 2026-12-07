"""Capacity-limited triage (RESEARCH_DECISIONS.md D30).

Usage (repository root, virtual environment active, raw data and predictions available):

    python scripts/run_triage.py --partition validation [--quick]
    python scripts/run_triage.py --partition test --confirm-committed   # once

In every window of 5,000 records the team labels the 1,000 records with the highest
attack probability, and audits each other record at random with probability epsilon
(0, 1%, 2.5%, 5%); labels are released with delay 5. Monitors on the same streams and
label draws: B (unweighted), B_ipw_ess (weights 1/q, Kish ESS from per-record weights),
PR_per_class (D28, unweighted) and AV_ipw (D29, weights 1/q; not applicable at
epsilon = 0). Nothing is tuned: B's settings come from configs/strategies.toml and the
thresholds of PR_per_class and AV_ipw from configs/pr_baseline.toml. Streams are the D24
streams of the controlled grid (same scenarios, seeds and stream records).
Outputs in results/triage/<partition>/.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_baselines as rb  # noqa: E402
import run_pr_baseline as rpb  # noqa: E402
from nadmon import anytime_valid as av  # noqa: E402
from nadmon import evaluation as ev  # noqa: E402
from nadmon import experiment as ex  # noqa: E402
from nadmon import frozen  # noqa: E402
from nadmon import labels as lb  # noqa: E402
from nadmon import scenarios as sc  # noqa: E402
from nadmon import sequential_risk as sr  # noqa: E402
from nadmon import strategies as st  # noqa: E402
from nadmon import triage as tr  # noqa: E402
from nadmon.config import PROJECT_DIR  # noqa: E402
from nadmon.provenance import run_metadata  # noqa: E402

OUT = PROJECT_DIR / "results" / "triage"
DELAY = 5
G: dict = {}


def condition_name(eps: float) -> str:
    return f"top{tr.CAPACITY}_eps{eps * 100:g}_d{DELAY}"


def monitors(y, p, score, eps, seed, s, cal, thr, stop) -> dict[str, tuple[list, list]]:
    """Alarm (data windows, alarm times) of every monitor for one label draw."""
    W = s.window_size
    lab, q = tr.triage_mask(score, W, tr.CAPACITY, eps, seed)
    rule = lb.PoolingRule(cal.n_min, s.m_min, s.max_span)
    b_rule = ex._b_rule(cal, s, "f1_calibrated")
    out = {}
    raw = lb.cohort_counts(y, p, lab, W)
    weighted = tr.weighted_window_counts(y, p, lab, q, W)
    for name, counts in (("B", raw), ("B_ipw_ess", weighted)):
        mon = st.b_monitor(lb.pool_cohorts(counts, rule, DELAY), b_rule)
        a = mon[mon["alarm"]]
        out[name] = (a["last"].astype(int).tolist(), a["available_at"].astype(int).tolist())
    w = sr.pr_alarms(y, p, lab, W, "per_class", thr, stop)
    out["PR_per_class"] = (w, [x + DELAY for x in w])
    if eps > 0:
        w = av.av_alarms(y, p, lab, q, eps, W, thr, stop_when=stop)
        out["AV_ipw"] = (w, [x + DELAY for x in w])
    return out


def _stream(job: tuple[int, int]) -> list[dict]:
    j, k = job
    s, pool, cal = G["settings"], G["pool"], G["cal"]
    scen = G["scenarios"][j]
    harmful = scen.intended == "harmful"
    rng = ex._stream_rng(s, j, k, salt=3)  # the streams of run_baselines and D28
    idx = sc.build_stream(scen, G["index"], rng, s.window_size, s.n_windows, s.onset)
    seed = int(rng.integers(0, 2**31 - 1))
    y, p, score = pool.y[idx], pool.p[idx], G["score"][idx]
    rows = []
    for eps in tr.EPSILONS:
        # the same audit draw u for every epsilon: a larger epsilon adds audited records
        res = monitors(y, p, score, eps, seed + 7000, s, cal, G["thr"], None)
        for method, (data, times) in res.items():
            rows.append({"scenario": scen.name, "harmful": harmful, "stream": k,
                         "condition": condition_name(eps), "epsilon": eps,
                         "method": method, **ev.score_events(data, times, s.onset, harmful)})
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--partition", choices=("validation", "test"), required=True)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--confirm-committed", action="store_true")
    args = parser.parse_args()
    test = args.partition == "test"
    if args.quick and test:
        raise SystemExit("--quick is for validation only.")
    thr = rpb.read_thresholds(args.confirm_committed, test)["unsw"]
    out = OUT / (args.partition + ("_quick" if args.quick else ""))
    if test and (out / "run.json").is_file():
        raise SystemExit("A D30 test run already exists: the test partition is used once.")
    start = time.time()
    scfg = frozen.read_config(rb.STRATEGIES)
    cal = frozen.calibration_from_config(scfg)
    s = frozen.settings_from_config(scfg)
    if args.quick:
        s = replace(s, n_streams=20)
    print(f"1. Loading the {args.partition} partition ...", flush=True)
    part, score = rb.load(args.partition)
    if args.partition == "validation":
        _, pool_idx = ex.split_validation(len(part.y), s.seed)
        part, score = part.subset(pool_idx), score[pool_idx]
    scenarios = rb.scenarios_for(part, cal)
    G.update(settings=s, cal=cal, thr=thr, pool=part, score=np.asarray(score),
             scenarios=scenarios, index=sc.stratum_index(part.strata))
    parts_dir = out / "parts"
    parts_dir.mkdir(parents=True, exist_ok=True)
    print(f"2. {len(scenarios)} scenarios x {s.n_streams} streams ...", flush=True)
    tables = []
    with mp.get_context("fork").Pool(args.workers) as pool:
        for j, scen in enumerate(scenarios):
            path = parts_dir / f"{j:02d}_{scen.name}.csv.gz"
            if path.is_file():
                tables.append(pd.read_csv(path))
                continue
            rows = []
            for r in pool.imap(_stream, [(j, k) for k in range(s.n_streams)], chunksize=4):
                rows += r
            pd.DataFrame(rows).to_csv(path, index=False, lineterminator="\n")
            tables.append(pd.DataFrame(rows))
            print(f"   {scen.name} done", flush=True)
    results = pd.concat(tables, ignore_index=True)
    results.to_csv(out / "stream_results.csv.gz", index=False, lineterminator="\n")
    summary = ev.summarise(results.rename(columns={"method": "strategy"}),
                           ["scenario", "condition", "strategy"])
    summary.to_csv(out / "summary.csv", index=False, lineterminator="\n")
    info = {"partition": args.partition, "quick": args.quick, "capacity": tr.CAPACITY,
            "epsilons": list(tr.EPSILONS), "delay": DELAY, "thresholds": thr,
            "config_sha256": frozen.config_hash(rpb.CONFIG), "streams_per_scenario": s.n_streams,
            "minutes": round((time.time() - start) / 60, 1), **run_metadata()}
    (out / "run.json").write_text(json.dumps(info, indent=2, default=str) + "\n",
                                  encoding="utf-8")
    print(f"Done in {info['minutes']} minutes. Outputs in {out}")


if __name__ == "__main__":
    main()
