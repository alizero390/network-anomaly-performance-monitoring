"""Published baselines on CIC-IDS-2017 Friday (RESEARCH_DECISIONS.md D24, CIC protocol).

Usage (repository root, virtual environment active):

    python scripts/run_baselines_cic.py --model rf
    python scripts/run_baselines_cic.py --model hgb

Needs results/runs/cic2_<model>/validation_predictions.csv and monitor_predictions.csv
(scripts/train_cicids2017.py --split cic2) and the frozen configs/baselines.toml. Nothing
is tuned on CIC-IDS-2017: detectors run with library defaults and with the values tuned
on UNSW-NB15 validation; label-free thresholds come from the Thursday validation half.

Ground truth, events and the judging of alarms as true, false or borderline follow D20
(nadmon.natural_bias). Outputs in results/baselines/cic2_<model>/: windows.csv,
draws.csv.gz, table.csv, label_free.csv, run.json.

--per-class (D25): each detector reads a miss stream and a false-positive stream, with
the values tuned in configs/baselines_per_class.toml; outputs in
results/baselines_per_class/cic2_<model>/.
"""

from __future__ import annotations

import argparse
import json
import time
import tomllib
from dataclasses import replace

import numpy as np
import pandas as pd

from nadmon import baselines as bl
from nadmon import experiment as ex
from nadmon import frozen
from nadmon import label_bias as lbs
from nadmon import labels as lb
from nadmon import natural_bias as nb
from nadmon import strategies as st
from nadmon.config import PROJECT_DIR
from nadmon.provenance import run_metadata

RESULTS = PROJECT_DIR / "results"
STRATEGIES = PROJECT_DIR / "configs" / "strategies.toml"
BASELINES = PROJECT_DIR / "configs" / "baselines.toml"
PER_CLASS_BASELINES = PROJECT_DIR / "configs" / "baselines_per_class.toml"
COLUMNS = ["TrueLabel", "Prediction", "AttackProbability"]


def load(run_dir, name: str) -> pd.DataFrame:
    path = run_dir / f"{name}_predictions.csv"
    if not path.is_file():
        raise SystemExit(f"{path} is missing. Run scripts/train_cicids2017.py --split cic2 first.")
    return pd.read_csv(path, usecols=COLUMNS)


def tuned_values() -> dict[tuple[str, str], float]:
    cfg = tomllib.loads(BASELINES.read_text(encoding="utf-8"))
    if cfg["quick_run"]:
        raise SystemExit(f"{BASELINES.name} comes from a quick run.")
    return {
        (name, pol): float(v["value"])
        for name, d in cfg["detectors"].items()
        for pol, v in d.items()
        if isinstance(v, dict)
    }


def policy_of(cond: ex.Condition) -> str:
    return "alert_first" if cond.mode == "alert_first" else f"p{round(cond.availability * 100)}"


def one_window_alarms(windows: list[int], delay: int) -> pd.DataFrame:
    """Alarms as cohorts of one window, released at w + delay (the D20 alarm format)."""
    w = np.asarray(windows, dtype=int)
    return pd.DataFrame({"first": w, "last": w, "available_at": w + delay})


def label_free(val: pd.DataFrame, fri: pd.DataFrame, cal, s: ex.Settings) -> dict:
    """Setup on the Thursday validation half, thresholds on its windows in time order."""
    W = s.window_size
    y, p, score = (val[c].to_numpy() for c in COLUMNS)
    iso = bl.fit_calibrator(score, y)
    cbpe_ref = float(bl.cbpe_windows(iso.predict(score), p, len(y), cal.pi0)[0])
    conf = bl.confidence(score)
    atc_t = bl.atc_threshold(conf, p == y)
    atc_ref = float(np.mean(conf > atc_t))
    rng = np.random.default_rng(s.seed)
    ks_ref = np.sort(score[rng.choice(len(score), size=s.a_reference_size, replace=False)])
    atc_val = atc_ref - bl.atc_windows(conf, atc_t, W)
    ks_val = bl.ks_windows(score, ks_ref, W)
    thresholds = {
        "ATC": st.calibrate_q_windows(atc_val, s.target_false_warning),
        "OutputKS": st.calibrate_q_windows(ks_val, s.target_false_warning),
    }
    fy, fp, fs = (fri[c].to_numpy() for c in COLUMNS)
    series = {
        "CBPE": bl.cbpe_windows(iso.predict(fs), fp, W, cal.pi0),
        "ATC": atc_ref - bl.atc_windows(bl.confidence(fs), atc_t, W),
        "OutputKS": bl.ks_windows(fs, ks_ref, W),
    }
    alarms = {
        "CBPE": bl.rule_alarms(series["CBPE"] <= cbpe_ref - s.drop),
        "ATC": bl.threshold_alarms(series["ATC"], thresholds["ATC"]),
        "OutputKS": bl.threshold_alarms(series["OutputKS"], thresholds["OutputKS"]),
    }
    setup = {
        "cbpe_reference": cbpe_ref,
        "atc_threshold": atc_t,
        "atc_reference": atc_ref,
        "atc_margin": thresholds["ATC"],
        "ks_threshold": thresholds["OutputKS"],
    }
    return {"alarms": alarms, "setup": setup}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=["rf", "hgb"], required=True)
    parser.add_argument("--draws", type=int, default=50)
    parser.add_argument("--per-class", action="store_true", help="D25 per-class streams")
    args = parser.parse_args()
    global BASELINES
    if args.per_class:
        BASELINES = PER_CLASS_BASELINES

    run_name = f"cic2_{args.model}"
    run_dir = RESULTS / "runs" / run_name
    out = RESULTS / ("baselines_per_class" if args.per_class else "baselines") / run_name
    out.mkdir(parents=True, exist_ok=True)
    cfg = frozen.read_config(STRATEGIES)
    s = frozen.settings_from_config(cfg)
    tuned = tuned_values()
    val = load(run_dir, "validation")
    fri = load(run_dir, "monitor")
    monitor(val, fri, s, cfg, tuned, args.draws, args.per_class, out,
            {"run": run_name, "baselines_config_sha256": frozen.config_hash(BASELINES)})


def monitor(val: pd.DataFrame, fri: pd.DataFrame, s: ex.Settings, cfg: dict, tuned: dict,
            draws: int, per_class: bool, out, info_extra: dict) -> pd.DataFrame:
    """Every method on one monitored stream in time order (D20 rules); shared by CIC
    Friday and the LUFlow test period. ``val`` and ``fri`` hold COLUMNS; ``fri`` is cut
    to whole windows. Writes label_free.csv, draws.csv.gz, table.csv and run.json."""
    start = time.time()
    print("1. Reference from the validation predictions ...")
    yv = val["TrueLabel"].to_numpy(dtype=int)
    cal = lbs.model_reference(
        frozen.calibration_from_config(cfg), yv, val["Prediction"].to_numpy(dtype=int)
    )
    cal = replace(cal, pi0=float(yv.mean()))
    print(f"   recall {cal.recall:.4f}, n_min {cal.n_min}, calibrated F1 "
          f"{cal.reference_f1_calibrated:.4f}, share {cal.pi0:.3f}")

    print("2. Ground truth of the monitored stream ...")
    W = s.window_size
    n = len(fri) // W
    y = fri["TrueLabel"].to_numpy(dtype=int)[: n * W]
    p = fri["Prediction"].to_numpy(dtype=int)[: n * W]
    truth = nb.window_truth(y, p, W, cal)
    full = lb.cohort_counts(y, p, np.ones(len(y), dtype=bool), W)
    print(f"   {n} windows, {int(truth.defined.sum())} defined, {len(truth.events)} events: "
          f"{truth.events}")

    print("3. Label-free methods (once) ...")
    lf = label_free(val, fri.iloc[: n * W], cal, s)
    lf_rows = []
    for name, windows in lf["alarms"].items():
        alarms = one_window_alarms(windows, 0)
        verdicts = nb.judge_alarms(alarms, full, cal)
        lf_rows.append({"method": name, **nb.score(alarms, verdicts, truth),
                        "alarm_windows": " ".join(str(w + 1) for w in windows)})
    label_free_table = pd.DataFrame(lf_rows)
    label_free_table.to_csv(out / "label_free.csv", index=False, lineterminator="\n")
    print(label_free_table.drop(columns="alarm_windows").to_string(index=False))

    conditions = ex.label_conditions(s)
    first_of = {}
    for c, cond in enumerate(conditions):
        if cond.mode == "alert_first" or cond.delay == 0:
            first_of.setdefault(policy_of(cond), c)
    print(f"4. {len(conditions)} label conditions x {draws} draws ...", flush=True)
    rows = []
    for d in range(draws):
        runs = {}
        for pol, c in first_of.items():
            cond = conditions[c]
            mask = lb.label_mask(
                len(y), cond.availability, seed=s.seed + 1000 * (c + 1) + d, mode=cond.mode,
                y_pred=p, p_alert=cond.p_alert, p_normal=cond.p_normal,
            )
            runs[pol] = {}
            for name, spec in bl.DETECTORS.items():
                for setting, v in (("default", spec.default), ("tuned", tuned[(name, pol)])):
                    if per_class:
                        data, _ = bl.per_class_alarms(
                            y, p, mask, 0, W, lambda spec=spec, v=v: spec.make(v)
                        )
                    else:
                        data, _ = bl.error_stream_alarms(y, p, mask, 0, W, spec.make(v))
                    runs[pol][f"{name}_{setting}"] = data
        for c, cond in enumerate(conditions):
            for r in nb.run_condition(y, p, cond, cal, s, truth, s.seed + 1000 * (c + 1) + d):
                if r["strategy"] in ("B", "B_ipw_ess"):
                    rows.append({**r, "method": r.pop("strategy"), "draw": d})
            for method, windows in runs[policy_of(cond)].items():
                alarms = one_window_alarms(windows, cond.delay)
                verdicts = nb.judge_alarms(alarms, full, cal)
                rows.append({"condition": cond.name, "method": method, "draw": d,
                             **nb.score(alarms, verdicts, truth)})
        if (d + 1) % 10 == 0:
            print(f"   {d + 1}/{draws} draws", flush=True)
    draws = pd.DataFrame(rows)
    draws.to_csv(out / "draws.csv.gz", index=False, lineterminator="\n")
    table = (
        draws.assign(
            detection_rate=draws["events_detected"] / draws["events"].clip(lower=1),
            any_false_alarm=draws["false_alarms"] > 0,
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
    table.to_csv(out / "table.csv", index=False, lineterminator="\n")
    info = {
        **info_extra,
        "draws": draws,
        "per_class": per_class,
        "windows": n,
        "events": [list(map(int, e)) for e in truth.events],
        "reference_f1_calibrated": cal.reference_f1_calibrated,
        "reference_share": cal.pi0,
        "label_free_setup": lf["setup"],
        "minutes": round((time.time() - start) / 60, 1),
        **run_metadata(),
    }
    (out / "run.json").write_text(json.dumps(info, indent=2, default=str) + "\n", encoding="utf-8")
    pd.set_option("display.width", 200)
    rand = table[~table["condition"].str.contains("alert_first")]
    print("\nRandom labels (mean over conditions):")
    print(rand.groupby("method", sort=False)[["detection_rate", "any_false_alarm",
                                               "median_delay"]].mean().round(3).to_string())
    print(f"\nDone in {info['minutes']} minutes. Outputs in {out}")
    return table


if __name__ == "__main__":
    main()
