"""Podkopaev-Ramdas sequential harmful-shift test as a baseline (RESEARCH_DECISIONS.md D28).

Usage (repository root, virtual environment active, raw data and predictions available):

    python scripts/run_pr_baseline.py thresholds             # writes configs/pr_baseline.toml
    python scripts/run_pr_baseline.py grid --partition validation [--quick]
    python scripts/run_pr_baseline.py grid --partition test   # once, after committing the config
    python scripts/run_pr_baseline.py real                    # once: UNSW test windows,
                                                              # CIC Friday, LUFlow test

Nothing is tuned. Each threshold is U_S + eps_tol: an upper confidence bound on the
reference risk from the labelled reference partition plus the tolerance that matches the
monitor's margin (calibrated F1 0.05 below the reference), for two forms:

    PR_error       0-1 loss on every labelled record (delta 0.05)
    PR_per_class   miss rate of labelled attacks and false-positive rate of labelled
                   normal records, delta 0.05 split equally; an alarm on either counts

Streams, scenarios, label draws and release times are those of D24 (run_baselines.py,
run_baselines_cic.py, run_luflow.py); delay is a shift of the alarm times. Outputs in
results/pr_baseline/: <partition>/stream_results.csv.gz and summary.csv for the grid;
natural.csv, cic2_<model>/table.csv and luflow_<model>/table.csv for real traffic.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import sys
import time
import tomllib
from dataclasses import replace

import numpy as np
import pandas as pd

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))

import run_baselines as rb  # noqa: E402
import run_baselines_cic as rbc  # noqa: E402
import run_luflow as rl  # noqa: E402
from nadmon import baselines as bl  # noqa: E402
from nadmon import evaluation as ev  # noqa: E402
from nadmon import experiment as ex  # noqa: E402
from nadmon import frozen  # noqa: E402
from nadmon import label_bias as lbs  # noqa: E402
from nadmon import labels as lb  # noqa: E402
from nadmon import natural_bias as nb  # noqa: E402
from nadmon import scenarios as sc  # noqa: E402
from nadmon import sequential_risk as sr  # noqa: E402
from nadmon.config import PROJECT_DIR  # noqa: E402
from nadmon.provenance import run_metadata  # noqa: E402

CONFIG = PROJECT_DIR / "configs" / "pr_baseline.toml"
OUT = PROJECT_DIR / "results" / "pr_baseline"
FORMS = {"PR_error": "error", "PR_per_class": "per_class"}
MARGIN = 0.05
G = rb.G


def thresholds_from(y: np.ndarray, p: np.ndarray) -> dict[str, float]:
    """U_S + eps_tol for each risk, from labelled reference records (D28)."""
    y, p = np.asarray(y, dtype=int), np.asarray(p, dtype=int)
    recall0 = float(((y == 1) & (p == 1)).sum() / (y == 1).sum())
    fpr0 = float(((y == 0) & (p == 1)).sum() / (y == 0).sum())
    pi0 = float(y.mean())
    tol = sr.tolerances(pi0, recall0, fpr0, MARGIN)
    ub = sr.reference_bounds(y, p, sr.DELTA / 2, sr.DELTA / 4)
    out = {k: ub[k] + tol[k] for k in ("err", "miss", "fp")}
    out.update({f"tol_{k}": v for k, v in tol.items()})
    out.update({f"ub_{k}": v for k, v in ub.items()})
    out.update(recall0=recall0, fpr0=fpr0, pi0=pi0)
    return out


def write_thresholds() -> None:
    values = {}
    val, _ = rb.load("validation")
    values["unsw"] = thresholds_from(val.y, val.p)
    for model in ("rf", "hgb"):
        v = rbc.load(rbc.RESULTS / "runs" / f"cic2_{model}", "validation")
        values[f"cic2_{model}"] = thresholds_from(v["TrueLabel"], v["Prediction"])
        v = rl.validation(model)
        values[f"luflow_{model}"] = thresholds_from(v["TrueLabel"], v["Prediction"])
    lines = ["# D28 thresholds U_S + eps_tol, derived from each labelled reference partition.",
             "# Written by scripts/run_pr_baseline.py thresholds. Nothing is tuned.",
             f"delta = {sr.DELTA}", f"margin = {MARGIN}", ""]
    for name, vals in values.items():
        lines.append(f"[{name}]")
        lines += [f"{k} = {float(v)!r}" for k, v in vals.items()]
        lines.append("")
    CONFIG.write_text("\n".join(lines), encoding="utf-8")
    for name, vals in values.items():
        print(f"{name}: err {vals['err']:.4f}  miss {vals['miss']:.4f}  fp {vals['fp']:.4f}")
    print(f"Written to {CONFIG}. Commit it before any test run.")


def read_thresholds(confirm: bool, test: bool) -> dict:
    if not CONFIG.is_file():
        raise SystemExit(f"{CONFIG} not found: run the thresholds step first.")
    if test:
        committed = frozen.committed_unchanged(CONFIG, PROJECT_DIR)
        if committed is False:
            raise SystemExit(f"{CONFIG.name} has uncommitted changes. Commit it first.")
        if committed is None and not confirm:
            raise SystemExit(f"Commit {CONFIG.name}, then run with --confirm-committed.")
    return tomllib.loads(CONFIG.read_text(encoding="utf-8"))


def pr_runs(y, p, mask_of, n_policies, thr, W, stop) -> dict[str, dict[str, list[int]]]:
    """Per labelling policy: alarm data windows of both forms (delay 0)."""
    out = {}
    for pol, mask in mask_of.items():
        out[pol] = {name: sr.pr_alarms(y, p, mask, W, form, thr, stop)
                    for name, form in FORMS.items()}
    return out


# ----------------------------------------------------------------------------
# Controlled grid
# ----------------------------------------------------------------------------


def _stream(job: tuple[int, int]) -> list[dict]:
    j, k = job
    s, pool = G["settings"], G["pool"]
    scen = G["scenarios"][j]
    harmful = scen.intended == "harmful"
    rng = ex._stream_rng(s, j, k, salt=3)  # the stream and seed of run_baselines._stream
    idx = sc.build_stream(scen, G["index"], rng, s.window_size, s.n_windows, s.onset)
    seed = int(rng.integers(0, 2**31 - 1))
    y, p = pool.y[idx], pool.p[idx]
    masks = {pol: rb.policy_mask(idx, p, c, seed + 1000 * (c + 1))
             for pol, c in rb.policies(G["conditions"]).items()}
    runs = G.get("runs_fn", pr_runs)(y, p, masks, len(masks), G["thr"], s.window_size,
                                      bl.decided(s.onset, harmful))
    rows = []
    for cond in G["conditions"]:
        for method, data in runs[rb.policy_of(cond)].items():
            times = [w + cond.delay for w in data]
            rows.append({"scenario": scen.name, "harmful": harmful, "stream": k,
                         "condition": cond.name, "delay": cond.delay, "method": method,
                         **ev.score_events(data, times, s.onset, harmful)})
    return rows


def run_grid(args, runs_fn=pr_runs, out_root=OUT, design="D28") -> None:
    """Controlled grid for the monitor(s) computed by ``runs_fn`` (D28; reused by D29)."""
    test = args.partition == "test"
    cfg_thr = read_thresholds(args.confirm_committed, test)
    out = out_root / (args.partition + ("_quick" if args.quick else ""))
    if test and (out / "run.json").is_file():
        raise SystemExit(f"A {design} grid test run already exists: test is used once.")
    start = time.time()
    scfg = frozen.read_config(rb.STRATEGIES)
    cal = frozen.calibration_from_config(scfg)
    s = frozen.settings_from_config(scfg)
    if args.quick:
        s = replace(s, n_streams=20)
    G.update(settings=s, cal=cal, conditions=ex.label_conditions(s), thr=cfg_thr["unsw"],
             runs_fn=runs_fn)
    print(f"1. Loading the {args.partition} partition ...", flush=True)
    part, _ = rb.load(args.partition)
    if args.partition == "validation":
        _, pool_idx = ex.split_validation(len(part.y), s.seed)
        part = part.subset(pool_idx)
    scenarios = rb.scenarios_for(part, cal)
    G.update(pool=part, scenarios=scenarios, index=sc.stratum_index(part.strata))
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
    info = {"partition": args.partition, "quick": args.quick, "thresholds": cfg_thr["unsw"],
            "config_sha256": frozen.config_hash(CONFIG), "streams_per_scenario": s.n_streams,
            "minutes": round((time.time() - start) / 60, 1), **run_metadata()}
    (out / "run.json").write_text(json.dumps(info, indent=2, default=str) + "\n",
                                  encoding="utf-8")
    print(f"Done in {info['minutes']} minutes. Outputs in {out}")


# ----------------------------------------------------------------------------
# Real traffic
# ----------------------------------------------------------------------------


def natural_unsw(thr: dict, s, conditions, runs_fn=pr_runs) -> pd.DataFrame:
    """UNSW-NB15 test windows in time order, label seeds as in run_baselines.run_natural."""
    part, _ = rb.load("test")
    W = s.window_size
    n = len(part.y) // W
    y, p = part.y[: n * W], part.p[: n * W]
    G["conditions"] = conditions
    idx = np.arange(n * W)
    masks = {pol: rb.policy_mask(idx, p, c, s.seed + 1000 * (c + 1))
             for pol, c in rb.policies(conditions).items()}
    runs = runs_fn(y, p, masks, len(masks), thr, W, None)
    rows = []
    for cond in conditions:
        for method, data in runs[rb.policy_of(cond)].items():
            rows.append({"method": method, "condition": cond.name, "windows": n,
                         "alarms": len(data),
                         "alarm_windows": " ".join(str(w + 1) for w in data)})
    return pd.DataFrame(rows)


def stream_draws(val: pd.DataFrame, mon: pd.DataFrame, thr: dict, s, cfg, draws: int,
                 conditions, runs_fn=pr_runs) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One monitored stream (CIC Friday or LUFlow test), draws as run_baselines_cic.monitor;
    returns the per-draw rows and the table in the format of run_baselines_cic."""
    yv = val["TrueLabel"].to_numpy(dtype=int)
    cal = lbs.model_reference(frozen.calibration_from_config(cfg), yv,
                              val["Prediction"].to_numpy(dtype=int))
    cal = replace(cal, pi0=float(yv.mean()))
    W = s.window_size
    n = len(mon) // W
    y = mon["TrueLabel"].to_numpy(dtype=int)[: n * W]
    p = mon["Prediction"].to_numpy(dtype=int)[: n * W]
    truth = nb.window_truth(y, p, W, cal)
    full = lb.cohort_counts(y, p, np.ones(len(y), dtype=bool), W)
    first_of = {}
    for c, cond in enumerate(conditions):
        if cond.mode == "alert_first" or cond.delay == 0:
            first_of.setdefault(rb.policy_of(cond), c)
    rows = []
    for d in range(draws):
        masks = {}
        for pol, c in first_of.items():
            cond = conditions[c]
            masks[pol] = lb.label_mask(len(y), cond.availability,
                                       seed=s.seed + 1000 * (c + 1) + d, mode=cond.mode,
                                       y_pred=p, p_alert=cond.p_alert,
                                       p_normal=cond.p_normal)
        runs = runs_fn(y, p, masks, len(masks), thr, W, None)
        for cond in conditions:
            for method, windows in runs[rb.policy_of(cond)].items():
                alarms = rbc.one_window_alarms(windows, cond.delay)
                verdicts = nb.judge_alarms(alarms, full, cal)
                rows.append({"condition": cond.name, "method": method, "draw": d,
                             **nb.score(alarms, verdicts, truth)})
    draws_table = pd.DataFrame(rows)
    table = (
        draws_table.assign(
            detection_rate=draws_table["events_detected"] / draws_table["events"].clip(lower=1),
            any_false_alarm=draws_table["false_alarms"] > 0,
        )
        .groupby(["condition", "method"], sort=False)
        .agg(
            detection_rate=("detection_rate", "mean"),
            any_false_alarm=("any_false_alarm", "mean"),
            median_delay=("median_delay", "median"),
            mean_false_alarms=("false_alarms", "mean"),
        )
        .reset_index()
    )
    table["events"] = len(truth.events)
    return draws_table, table


def save(name: str, draws_table: pd.DataFrame, table: pd.DataFrame, out_root=OUT) -> None:
    (out_root / name).mkdir(parents=True, exist_ok=True)
    draws_table.to_csv(out_root / name / "draws.csv.gz", index=False, lineterminator="\n")
    table.to_csv(out_root / name / "table.csv", index=False, lineterminator="\n")


def run_real(args, runs_fn=pr_runs, out_root=OUT, design="D28") -> None:
    """Real traffic for the monitor(s) computed by ``runs_fn`` (D28; reused by D29)."""
    cfg_thr = read_thresholds(args.confirm_committed, test=True)
    if (out_root / "real.json").is_file():
        raise SystemExit(f"A {design} real-traffic run already exists: it is run once.")
    start = time.time()
    scfg = frozen.read_config(rb.STRATEGIES)
    s = frozen.settings_from_config(scfg)
    conditions = ex.label_conditions(s)
    out_root.mkdir(parents=True, exist_ok=True)
    print("1. UNSW-NB15 test windows ...", flush=True)
    natural_unsw(cfg_thr["unsw"], s, conditions, runs_fn).to_csv(
        out_root / "natural.csv", index=False, lineterminator="\n")
    for model in ("rf", "hgb"):
        print(f"2. CIC-IDS-2017 Friday, cic2_{model} ...", flush=True)
        run_dir = rbc.RESULTS / "runs" / f"cic2_{model}"
        save(f"cic2_{model}", *stream_draws(
            rbc.load(run_dir, "validation"), rbc.load(run_dir, "monitor"),
            cfg_thr[f"cic2_{model}"], s, scfg, args.draws, conditions, runs_fn), out_root)
        print(f"3. LUFlow test period, luflow_{model} ...", flush=True)
        save(f"luflow_{model}", *stream_draws(
            rl.validation(model)[rbc.COLUMNS], rl.test_windows(model),
            cfg_thr[f"luflow_{model}"], s, scfg, args.draws, conditions, runs_fn), out_root)
    info = {"draws": args.draws, "config_sha256": frozen.config_hash(CONFIG),
            "minutes": round((time.time() - start) / 60, 1), **run_metadata()}
    (out_root / "real.json").write_text(json.dumps(info, indent=2, default=str) + "\n",
                                   encoding="utf-8")
    print(f"Done in {info['minutes']} minutes.")


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="step", required=True)
    sub.add_parser("thresholds")
    g = sub.add_parser("grid")
    g.add_argument("--partition", choices=("validation", "test"), required=True)
    g.add_argument("--quick", action="store_true")
    g.add_argument("--workers", type=int, default=2)
    g.add_argument("--confirm-committed", action="store_true")
    r = sub.add_parser("real")
    r.add_argument("--draws", type=int, default=50)
    r.add_argument("--confirm-committed", action="store_true")
    args = parser.parse_args()
    if args.step == "thresholds":
        write_thresholds()
    elif args.step == "grid":
        if args.quick and args.partition == "test":
            raise SystemExit("--quick is for validation only.")
        run_grid(args)
    else:
        run_real(args)


if __name__ == "__main__":
    main()
