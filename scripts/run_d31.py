"""Ablation, window size and a third model family (RESEARCH_DECISIONS.md D31 a, c, d).

Usage (repository root, virtual environment active, raw data and predictions available):

    python scripts/run_d31.py mlp-config                    # after train_model.py --model mlp
    python scripts/run_d31.py grid --set ablation --partition validation [--quick]
    python scripts/run_d31.py grid --set ablation --partition test --confirm-committed
    (sets: ablation, w2500, w10000, mlp)
    python scripts/run_d31.py mlp-natural --confirm-committed   # real February test windows

Sets:
    ablation  B_ipw_ess and five versions with one component removed (window 5,000, the
              random forest): plain F1, no evidence rule (n_min = m_min = 1, no pooling),
              no Kish ESS (= B_ipw), one degraded cohort (k = 1), no insufficient-evidence
              outcome (every cohort judged)
    w2500, w10000  B, B_ipw_ess, PR_per_class, AV_ipw with windows of 2,500 / 10,000
    mlp       the same four monitors for the multilayer perceptron (models/feb_mlp.joblib),
              with its own validation reference in configs/d31_mlp.toml

Streams are built as in D24 (same seeds; with the random forest and 5,000-record windows
they are the D24 streams, so B_ipw_ess reproduces its D24 results). B variants use each
condition's own label draw, as D24; PR_per_class and AV_ipw the per-policy draw with delay
as a shift, as D28 and D29. Outputs in results/ablation/, results/window_size/<set>/ and
results/mlp/.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import sys
import time
import tomllib
from dataclasses import replace
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_baselines as rb  # noqa: E402
import run_pr_baseline as rpb  # noqa: E402
from nadmon import anytime_valid as av  # noqa: E402
from nadmon import baselines as bl  # noqa: E402
from nadmon import evaluation as ev  # noqa: E402
from nadmon import experiment as ex  # noqa: E402
from nadmon import february, frozen  # noqa: E402
from nadmon import labels as lb  # noqa: E402
from nadmon import scenarios as sc  # noqa: E402
from nadmon import sequential_risk as sr  # noqa: E402
from nadmon import strategies as st  # noqa: E402
from nadmon.config import PROJECT_DIR, load_paths  # noqa: E402
from nadmon.provenance import run_metadata  # noqa: E402

RESULTS = PROJECT_DIR / "results"
MLP_CONFIG = PROJECT_DIR / "configs" / "d31_mlp.toml"
MLP_RUN = RESULTS / "runs" / "feb_mlp"
SETS = {
    "ablation": {"out": RESULTS / "ablation", "window": 5000, "model": "rf", "kind": "ablation"},
    "w2500": {"out": RESULTS / "window_size" / "w2500", "window": 2500, "model": "rf",
              "kind": "core"},
    "w10000": {"out": RESULTS / "window_size" / "w10000", "window": 10000, "model": "rf",
               "kind": "core"},
    "mlp": {"out": RESULTS / "mlp", "window": 5000, "model": "mlp", "kind": "core"},
}
G: dict = {}


# ----------------------------------------------------------------------------
# Monitors
# ----------------------------------------------------------------------------


def b_variants(counts: pd.DataFrame, cond: ex.Condition, cal: ex.Calibration, s,
               kind: str) -> dict[str, tuple[pd.DataFrame, st.BRule]]:
    """Cohorts and rule of every B version of the set for one label draw."""
    rule = lb.PoolingRule(cal.n_min, s.m_min, s.max_span)
    pa, pn = ex._assumed_probabilities(cond)
    w = (1 / pa, 1 / pn)
    full = ex._ipw(lb.pool_cohorts(counts, rule, cond.delay, weights=w), cond)
    r = ex._b_rule(cal, s, "f1_calibrated")
    if kind == "core":
        return {"B": (lb.pool_cohorts(counts, rule, cond.delay), r), "B_ipw_ess": (full, r)}
    no_evidence = lb.pool_cohorts(counts, lb.PoolingRule(1, 1, 1), cond.delay, weights=w)
    return {
        "B_ipw_ess": (full, r),
        "abl_plain_f1": (full, ex._b_rule(cal, s, "f1")),
        "abl_no_evidence": (ex._ipw(no_evidence, cond), r),
        "abl_no_ess": (ex._ipw(lb.pool_cohorts(counts, rule, cond.delay), cond), r),
        "abl_k1": (full, replace(r, consecutive=1)),
        "abl_no_insufficient": (full.assign(eligible=True), r),
    }


def sequential(y, p, mask_of, thr, W, stop) -> dict[str, dict[str, list[int]]]:
    """PR_per_class (D28) and AV_ipw (D29) per labelling policy, delay 0."""
    out = {}
    for pol, mask in mask_of.items():
        q, q_min = av.labelling_probabilities(p, pol, lb.P_ALERT, lb.P_NORMAL)
        out[pol] = {"PR_per_class": sr.pr_alarms(y, p, mask, W, "per_class", thr, stop),
                    "AV_ipw": av.av_alarms(y, p, mask, q, q_min, W, thr, stop_when=stop)}
    return out


def _mask(n: int, p: np.ndarray, cond: ex.Condition, seed: int) -> np.ndarray:
    return lb.label_mask(n, cond.availability, seed=seed, mode=cond.mode, y_pred=p,
                         p_alert=cond.p_alert, p_normal=cond.p_normal)


def _stream(job: tuple[int, int]) -> list[dict]:
    j, k = job
    s, cal, pool, kind = G["settings"], G["cal"], G["pool"], G["kind"]
    scen = G["scenarios"][j]
    harmful = scen.intended == "harmful"
    rng = ex._stream_rng(s, j, k, salt=3)  # the D24 stream seeds
    idx = sc.build_stream(scen, G["index"], rng, s.window_size, s.n_windows, s.onset)
    seed = int(rng.integers(0, 2**31 - 1))
    y, p = pool.y[idx], pool.p[idx]
    base = {"scenario": scen.name, "harmful": harmful, "stream": k}
    conds = G["conditions"]
    seq = {}
    if kind == "core":
        masks = {pol: _mask(len(idx), p, conds[c], seed + 1000 * (c + 1))
                 for pol, c in rb.policies(conds).items()}
        seq = sequential(y, p, masks, G["thr"], s.window_size, bl.decided(s.onset, harmful))
    rows = []
    for c, cond in enumerate(conds):
        cb = {**base, "condition": cond.name, "delay": cond.delay}
        counts = lb.cohort_counts(y, p, _mask(len(idx), p, cond, seed + 1000 * (c + 1)),
                                  s.window_size)
        for name, (cohorts, rule) in b_variants(counts, cond, cal, s, kind).items():
            data, times = ex._alarms(st.b_monitor(cohorts, rule))
            rows.append({**cb, "method": name, **ev.score_events(data, times, s.onset, harmful)})
        for name, data in seq.get(rb.policy_of(cond), {}).items():
            times = [w + cond.delay for w in data]
            rows.append({**cb, "method": name, **ev.score_events(data, times, s.onset, harmful)})
    return rows


# ----------------------------------------------------------------------------
# Data
# ----------------------------------------------------------------------------


def mlp_partition(partition: str) -> ex.Partition:
    """February partition with the MLP's predictions (validation from its saved file)."""
    X, y, category = february.load_frames(load_paths(), partition)
    if partition == "validation":
        pred = pd.read_csv(MLP_RUN / "validation_predictions.csv")
        if len(pred) != len(y) or (pred["TrueLabel"].to_numpy() != y).any():
            raise SystemExit("feb_mlp validation predictions do not line up with the data.")
        p = pred["Prediction"].to_numpy(dtype=int)
    else:
        model = joblib.load(load_paths().models_dir / "feb_mlp.joblib")
        p = model.predict(X).astype(int)
    part = february.partition(X, y, category, p)
    part.features = None
    return part


def read_mlp_config(confirm: bool, test: bool) -> dict:
    if not MLP_CONFIG.is_file():
        raise SystemExit(f"{MLP_CONFIG} not found: run the mlp-config step first.")
    if test:
        committed = frozen.committed_unchanged(MLP_CONFIG, PROJECT_DIR)
        if committed is False or (committed is None and not confirm):
            raise SystemExit(f"Commit {MLP_CONFIG.name} before any test run.")
    return tomllib.loads(MLP_CONFIG.read_text(encoding="utf-8"))


def mlp_calibration(cfg: dict) -> ex.Calibration:
    r = cfg["reference"]
    return ex.Calibration(pi0=r["pi0"], recall=r["recall"], n_min=int(r["n_min"]),
                          reference_f1_calibrated=r["f1_calibrated"],
                          reference_f1=r["f1"])


def write_mlp_config() -> None:
    part = mlp_partition("validation")
    cal = ex.base_calibration(part)
    thr = rpb.thresholds_from(part.y, part.p)
    lines = ["# D31(d): reference of the MLP on the February validation partition and the",
             "# D28/D29 thresholds derived from it. Written by scripts/run_d31.py mlp-config.",
             "", "[reference]",
             f"pi0 = {cal.pi0!r}", f"recall = {cal.recall!r}", f"n_min = {cal.n_min}",
             f"f1_calibrated = {cal.reference_f1_calibrated!r}",
             f"f1 = {cal.reference_f1!r}", "", "[thresholds]"]
    lines += [f"{k} = {float(v)!r}" for k, v in thr.items()]
    MLP_CONFIG.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"MLP: recall {cal.recall:.4f}  n_min {cal.n_min}  calibrated F1 "
          f"{cal.reference_f1_calibrated:.4f}  thresholds miss {thr['miss']:.4f} "
          f"fp {thr['fp']:.4f}. Written to {MLP_CONFIG}; commit it before any test run.")


# ----------------------------------------------------------------------------
# Runs
# ----------------------------------------------------------------------------


def run_grid(args) -> None:
    spec = SETS[args.set]
    test = args.partition == "test"
    out = spec["out"] / (args.partition + ("_quick" if args.quick else ""))
    if test and (out / "run.json").is_file():
        raise SystemExit(f"A D31 {args.set} test run already exists: test is used once.")
    start = time.time()
    scfg = frozen.read_config(rb.STRATEGIES)
    s = replace(frozen.settings_from_config(scfg), window_size=spec["window"])
    if args.quick:
        s = replace(s, n_streams=20)
    if spec["model"] == "mlp":
        mcfg = read_mlp_config(args.confirm_committed, test)
        cal, thr = mlp_calibration(mcfg), mcfg["thresholds"]
        cfg_hash = frozen.config_hash(MLP_CONFIG)
    else:
        cal = frozen.calibration_from_config(scfg)
        thr = rpb.read_thresholds(args.confirm_committed, test)["unsw"]
        cfg_hash = frozen.config_hash(rpb.CONFIG)
    print(f"1. Loading the {args.partition} partition ({spec['model']}) ...", flush=True)
    part = mlp_partition(args.partition) if spec["model"] == "mlp" else rb.load(args.partition)[0]
    if args.partition == "validation":
        _, pool_idx = ex.split_validation(len(part.y), s.seed)
        part = part.subset(pool_idx)
    scenarios = rb.scenarios_for(part, cal)
    G.update(settings=s, cal=cal, thr=thr, pool=part, kind=spec["kind"],
             conditions=ex.label_conditions(s), scenarios=scenarios,
             index=sc.stratum_index(part.strata))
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
    info = {"set": args.set, "partition": args.partition, "quick": args.quick,
            "window_size": s.window_size, "model": spec["model"], "thresholds": thr,
            "calibration": {"pi0": cal.pi0, "recall": cal.recall, "n_min": cal.n_min},
            "config_sha256": cfg_hash, "streams_per_scenario": s.n_streams,
            "minutes": round((time.time() - start) / 60, 1), **run_metadata()}
    (out / "run.json").write_text(json.dumps(info, indent=2, default=str) + "\n",
                                  encoding="utf-8")
    print(f"Done in {info['minutes']} minutes. Outputs in {out}")


def run_mlp_natural(args) -> None:
    """Real February test windows in time order, one label draw per condition (as D24)."""
    out = SETS["mlp"]["out"]
    if (out / "natural.csv").is_file():
        raise SystemExit("The D31 MLP real-window run already exists: it is run once.")
    mcfg = read_mlp_config(args.confirm_committed, test=True)
    cal, thr = mlp_calibration(mcfg), mcfg["thresholds"]
    s = frozen.settings_from_config(frozen.read_config(rb.STRATEGIES))
    conds = ex.label_conditions(s)
    part = mlp_partition("test")
    W = s.window_size
    n = len(part.y) // W
    y, p = part.y[: n * W], part.p[: n * W]
    seq = sequential(y, p, {pol: _mask(n * W, p, conds[c], s.seed + 1000 * (c + 1))
                            for pol, c in rb.policies(conds).items()}, thr, W, None)
    rows = []
    for c, cond in enumerate(conds):
        counts = lb.cohort_counts(y, p, _mask(n * W, p, cond, s.seed + 1000 * (c + 1)), W)
        alarms = {name: [int(x) for x in ex._alarms(st.b_monitor(co, r))[0]]
                  for name, (co, r) in b_variants(counts, cond, cal, s, "core").items()}
        alarms.update(seq[rb.policy_of(cond)])
        for name, data in alarms.items():
            rows.append({"method": name, "condition": cond.name, "windows": n,
                         "alarms": len(data),
                         "alarm_windows": " ".join(str(w + 1) for w in data)})
    truth = st.cohort_metric(lb.cohort_counts(y, p, np.ones(len(y), bool), W),
                             "f1_calibrated", cal.pi0)
    flagged = [int(w) + 1 for w in np.flatnonzero(truth <= cal.reference_f1_calibrated - s.drop)]
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out / "natural.csv", index=False, lineterminator="\n")
    (out / "natural.json").write_text(json.dumps(
        {"flagged_windows_full_labels": flagged, "windows": n, **run_metadata()},
        indent=2, default=str) + "\n", encoding="utf-8")
    print(f"Windows with calibrated F1 >= 0.05 below the MLP reference: {flagged}")


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="step", required=True)
    sub.add_parser("mlp-config")
    g = sub.add_parser("grid")
    g.add_argument("--set", choices=sorted(SETS), required=True)
    g.add_argument("--partition", choices=("validation", "test"), required=True)
    g.add_argument("--quick", action="store_true")
    g.add_argument("--workers", type=int, default=2)
    g.add_argument("--confirm-committed", action="store_true")
    m = sub.add_parser("mlp-natural")
    m.add_argument("--confirm-committed", action="store_true")
    args = parser.parse_args()
    if args.step == "mlp-config":
        write_mlp_config()
    elif args.step == "grid":
        if args.quick and args.partition == "test":
            raise SystemExit("--quick is for validation only.")
        run_grid(args)
    else:
        run_mlp_natural(args)


if __name__ == "__main__":
    main()
