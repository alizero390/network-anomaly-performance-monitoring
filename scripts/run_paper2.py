"""Paper 2: monitors with estimated labelling probabilities (RESEARCH_DECISIONS.md D35).

Usage (repository root, virtual environment active, raw data and predictions available):

    python scripts/run_paper2.py --partition validation --quick     # 20 streams, a check
    python scripts/run_paper2.py --partition validation             # full validation run
    python scripts/run_paper2.py --partition test --confirm-committed   # once, later

    add --design D36 for the revised design (configs/paper2_d36.toml, results/paper2_d36/)
    or --design D38 for the follow-up (configs/paper2_d38.toml, results/paper2_d38/)
    or --design D39 for the comparison with published methods (results/paper2_d39/)

Streams are the D24-D30 streams of the controlled UNSW-NB15 grid (feb_rf; same
scenarios, seeds and records). In each stream every labelling process L1-L5 draws its
labels, and the monitors M0 (true probabilities), M1 (unweighted), M2 (counted rates),
M3 (logistic regression) and M4 (M3 with margin Gamma) run with AV_ipw's alarm rule and
the thresholds of configs/pr_baseline.toml. The labelling history used by M2 and M3 is
``history_windows`` windows sampled once from the reference half of the validation
partition (never the test partition), labelled by each process with its own seed.
Nothing is tuned; settings in configs/paper2.toml. Outputs in results/paper2/<partition>/:
stream_results.csv.gz, summary.csv, gamma.csv.gz and run.json.
"""

from __future__ import annotations

import os

# one thread per worker: the workers already use the cores (set before numpy/sklearn load)
os.environ.setdefault("OMP_NUM_THREADS", "1")

import argparse  # noqa: E402
import json  # noqa: E402
import multiprocessing as mp  # noqa: E402
import sys  # noqa: E402
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_baselines as rb  # noqa: E402
import run_pr_baseline as rpb  # noqa: E402
from nadmon import baselines as bl  # noqa: E402
from nadmon import evaluation as ev  # noqa: E402
from nadmon import experiment as ex  # noqa: E402
from nadmon import frozen  # noqa: E402
from nadmon import paper2 as p2  # noqa: E402
from nadmon import scenarios as sc  # noqa: E402
from nadmon.config import PROJECT_DIR  # noqa: E402
from nadmon.provenance import run_metadata  # noqa: E402

CONFIGS = {"D35": PROJECT_DIR / "configs" / "paper2.toml",
           "D36": PROJECT_DIR / "configs" / "paper2_d36.toml",
           "D38": PROJECT_DIR / "configs" / "paper2_d38.toml",
           "D39": PROJECT_DIR / "configs" / "paper2_d39.toml"}
OUTS = {"D35": PROJECT_DIR / "results" / "paper2",
        "D36": PROJECT_DIR / "results" / "paper2_d36",
        "D38": PROJECT_DIR / "results" / "paper2_d38",
        "D39": PROJECT_DIR / "results" / "paper2_d39"}
G: dict = {}


def history(s_grid, n_windows: int, window_size: int):
    """Labelling history: whole windows sampled once (fixed seed) from the reference half
    of the validation partition."""
    val, score = rb.load("validation")
    ref_idx, _ = ex.split_validation(len(val.y), s_grid.seed)
    rng = np.random.default_rng(np.random.SeedSequence([s_grid.seed, 35]))
    pick = rng.choice(ref_idx, size=n_windows * window_size, replace=False)
    return val.y[pick], val.p[pick], np.asarray(score)[pick]


def _init(shared: dict) -> None:
    """Worker start: copy the shared inputs (needed on Windows, which has no fork)."""
    G.update(shared)


def _stream(job: tuple[int, int]) -> tuple[list[dict], list[dict]]:
    j, k = job
    s, pool, p2s = G["settings"], G["pool"], G["p2"]
    scen = G["scenarios"][j]
    harmful = scen.intended == "harmful"
    rng = ex._stream_rng(s, j, k, salt=3)  # the streams of run_baselines, D28 and D30
    idx = sc.build_stream(scen, G["index"], rng, s.window_size, s.n_windows, s.onset)
    seed = int(rng.integers(0, 2**31 - 1))
    y, p, score = pool.y[idx], pool.p[idx], G["score"][idx]
    alarms, errors = p2.run_stream(y, p, score, G["history"], seed + 35000, G["thr"], p2s,
                                   stop_when=bl.decided(s.onset, harmful),
                                   b_inputs=(G["cal"], s))
    rows = []
    for (process, monitor), data in alarms.items():
        times = [w + p2s.delay for w in data]
        rows.append({"scenario": scen.name, "harmful": harmful, "stream": k,
                     "condition": process, "method": monitor,
                     **ev.score_events(data, times, s.onset, harmful)})
    for e in errors:
        e.update(scenario=scen.name, stream=k)
    return rows, errors


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--partition", choices=("validation", "test"), required=True)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--confirm-committed", action="store_true")
    parser.add_argument("--design", choices=("D35", "D36", "D38", "D39"), default="D35")
    args = parser.parse_args()
    CONFIG, OUT = CONFIGS[args.design], OUTS[args.design]
    test = args.partition == "test"
    if args.quick and test:
        raise SystemExit("--quick is for validation only.")
    if test:
        for cfg in (CONFIG, rpb.CONFIG):
            committed = frozen.committed_unchanged(cfg, PROJECT_DIR)
            if committed is False:
                raise SystemExit(f"{cfg.name} has uncommitted changes. Commit it first.")
            if committed is None and not args.confirm_committed:
                raise SystemExit(f"Commit {cfg.name}, then run with --confirm-committed.")
    thr = rpb.read_thresholds(args.confirm_committed, test)["unsw"]
    p2s, n_hist = p2.read_settings(CONFIG)
    out = OUT / (args.partition + ("_quick" if args.quick else ""))
    if test and (out / "run.json").is_file():
        raise SystemExit(f"A {args.design} test run already exists: the test partition is used once.")
    if p2s.design != args.design:
        raise SystemExit(f"{CONFIG.name} is for design {p2s.design}, not {args.design}.")
    start = time.time()
    scfg = frozen.read_config(rb.STRATEGIES)
    cal = frozen.calibration_from_config(scfg)
    s = frozen.settings_from_config(scfg)
    if s.window_size != p2s.window_size:
        raise SystemExit("window_size in configs/paper2.toml differs from the grid's.")
    if args.quick:
        s = replace(s, n_streams=20)
    print("1. Labelling history from the reference half of validation ...", flush=True)
    hist = history(s, n_hist, s.window_size)
    print(f"2. Loading the {args.partition} partition ...", flush=True)
    part, score = rb.load(args.partition)
    if args.partition == "validation":
        _, pool_idx = ex.split_validation(len(part.y), s.seed)
        part, score = part.subset(pool_idx), score[pool_idx]
    scenarios = rb.scenarios_for(part, cal)
    G.update(settings=s, p2=p2s, thr=thr, cal=cal, pool=part, score=np.asarray(score),
             scenarios=scenarios, index=sc.stratum_index(part.strata), history=hist)
    parts_dir = out / "parts"
    parts_dir.mkdir(parents=True, exist_ok=True)
    print(f"3. {len(scenarios)} scenarios x {s.n_streams} streams ...", flush=True)
    tables, gammas = [], []
    method = "fork" if "fork" in mp.get_all_start_methods() else "spawn"
    with mp.get_context(method).Pool(args.workers, initializer=_init, initargs=(G,)) as pool:
        for j, scen in enumerate(scenarios):
            path = parts_dir / f"{j:02d}_{scen.name}.csv.gz"
            gpath = parts_dir / f"{j:02d}_{scen.name}_gamma.csv.gz"
            if path.is_file() and gpath.is_file():
                tables.append(pd.read_csv(path))
                gammas.append(pd.read_csv(gpath))
                continue
            rows, errs = [], []
            for r, e in pool.imap(_stream, [(j, k) for k in range(s.n_streams)], chunksize=2):
                rows += r
                errs += e
            pd.DataFrame(rows).to_csv(path, index=False, lineterminator="\n")
            pd.DataFrame(errs).to_csv(gpath, index=False, lineterminator="\n")
            tables.append(pd.DataFrame(rows))
            gammas.append(pd.DataFrame(errs))
            print(f"   {scen.name} done ({(time.time() - start) / 60:.0f} min)", flush=True)
    results = pd.concat(tables, ignore_index=True)
    results.to_csv(out / "stream_results.csv.gz", index=False, lineterminator="\n")
    summary = ev.summarise(results.rename(columns={"method": "strategy"}),
                           ["scenario", "condition", "strategy"])
    summary.to_csv(out / "summary.csv", index=False, lineterminator="\n")
    gam = pd.concat(gammas, ignore_index=True)
    gam.to_csv(out / "gamma.csv.gz", index=False, lineterminator="\n")
    gam["covered"] = gam["true_gamma"] <= gam["gamma_hat"]
    aggs = dict(gamma_hat_median=("gamma_hat", "median"),
                true_gamma_median=("true_gamma", "median"), covered_share=("covered", "mean"))
    if "gamma_cum" in gam:
        gam["covered_cum"] = (gam["true_gamma"] <= gam["gamma_cum"]).astype(float).where(
            gam["gamma_cum"].notna())
        last = gam["first_window"] == gam["first_window"].max()
        gam["gamma_cum_last"] = gam["gamma_cum"].where(last)
        aggs.update(gamma_cum_median=("gamma_cum", "median"),
                    gamma_cum_last_median=("gamma_cum_last", "median"),
                    covered_cum_share=("covered_cum", "mean"))
    cover = gam.groupby(["process", "estimator"]).agg(**aggs).reset_index()
    cover.to_csv(out / "gamma_summary.csv", index=False, lineterminator="\n")
    info = {"partition": args.partition, "quick": args.quick, "decision": args.design,
            "settings": p2s.__dict__, "history_windows": n_hist, "thresholds": thr,
            "config_sha256": frozen.config_hash(CONFIG),
            "pr_config_sha256": frozen.config_hash(rpb.CONFIG),
            "streams_per_scenario": s.n_streams,
            "minutes": round((time.time() - start) / 60, 1), **run_metadata()}
    (out / "run.json").write_text(json.dumps(info, indent=2, default=str) + "\n",
                                  encoding="utf-8")
    print(f"Done in {info['minutes']} minutes. Outputs in {out}")


if __name__ == "__main__":
    main()
