"""Imperfect labelling: label noise and audit-rate drift (RESEARCH_DECISIONS.md D26).

Usage (repository root, virtual environment active, raw data available):

    python scripts/run_label_stress.py --partition validation --quick     # minutes
    python scripts/run_label_stress.py --partition validation
    python scripts/run_label_stress.py --partition test --confirm-committed   # once

Nothing is calibrated here: B, B_ipw_ess and the tuned detectors use their frozen
settings (configs/strategies.toml, configs/baselines.toml for D24,
configs/baselines_per_class.toml for D25), and the monitor is not told about the stress.
Streams, scenarios and label draws are those of D24/D25 (run_baselines._stream); each
stress is added after the label draw with a seed of its own (nadmon.label_stress):

    noise01, noise05, noise10   each released label flipped with probability 1/5/10%
    audit_half                  from window 11 the labelling probability halves
                                (alert-first: only records without an alert)

As in the D24 amendment, a detector runs once per labelling policy and the d5/d10 rows
shift its alarm times; B is computed for every label condition. D26 amendment: B and
B_ipw_ess run on all streams, the detectors on the first 50 streams of each scenario.

Outputs in results/label_stress/<partition>[_quick]/: run.json, stream_results.csv.gz,
summary.csv, parts/ (one file per scenario, for resuming).
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import sys
import time
from dataclasses import replace

import pandas as pd

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))

import run_baselines as rb  # noqa: E402
from nadmon import baselines as bl  # noqa: E402
from nadmon import evaluation as ev  # noqa: E402
from nadmon import experiment as ex  # noqa: E402
from nadmon import frozen  # noqa: E402
from nadmon import label_stress as ls  # noqa: E402
from nadmon import labels as lb  # noqa: E402
from nadmon import scenarios as sc  # noqa: E402
from nadmon import strategies as st  # noqa: E402
from nadmon.config import PROJECT_DIR  # noqa: E402
from nadmon.provenance import run_metadata  # noqa: E402

OUT_ROOT = PROJECT_DIR / "results" / "label_stress"
D24_CONFIG = PROJECT_DIR / "configs" / "baselines.toml"
D25_CONFIG = PROJECT_DIR / "configs" / "baselines_per_class.toml"
STRESSES = [f"noise{round(r * 100):02d}" for r in ls.NOISE_RATES] + ["audit_half"]
DETECTOR_STREAMS = 50  # D26 amendment: detectors on the first 50 streams per scenario
G = rb.G


def stressed(stress_no: int, y, p, mask, cond: ex.Condition, seed: int):
    """Released labels and labelled mask after the stress (seed of its own)."""
    name = STRESSES[stress_no]
    seed = seed + 7919 * (stress_no + 1)
    if name.startswith("noise"):
        return ls.flip_labels(y, mask, ls.NOISE_RATES[stress_no], seed), mask
    mode = "alert_first" if cond.mode == "alert_first" else "random"
    return y, ls.thin_labels(mask, p, G["settings"].window_size, seed, mode)


def detectors_under_stress(stress_no, y, p, idx, seed, stop) -> dict[str, dict]:
    """Per labelling policy: alarm data windows of the tuned D24 and D25 detectors."""
    W = G["settings"].window_size
    out = {}
    for pol, c in rb.policies(G["conditions"]).items():
        cond = G["conditions"][c]
        s_seed = seed + 1000 * (c + 1)
        mask = rb.policy_mask(idx, p, c, s_seed)
        y_obs, m = stressed(stress_no, y, p, mask, cond, s_seed)
        runs = {}
        for name, spec in bl.DETECTORS.items():
            v24 = G["d24"]["tuned"][(name, pol)]["value"]
            v25 = G["d25"]["tuned"][(name, pol)]["value"]
            runs[f"{name}_tuned"], _ = bl.error_stream_alarms(
                y_obs, p, m, 0, W, spec.make(v24), stop_when=stop
            )
            runs[f"{name}_perclass_tuned"], _ = bl.per_class_alarms(
                y_obs, p, m, 0, W, lambda spec=spec, v=v25: spec.make(v), stop
            )
        out[pol] = runs
    return out


def _stream(job: tuple[int, int]) -> list[dict]:
    j, k = job
    s, cal, pool = G["settings"], G["cal"], G["pool"]
    scen = G["scenarios"][j]
    harmful = scen.intended == "harmful"
    rng = ex._stream_rng(s, j, k, salt=3)  # the stream and seed of run_baselines._stream
    idx = sc.build_stream(scen, G["index"], rng, s.window_size, s.n_windows, s.onset)
    seed = int(rng.integers(0, 2**31 - 1))
    y, p = pool.y[idx], pool.p[idx]
    rule = ex._b_rule(cal, s, "f1_calibrated")
    stop = bl.decided(s.onset, harmful)
    score = ev.score_events
    rows = []
    for t, stress in enumerate(STRESSES):
        base = {"stress": stress, "scenario": scen.name, "harmful": harmful, "stream": k}
        with_detectors = G["detectors"] and k < G["detector_streams"]
        runs = detectors_under_stress(t, y, p, idx, seed, stop) if with_detectors else {}
        for c, cond in enumerate(G["conditions"]):
            cb = {**base, "condition": cond.name, "delay": cond.delay}
            s_seed = seed + 1000 * (c + 1)
            mask = rb.policy_mask(idx, p, c, s_seed)
            y_obs, m = stressed(t, y, p, mask, cond, s_seed)
            counts = lb.cohort_counts(y_obs, p, m, s.window_size)
            data, times = ex._alarms(st.b_monitor(ex._pool(counts, cond, cal, s), rule))
            rows.append({**cb, "method": "B", **score(data, times, s.onset, harmful)})
            pa, pn = ex._assumed_probabilities(cond)  # unchanged: the monitor is not told
            ess = lb.pool_cohorts(
                counts, lb.PoolingRule(cal.n_min, s.m_min, s.max_span), cond.delay,
                weights=(1 / pa, 1 / pn),
            )
            data, times = ex._alarms(st.b_monitor(ex._ipw(ess, cond), rule))
            rows.append({**cb, "method": "B_ipw_ess", **score(data, times, s.onset, harmful)})
            for method, data in runs.get(rb.policy_of(cond), {}).items():
                times = [w + cond.delay for w in data]
                rows.append({**cb, "method": method, **score(data, times, s.onset, harmful)})
    return rows


def run_grid(workers: int, parts_dir) -> pd.DataFrame:
    s = G["settings"]
    parts_dir.mkdir(parents=True, exist_ok=True)
    tables = []
    with mp.get_context("fork").Pool(workers) as pool:
        for j, scen in enumerate(G["scenarios"]):
            path = parts_dir / f"{j:02d}_{scen.name}.csv.gz"
            if path.is_file():
                print(f"   {scen.name}: already done", flush=True)
                tables.append(pd.read_csv(path))
                continue
            rows = []
            jobs = [(j, k) for k in range(s.n_streams)]
            for n, r in enumerate(pool.imap(_stream, jobs, chunksize=4), start=1):
                rows += r
                if n % 50 == 0:
                    print(f"   {scen.name}: {n}/{s.n_streams} streams", flush=True)
            table = pd.DataFrame(rows)
            table.to_csv(path, index=False, lineterminator="\n")
            tables.append(table)
    return pd.concat(tables, ignore_index=True)


def frozen_configs(partition: str, confirm: bool) -> tuple[dict, dict]:
    """The D24 and D25 detector settings; on test they must be committed and unchanged."""
    out = []
    for path in (D24_CONFIG, D25_CONFIG):
        if not path.is_file():
            raise SystemExit(f"{path} not found: run its validation first.")
        cfg = rb.read_config(path)
        if cfg["quick"]:
            raise SystemExit(f"{path.name} comes from a quick run.")
        if partition == "test":
            committed = frozen.committed_unchanged(path, PROJECT_DIR)
            if committed is False:
                raise SystemExit(f"{path.name} has uncommitted changes. Commit it first.")
            if committed is None and not confirm:
                raise SystemExit(f"Commit {path.name}, then run with --confirm-committed.")
        out.append(cfg)
    if partition == "test" and (OUT_ROOT / "test" / "run.json").is_file():
        raise SystemExit("A label-stress test run already exists: the test partition is used once.")
    return out[0], out[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--partition", choices=("validation", "test"), required=True)
    parser.add_argument("--quick", action="store_true", help="20 streams per scenario")
    parser.add_argument("--confirm-committed", action="store_true")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument(
        "--no-detectors", action="store_true", help="B and B_ipw_ess only (much faster)"
    )
    args = parser.parse_args()
    if args.quick and args.partition == "test":
        raise SystemExit("--quick is for validation only.")

    start = time.time()
    d24, d25 = frozen_configs(args.partition, args.confirm_committed)
    scfg = frozen.read_config(rb.STRATEGIES)
    cal = frozen.calibration_from_config(scfg)
    s = frozen.settings_from_config(scfg)
    if args.quick:
        s = replace(s, n_streams=20)
    out = OUT_ROOT / (args.partition + ("_quick" if args.quick else ""))
    out.mkdir(parents=True, exist_ok=True)

    G.update(settings=s, cal=cal, conditions=ex.label_conditions(s), d24=d24, d25=d25,
             detectors=not args.no_detectors, detector_streams=DETECTOR_STREAMS)
    print(f"1. Loading the {args.partition} partition ...", flush=True)
    part, _ = rb.load(args.partition)
    if args.partition == "validation":
        _, pool_idx = ex.split_validation(len(part.y), s.seed)
        part = part.subset(pool_idx)
    scenarios = rb.scenarios_for(part, cal)
    G.update(pool=part, scenarios=scenarios, index=sc.stratum_index(part.strata))
    print("   scenarios: " + ", ".join(x.name for x in scenarios))

    print(f"2. Grid: {len(STRESSES)} stresses x {len(scenarios)} scenarios x "
          f"{s.n_streams} streams ...", flush=True)
    results = run_grid(args.workers, out / "parts")
    results.to_csv(out / "stream_results.csv.gz", index=False, lineterminator="\n")
    res = results.rename(columns={"method": "strategy"})
    summary = ev.summarise(res, ["stress", "scenario", "condition", "strategy"])
    summary.to_csv(out / "summary.csv", index=False, lineterminator="\n")

    info = {
        "partition": args.partition,
        "quick": args.quick,
        "detectors": not args.no_detectors,
        "detector_streams_per_scenario": DETECTOR_STREAMS,
        "stresses": STRESSES,
        "audit_drift_start_window": ls.AUDIT_DRIFT_START + 1,
        "streams_per_scenario": s.n_streams,
        "minutes": round((time.time() - start) / 60, 1),
        **run_metadata(),
    }
    (out / "run.json").write_text(json.dumps(info, indent=2, default=str) + "\n", encoding="utf-8")
    rand = res[~res["condition"].str.contains("alert_first")]
    overview = ev.summarise(rand[rand["strategy"].isin(["B", "B_ipw_ess"])],
                               ["stress", "strategy", "scenario"])
    cols = ["stress", "strategy", "scenario", "event_recall", "false_alert_rate"]
    print(overview[cols].round(3).to_string(index=False))
    print(f"\nDone in {info['minutes']} minutes. Outputs in {out}")


if __name__ == "__main__":
    main()
