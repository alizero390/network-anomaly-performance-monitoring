"""Published baselines against Strategy B (RESEARCH_DECISIONS.md D24).

Usage (repository root, virtual environment active, raw data available):

    python scripts/run_baselines.py --partition validation --quick   # minutes, first check
    python scripts/run_baselines.py --partition validation           # calibrate + full grid
    python scripts/run_baselines.py --partition test --confirm-committed   # one-time test run

Validation run: calibrates the tuned detector settings and the label-free thresholds on
100 stable (S0) validation streams per label condition (rule D10: at most 5% of stable
streams with an alarm), writes them to configs/baselines.toml, then runs every method on
the D14 grid (same scenarios, streams and label draws as Strategy B; B is recomputed on
every stream; scripts/check_baselines_reproduction.py compares it with the D14 code path),
and on the real validation
windows in time order.

Test run: reads configs/baselines.toml unchanged (it must be committed), refuses to run
twice, and runs the same grid on the test partition plus the real test windows.

Outputs in results/baselines/<partition>[_quick]/: run.json, stream_results.csv.gz,
summary.csv, overview.csv, natural.csv, parts/ (one file per scenario, for resuming).

--per-class (D25): each detector reads a miss stream and a false-positive stream instead
of one error stream; settings in configs/baselines_per_class.toml, outputs in
results/baselines_per_class/. B and the label-free methods are rerun unchanged, and the
validation run checks that their settings equal those of D24.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import time
import tomllib
from dataclasses import replace
from importlib.metadata import version

import joblib
import numpy as np
import pandas as pd

from nadmon import baselines as bl
from nadmon import evaluation as ev
from nadmon import experiment as ex
from nadmon import february, frozen
from nadmon import labels as lb
from nadmon import scenarios as sc
from nadmon import strategies as st
from nadmon.config import PROJECT_DIR, load_paths
from nadmon.provenance import run_metadata

RESULTS = PROJECT_DIR / "results"
STRATEGIES = PROJECT_DIR / "configs" / "strategies.toml"
CONFIG = PROJECT_DIR / "configs" / "baselines.toml"
OUT_ROOT = RESULTS / "baselines"
# D25: the same run with each detector on per-class error streams (--per-class).
PER_CLASS_CONFIG = PROJECT_DIR / "configs" / "baselines_per_class.toml"
PER_CLASS_OUT = RESULTS / "baselines_per_class"
LABEL_FREE = ("CBPE", "ATC", "OutputKS")
B_VARIANTS = ("B", "B_ipw_ess")

# Filled in the parent before the worker processes fork (shared, read-only).
G: dict = {}


# ----------------------------------------------------------------------------
# Data
# ----------------------------------------------------------------------------


def load(partition: str) -> tuple[ex.Partition, np.ndarray]:
    """Partition (features dropped) and the attack probability of every record."""
    paths = load_paths()
    X, y, category = february.load_frames(paths, partition)
    if partition == "validation":
        pred = pd.read_csv(RESULTS / "validation_predictions.csv")
        if len(pred) != len(y) or (pred["TrueLabel"].to_numpy() != y).any():
            raise SystemExit("validation_predictions.csv does not line up with the raw data.")
        p = pred["Prediction"].to_numpy(dtype=int)
        score = pred["AttackProbability"].to_numpy(dtype=float)
    else:
        model = joblib.load(paths.models_dir / "random_forest_baseline.joblib")
        p = model.predict(X).astype(int)
        score = model.predict_proba(X)[:, 1]
    part = february.partition(X, y, category, p)
    part.features = None
    return part, score


def scenarios_for(pool: ex.Partition, cal: ex.Calibration) -> list[sc.Scenario]:
    """The D14 scenario set, built exactly as in the earlier runs."""
    rates = sc.stratum_rates(pool.strata, pool.y, pool.p)
    base = sc.standard_scenarios(rates, cal.pi0)
    base_ok = set(sc.scenario_table(base, rates, cal.pi0).query("usable")["scenario"])
    all_scen = base + sc.harder_variants([x for x in base if x.name in base_ok])
    table = sc.scenario_table(all_scen, rates, cal.pi0)
    usable = set(table.loc[table["usable"], "scenario"])
    return [x for x in all_scen if x.name in usable]


# ----------------------------------------------------------------------------
# Label-free setup (validation reference half only)
# ----------------------------------------------------------------------------


def label_free_setup(val: ex.Partition, val_score: np.ndarray, s: ex.Settings, pi0: float):
    """Calibrator, ATC threshold and KS reference from the Strategy A reference half."""
    ref_idx, _ = ex.split_validation(len(val.y), s.seed)
    y, p, score = val.y[ref_idx], val.p[ref_idx], val_score[ref_idx]
    iso = bl.fit_calibrator(score, y)
    cbpe_ref = float(bl.cbpe_windows(iso.predict(score), p, len(y), pi0)[0])
    conf = bl.confidence(score)
    atc_t = bl.atc_threshold(conf, p == y)
    atc_ref = float(np.mean(conf > atc_t))
    rng = np.random.default_rng(s.seed)
    ks_ref = np.sort(score[rng.choice(len(score), size=s.a_reference_size, replace=False)])
    return {
        "iso": iso,
        "cbpe_reference": cbpe_ref,
        "atc_threshold": atc_t,
        "atc_reference": atc_ref,
        "ks_reference": ks_ref,
    }


def label_free_series(idx: np.ndarray, W: int, pi0: float) -> dict[str, np.ndarray]:
    score, p, lf = G["score"][idx], G["pool"].p[idx], G["lf"]
    return {
        "CBPE": bl.cbpe_windows(lf["iso"].predict(score), p, W, pi0),
        "ATC": lf["atc_reference"] - bl.atc_windows(bl.confidence(score), lf["atc_threshold"], W),
        "OutputKS": bl.ks_windows(score, lf["ks_reference"], W),
    }


def label_free_alarms(series: dict, thresholds: dict, drop: float) -> dict[str, list[int]]:
    cbpe_ref = G["lf"]["cbpe_reference"]
    return {
        "CBPE": bl.rule_alarms(series["CBPE"] <= cbpe_ref - drop),
        "ATC": bl.threshold_alarms(series["ATC"], thresholds["ATC"]),
        "OutputKS": bl.threshold_alarms(series["OutputKS"], thresholds["OutputKS"]),
    }


# ----------------------------------------------------------------------------
# Labelling policies (D24 amendment)
# ----------------------------------------------------------------------------


def policies(conditions: list[ex.Condition]) -> dict[str, int]:
    """Labelling policy of each condition -> index of the condition whose label draw it
    uses: random availabilities use the d0 draw, alert-first its own draw."""
    out = {}
    for c, cond in enumerate(conditions):
        key = policy_of(cond)
        if key not in out and (cond.mode == "alert_first" or cond.delay == 0):
            out[key] = c
    return out


def policy_of(cond: ex.Condition) -> str:
    return "alert_first" if cond.mode == "alert_first" else f"p{round(cond.availability * 100)}"


def policy_mask(idx: np.ndarray, p: np.ndarray, c: int, seed: int) -> np.ndarray:
    cond = G["conditions"][c]
    return lb.label_mask(
        len(idx), cond.availability, seed=seed, mode=cond.mode, y_pred=p,
        p_alert=cond.p_alert, p_normal=cond.p_normal,
    )


def detector_alarms(y, p, mask, spec: bl.DetectorSpec, value, stop) -> list[int]:
    """Alarm data windows of one detector setting at delay 0: one error stream (D24), or
    a miss stream and a false-positive stream with --per-class (D25)."""
    W = G["settings"].window_size
    if G.get("per_class"):
        data, _ = bl.per_class_alarms(y, p, mask, 0, W, lambda: spec.make(value), stop)
    else:
        data, _ = bl.error_stream_alarms(y, p, mask, 0, W, spec.make(value), stop_when=stop)
    return data


# ----------------------------------------------------------------------------
# Calibration on stable validation streams
# ----------------------------------------------------------------------------


def _calibrate_detector(task: tuple[str, str]) -> tuple[tuple[str, str], dict]:
    """Most sensitive grid value with at most 5% of stable streams alarming.

    A value is abandoned as soon as more than 5% of the streams have alarmed. The default
    value is evaluated on every stream so that its alarm rate can be reported.
    """
    name, pol = task
    spec, s = bl.DETECTORS[name], G["settings"]
    streams = G["cal_streams"]
    allowed = int(np.floor(s.target_false_warning * len(streams)))
    default_rate = None
    chosen = None
    def alarmed_streams(v, give_up: bool) -> int:
        alarmed = 0
        for y, p, masks in streams:
            data = detector_alarms(y, p, masks[pol], spec, v, lambda w: True)
            alarmed += bool(data)
            if give_up and alarmed > allowed:
                break
        return alarmed

    default_rate = alarmed_streams(spec.default, give_up=False) / len(streams)
    for v in spec.grid:
        if alarmed_streams(v, give_up=True) <= allowed:
            chosen = (float(v), True)
            break
    if chosen is None:
        chosen = (float(spec.grid[-1]), False)
    return task, {"value": chosen[0], "met": chosen[1], "default_stable_alarm_rate": default_rate}


def calibrate(workers: int) -> dict:
    s, pool = G["settings"], G["pool"]
    pols = policies(G["conditions"])
    streams, series = [], []
    for k in range(s.n_calibration):
        rng = ex._stream_rng(s, 0, k, salt=1)
        idx = sc.build_stream(G["stable"], G["index"], rng, s.window_size, s.n_windows, s.onset)
        y, p = pool.y[idx], pool.p[idx]
        masks = {pol: policy_mask(idx, p, c, 7 + 1000 * (c + 1) + k) for pol, c in pols.items()}
        streams.append((y, p, masks))
        series.append(label_free_series(idx, s.window_size, G["cal"].pi0))
    G["cal_streams"] = streams
    tasks = [(name, pol) for name in bl.DETECTORS for pol in pols]
    with mp.get_context("fork").Pool(workers) as mpool:
        tuned = dict(mpool.map(_calibrate_detector, tasks, chunksize=1))
    del G["cal_streams"]
    thresholds = {
        "ATC": bl.calibrate_threshold([x["ATC"] for x in series]),
        "OutputKS": bl.calibrate_threshold([x["OutputKS"] for x in series]),
    }
    return {"tuned": tuned, "thresholds": thresholds}


# ----------------------------------------------------------------------------
# The grid
# ----------------------------------------------------------------------------


def detector_runs(y, p, idx, seed_of, stop) -> dict[str, dict[str, list[int]]]:
    """Per labelling policy: alarm data windows of every detector setting (delay 0)."""
    out = {}
    for pol, c in policies(G["conditions"]).items():
        mask = policy_mask(idx, p, c, seed_of(c))
        runs = {}
        for name, spec in bl.DETECTORS.items():
            tuned = G["frozen"]["tuned"][(name, pol)]["value"]
            for setting, v in (("default", spec.default), ("tuned", tuned)):
                data = detector_alarms(y, p, mask, spec, v, stop)
                runs[f"{name}_{setting}"] = data
        out[pol] = runs
    return out


def _stream(job: tuple[int, int]) -> list[dict]:
    j, k = job
    s, cal, pool = G["settings"], G["cal"], G["pool"]
    scen = G["scenarios"][j]
    harmful = scen.intended == "harmful"
    rng = ex._stream_rng(s, j, k, salt=3)
    idx = sc.build_stream(scen, G["index"], rng, s.window_size, s.n_windows, s.onset)
    seed = int(rng.integers(0, 2**31 - 1))
    base = {"scenario": scen.name, "harmful": harmful, "stream": k}
    rows = []
    alarms = label_free_alarms(
        label_free_series(idx, s.window_size, cal.pi0), G["frozen"]["thresholds"], s.drop
    )
    for name, a in alarms.items():
        rows.append({**base, "condition": "no_labels", "delay": np.nan, "method": name,
                     **ev.score_events(a, a, s.onset, harmful)})
    y, p = pool.y[idx], pool.p[idx]
    runs = detector_runs(y, p, idx, lambda c: seed + 1000 * (c + 1), bl.decided(s.onset, harmful))
    rule = ex._b_rule(cal, s, "f1_calibrated")
    for c, cond in enumerate(G["conditions"]):
        cb = {**base, "condition": cond.name, "delay": cond.delay}
        mask = policy_mask(idx, p, c, seed + 1000 * (c + 1))
        counts = lb.cohort_counts(y, p, mask, s.window_size)
        data, times = ex._alarms(st.b_monitor(ex._pool(counts, cond, cal, s), rule))
        rows.append({**cb, "method": "B", **ev.score_events(data, times, s.onset, harmful)})
        pa, pn = ex._assumed_probabilities(cond)
        ess = lb.pool_cohorts(
            counts, lb.PoolingRule(cal.n_min, s.m_min, s.max_span), cond.delay,
            weights=(1 / pa, 1 / pn),
        )
        data, times = ex._alarms(st.b_monitor(ex._ipw(ess, cond), rule))
        rows.append(
            {**cb, "method": "B_ipw_ess", **ev.score_events(data, times, s.onset, harmful)}
        )
        for method, data in runs[policy_of(cond)].items():
            times = [w + cond.delay for w in data]
            rows.append({**cb, "method": method, **ev.score_events(data, times, s.onset, harmful)})
    return rows


def run_grid(workers: int, parts_dir) -> pd.DataFrame:
    """The grid, saved scenario by scenario so that an interrupted run can resume."""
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


def run_natural(part: ex.Partition, score: np.ndarray) -> pd.DataFrame:
    """Every method on the partition's own windows in time order (label seeds as D14)."""
    s, cal = G["settings"], G["cal"]
    W = s.window_size
    n = len(part.y) // W
    idx = np.arange(n * W)
    saved = G["pool"], G["score"]
    G["pool"], G["score"] = part, score
    try:
        alarms = label_free_alarms(
            label_free_series(idx, W, cal.pi0), G["frozen"]["thresholds"], s.drop
        )
        runs = detector_runs(
            part.y[idx], part.p[idx], idx, lambda c: s.seed + 1000 * (c + 1), None
        )
    finally:
        G["pool"], G["score"] = saved
    rows = [
        {"method": m, "condition": "no_labels", "windows": n, "alarms": len(a),
         "alarm_windows": " ".join(str(w + 1) for w in a)}
        for m, a in alarms.items()
    ]
    for cond in G["conditions"]:
        for method, data in runs[policy_of(cond)].items():
            rows.append({"method": method, "condition": cond.name, "windows": n,
                         "alarms": len(data),
                         "alarm_windows": " ".join(str(w + 1) for w in data)})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------
# Config, checks and summaries
# ----------------------------------------------------------------------------


def write_config(frozen_values: dict, lf: dict, quick: bool, path) -> None:
    lines = [
        "# Baseline settings calibrated on February validation (RESEARCH_DECISIONS.md "
        + ("D25: detectors on per-class error streams)." if G.get("per_class") else "D24)."),
        "# Written by scripts/run_baselines.py. Commit before the test run; the test run",
        "# uses these values unchanged.",
        'calibrated_on = "February validation"',
        f"quick_run = {str(quick).lower()}",
        f'river_version = "{version("river")}"',
        "",
        "[label_free]",
        f"cbpe_reference = {lf['cbpe_reference']!r}",
        f"atc_threshold = {lf['atc_threshold']!r}",
        f"atc_reference = {lf['atc_reference']!r}",
        f"atc_margin = {frozen_values['thresholds']['ATC']!r}",
        f"ks_threshold = {frozen_values['thresholds']['OutputKS']!r}",
        "",
    ]
    for name, spec in bl.DETECTORS.items():
        lines += [f"[detectors.{name}]", f'parameter = "{spec.parameter}"',
                  f"default = {spec.default!r}"]
        for pol in policies(G["conditions"]):
            t = frozen_values["tuned"][(name, pol)]
            lines.append(
                f"{pol} = {{ value = {t['value']!r}, met = {str(t['met']).lower()}, "
                f"default_stable_alarm_rate = {t['default_stable_alarm_rate']!r} }}"
            )
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def read_config(path) -> dict:
    cfg = tomllib.loads(path.read_text(encoding="utf-8"))
    tuned = {
        (name, cond): {"value": float(v["value"]), "met": bool(v["met"])}
        for name, d in cfg["detectors"].items()
        for cond, v in d.items()
        if isinstance(v, dict)
    }
    lf = cfg["label_free"]
    return {
        "quick": cfg["quick_run"],
        "tuned": tuned,
        "thresholds": {"ATC": lf["atc_margin"], "OutputKS": lf["ks_threshold"]},
        "label_free": lf,
    }


def same_label_free(a: dict, b: dict) -> bool:
    """D25 reruns the label-free methods on the same streams as D24: their settings must
    come out identical (a check that the streams and label draws are reproduced)."""
    keys = ("cbpe_reference", "atc_threshold", "atc_reference", "atc_margin", "ks_threshold")
    return all(np.isclose(a["label_free"][k], b["label_free"][k], rtol=0, atol=1e-12)
               for k in keys)


def summarise(results: pd.DataFrame, out) -> pd.DataFrame:
    res = results.rename(columns={"method": "strategy"})
    summary = ev.summarise(res, ["scenario", "condition", "strategy"])
    summary.to_csv(out / "summary.csv", index=False, lineterminator="\n")
    rand = res[~res["condition"].str.contains("alert_first")]
    overview = ev.summarise(rand, ["strategy", "scenario"])
    overview.to_csv(out / "overview.csv", index=False, lineterminator="\n")
    return overview


def guards(args) -> dict:
    if not CONFIG.is_file():
        raise SystemExit(f"{CONFIG} not found: run the full validation first.")
    cfg = read_config(CONFIG)
    if cfg["quick"]:
        raise SystemExit(f"{CONFIG.name} comes from a quick run.")
    committed = frozen.committed_unchanged(CONFIG, PROJECT_DIR)
    if committed is False:
        raise SystemExit(f"{CONFIG.name} has uncommitted changes. Commit it first.")
    if committed is None and not args.confirm_committed:
        raise SystemExit(f"Commit {CONFIG.name}, then run with --confirm-committed.")
    if (OUT_ROOT / "test" / "run.json").is_file():
        raise SystemExit("A baseline test run already exists: the test partition is used once.")
    return cfg


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--partition", choices=("validation", "test"), required=True)
    parser.add_argument("--quick", action="store_true", help="20 streams, 20 calibration")
    parser.add_argument("--confirm-committed", action="store_true")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument(
        "--use-frozen",
        action="store_true",
        help="validation: reuse configs/baselines.toml instead of calibrating again",
    )
    parser.add_argument(
        "--per-class",
        action="store_true",
        help="D25: detectors on a miss stream and a false-positive stream; own config "
        "(configs/baselines_per_class.toml) and outputs (results/baselines_per_class/)",
    )
    args = parser.parse_args()
    global CONFIG, OUT_ROOT
    if args.per_class:
        CONFIG, OUT_ROOT = PER_CLASS_CONFIG, PER_CLASS_OUT
        G["per_class"] = True
    if args.quick and args.partition == "test":
        raise SystemExit("--quick is for validation only.")

    start = time.time()
    scfg = frozen.read_config(STRATEGIES)
    cal = frozen.calibration_from_config(scfg)
    s = frozen.settings_from_config(scfg)
    if args.quick:
        s = replace(s, n_streams=20, n_calibration=20)
    test_cfg = guards(args) if args.partition == "test" else None

    name = args.partition + ("_quick" if args.quick else "")
    out = OUT_ROOT / name
    out.mkdir(parents=True, exist_ok=True)

    print("1. Validation reference half: calibrator, ATC threshold, KS reference ...")
    val, val_score = load("validation")
    lf = label_free_setup(val, val_score, s, cal.pi0)
    if test_cfg is not None:
        saved = test_cfg["label_free"]
        for key in ("cbpe_reference", "atc_threshold", "atc_reference"):
            if not np.isclose(saved[key], lf[key], rtol=0, atol=1e-12):
                raise SystemExit(f"{key} differs from {CONFIG.name}: not frozen.")

    G.update(settings=s, cal=cal, lf=lf, conditions=ex.label_conditions(s))
    if args.partition == "validation":
        part, score = val, val_score
        _, pool_idx = ex.split_validation(len(val.y), s.seed)
        pool, pool_score = val.subset(pool_idx), val_score[pool_idx]
    else:
        print("   test partition: predictions and probabilities from the saved model ...")
        part, score = load("test")
        pool, pool_score = part, score
    del val
    print(f"   {len(part.y):,} records; attack share {part.y.mean():.3f}")

    scenarios = scenarios_for(pool, cal)
    index = sc.stratum_index(pool.strata)
    G.update(pool=pool, score=pool_score, scenarios=scenarios, index=index,
             stable=next(x for x in scenarios if x.name == "S0_stable"))
    print("   scenarios: " + ", ".join(x.name for x in scenarios))

    if args.partition == "validation" and args.use_frozen:
        G["frozen"] = read_config(CONFIG)
        print(f"2. Calibration: reusing the frozen {CONFIG.name}")
    elif args.partition == "validation":
        print(f"2. Calibration on {s.n_calibration} stable streams x "
              f"{len(G['conditions'])} label conditions ...", flush=True)
        frozen_values = calibrate(args.workers)
        cfg_path = out / "baselines_quick.toml" if args.quick else CONFIG
        write_config(frozen_values, lf, args.quick, cfg_path)
        G["frozen"] = read_config(cfg_path)
        print(f"   written to {cfg_path}")
        if args.per_class and not args.quick:
            d24 = read_config(PROJECT_DIR / "configs" / "baselines.toml")
            same = same_label_free(G["frozen"], d24)
            print(f"   label-free settings identical to D24: {same}")
            if not same:
                raise SystemExit("Label-free settings differ from D24: streams not reproduced.")
    else:
        G["frozen"] = test_cfg

    print(f"3. Grid: {len(scenarios)} scenarios x {s.n_streams} streams ...", flush=True)
    results = run_grid(args.workers, out / "parts")
    results.to_csv(out / "stream_results.csv.gz", index=False, lineterminator="\n")
    overview = summarise(results, out)
    check = "see reproduction.txt (scripts/check_baselines_reproduction.py)"

    print("4. Real windows in time order ...", flush=True)
    natural = run_natural(part, score)
    natural.to_csv(out / "natural.csv", index=False, lineterminator="\n")

    info = {
        "partition": args.partition,
        "per_class": args.per_class,
        "quick": args.quick,
        "streams_per_scenario": s.n_streams,
        "calibration_streams": s.n_calibration,
        "reproduction_B": check,
        "minutes": round((time.time() - start) / 60, 1),
        **run_metadata(),
    }
    (out / "run.json").write_text(json.dumps(info, indent=2, default=str) + "\n", encoding="utf-8")
    cols = ["strategy", "scenario", "event_recall", "false_alert_rate", "median_delay"]
    print("\nOverview (random-label conditions pooled):")
    print(overview[cols].round(3).to_string(index=False))
    print(f"\nDone in {info['minutes']} minutes. Outputs in {out}")


if __name__ == "__main__":
    main()
