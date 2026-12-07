"""Kyoto 2006+: prepare, train, reference, then one test run (RESEARCH_DECISIONS.md D33).

Usage (repository root, virtual environment active, NADMON_KYOTO_DIR set):

    python scripts/run_kyoto.py prepare             # monthly windows, training pool
    python scripts/run_kyoto.py train --model rf    # and --model hgb
    python scripts/run_kyoto.py validation          # writes configs/kyoto.toml
    python scripts/run_kyoto.py test --confirm-committed   # once

Split (D33): train 2006-2009 (stratified sample of at most 1,000,000 records), reference
2010 (12 monthly windows of 5,000 records), test 2011-2015 (60 monthly windows). Features
exclude the start time and the honeypot's own detector outputs (`nadmon.kyoto`).
Prepared data go next to the data folder (<kyoto_dir>_prepared, not committed).

Test: every method of the LUFlow run (`run_baselines_cic.monitor`: D24 detectors,
label-free methods, B, B_ipw_ess; and D25 per-class), then PR_error and PR_per_class
(D28), AV_ipw (D29) and AV_dr (D32, cap from configs/av_dr.toml) on the same label draws
(`run_pr_baseline.stream_draws`). Nothing is tuned on Kyoto. Outputs in results/kyoto/.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import tomllib
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_av_dr as rad  # noqa: E402
import run_av_monitor as ram  # noqa: E402
import run_baselines_cic as rbc  # noqa: E402
import run_luflow as rl  # noqa: E402
import run_pr_baseline as rpb  # noqa: E402
import train_luflow as tl  # noqa: E402
from nadmon import baselines as bl  # noqa: E402
from nadmon import experiment as ex  # noqa: E402
from nadmon import frozen  # noqa: E402
from nadmon import kyoto as ky  # noqa: E402
from nadmon.config import PROJECT_DIR, load_kyoto_dir  # noqa: E402
from nadmon.metrics import binary_metrics  # noqa: E402
from nadmon.models import MODELS, RANDOM_STATE  # noqa: E402
from nadmon.provenance import run_metadata  # noqa: E402

TRAIN_YEARS = range(2006, 2010)
REFERENCE_YEAR = 2010
TEST_YEARS = range(2011, 2016)
DETECTORS = ("rf", "hgb")
OUT = PROJECT_DIR / "results" / "kyoto"
CONFIG = PROJECT_DIR / "configs" / "kyoto.toml"
CONFIGS_USED = (CONFIG, rbc.BASELINES, rbc.PER_CLASS_BASELINES, rpb.CONFIG, rad.CONFIG)
MODELS_DIR = PROJECT_DIR / "models"


def prepared_dir() -> Path:
    root = load_kyoto_dir()
    return root.parent / f"{root.name}_prepared"


def prepare() -> None:
    folder, out = load_kyoto_dir(), prepared_dir()
    out.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    print("1. Training pool 2006-2009 ...", flush=True)
    pool = pd.concat([ky.read_year(folder, y) for y in TRAIN_YEARS], ignore_index=True)
    pool.to_parquet(out / "train_pool.parquet")
    print(f"   {len(pool):,} records, attack share {pool['y'].mean():.3f}")
    print("2. Monthly windows 2010-2015 ...", flush=True)
    data = pd.concat([ky.read_year(folder, y) for y in [REFERENCE_YEAR, *TEST_YEARS]],
                     ignore_index=True)
    windows, months = ky.monthly_windows(data)
    windows["period"] = np.where(windows["time"].dt.year == REFERENCE_YEAR, "validation",
                                 "test")
    windows.to_parquet(out / "windows.parquet")
    months["period"] = np.where(months["month"].str.startswith(str(REFERENCE_YEAR)),
                                "validation", "test")
    months.to_csv(OUT / "months.csv", index=False, lineterminator="\n")
    per = months.groupby("period")["window"].sum()
    print(f"   windows: {per.to_dict()}; months without a window: "
          f"{months.loc[~months['window'], 'month'].tolist()}")


def windows_of(period: str) -> pd.DataFrame:
    w = pd.read_parquet(prepared_dir() / "windows.parquet")
    w = w[w["period"] == period].sort_values(["window", "time"], kind="stable")
    if (w.groupby("window").size() != ky.WINDOW_SIZE).any():
        raise SystemExit("every window must hold 5,000 records")
    return w.reset_index(drop=True)


def train(model: str) -> None:
    out = OUT / model
    out.mkdir(parents=True, exist_ok=True)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    pool = pd.read_parquet(prepared_dir() / "train_pool.parquet")
    sample = tl.training_sample(pool)
    print(f"Training {model} on {len(sample):,} of {len(pool):,} records ...", flush=True)
    pipeline = MODELS[model](ky.CATEGORICAL, ky.NUMERIC)
    start = time.time()
    pipeline.fit(sample[ky.FEATURES], sample["y"].to_numpy())
    seconds = time.time() - start
    joblib.dump(pipeline, MODELS_DIR / f"kyoto_{model}.joblib")
    val = windows_of("validation")
    pred = pipeline.predict(val[ky.FEATURES]).astype(int)
    prob = pipeline.predict_proba(val[ky.FEATURES])[:, 1]
    pd.DataFrame({"window": val["window"], "month": val["month"], "TrueLabel": val["y"],
                  "Prediction": pred, "AttackProbability": prob}).to_csv(
        out / "validation_predictions.csv", index=False, lineterminator="\n")
    rows = []
    for w, g in val.assign(pred=pred).groupby("window", sort=True):
        m = binary_metrics(g["y"].to_numpy(), g["pred"].to_numpy())
        rows.append({"window": int(w), "month": g["month"].iloc[0], "attacks": int(g["y"].sum()),
                     **{k: m[k] for k in ("recall", "false_positive_rate", "precision", "f1")}})
    pd.DataFrame(rows).to_csv(out / "validation_window_metrics.csv", index=False,
                              lineterminator="\n")
    overall = binary_metrics(val["y"].to_numpy(), pred)
    summary = {"run": f"kyoto_{model}",
               "dataset": "Kyoto 2006+, AnoShift subset files (Dragoi et al., NeurIPS 2022)",
               "split": "train 2006-2009 | reference 2010 | test 2011-2015",
               "training_records": len(sample), "training_pool_records": len(pool),
               "training_attack_share": float(sample["y"].mean()),
               "features": {"categorical": ky.CATEGORICAL, "numeric": ky.NUMERIC,
                            "excluded": [ky.TIME, *ky.EXCLUDED]},
               "validation": {**overall, "records": len(val),
                              "attack_share": float(val["y"].mean())},
               "random_state": RANDOM_STATE, "threshold": 0.5,
               "classifier": repr(pipeline.named_steps["classifier"]),
               "training_seconds": float(seconds), "provenance": run_metadata()}
    (out / "summary.json").write_text(json.dumps(summary, indent=4, default=str) + "\n",
                                      encoding="utf-8")
    print({k: round(overall[k], 4) for k in ("recall", "false_positive_rate", "f1")})


def validation_frame(model: str) -> pd.DataFrame:
    path = OUT / model / "validation_predictions.csv"
    if not path.is_file():
        raise SystemExit(f"{path} is missing. Run the train step for {model}.")
    return pd.read_csv(path)


def reference(model: str, s, cfg):
    """D33 reference from the 2010 predictions (the LUFlow procedure)."""
    rl.validation = validation_frame  # the same rules, on Kyoto's 2010 windows
    return rl.reference(model, s, cfg)


def write_config(s, cfg) -> None:
    values = {m: reference(m, s, cfg) for m in DETECTORS}
    text = rl.config_text(values).replace(
        "# LUFlow reference values from the August 2020 validation windows (D27).",
        "# Kyoto 2006+ reference values from the 2010 monthly windows (D33).").replace(
        "scripts/run_luflow.py --partition validation", "scripts/run_kyoto.py validation").replace(
        "windows_per_day = 5000", "window_records = 5000  # one window per calendar month")
    thr = {m: rpb.thresholds_from(validation_frame(m)["TrueLabel"],
                                  validation_frame(m)["Prediction"]) for m in DETECTORS}
    for m in DETECTORS:
        text += f"\n[{m}_thresholds]\n" + "\n".join(f"{k} = {float(v)!r}"
                                                    for k, v in thr[m].items()) + "\n"
    CONFIG.write_text(text, encoding="utf-8")
    for m, (cal, _s) in values.items():
        print(f"{m}: pi0 {cal.pi0:.4f}, recall {cal.recall:.4f}, n_min {cal.n_min}, "
              f"calibrated F1 {cal.reference_f1_calibrated:.4f}; thresholds miss "
              f"{thr[m]['miss']:.4f} fp {thr[m]['fp']:.4f}")
    print(f"Written to {CONFIG}. Commit it before the test run.")


def guards(confirm: bool) -> dict:
    for path in CONFIGS_USED:
        committed = frozen.committed_unchanged(path, PROJECT_DIR)
        if not path.is_file() or committed is False or (committed is None and not confirm):
            raise SystemExit(f"{path.name} must exist and be committed before the test run.")
    if (OUT / "test.json").is_file():
        raise SystemExit("A Kyoto test run already exists: the test period is used once.")
    return tomllib.loads(CONFIG.read_text(encoding="utf-8"))


def test_frame(model: str) -> pd.DataFrame:
    test = windows_of("test")
    pipeline = joblib.load(MODELS_DIR / f"kyoto_{model}.joblib")
    return pd.DataFrame({
        "TrueLabel": test["y"].to_numpy(dtype=int),
        "Prediction": pipeline.predict(test[ky.FEATURES]).astype(int),
        "AttackProbability": pipeline.predict_proba(test[ky.FEATURES])[:, 1],
    })


def sequential_runs(m: np.ndarray, cap: float):
    """PR_error, PR_per_class, AV_ipw and AV_dr in one runs function (D28, D29, D32)."""
    dr = rad.dr_runs(m, {"AV_dr": cap})

    def runs(y, p, mask_of, n_policies, thr, W, stop):
        out = rpb.pr_runs(y, p, mask_of, n_policies, thr, W, stop)
        for part in (ram.av_runs(y, p, mask_of, n_policies, thr, W, stop),
                     dr(y, p, mask_of, n_policies, thr, W, stop)):
            for pol, methods in part.items():
                out[pol].update(methods)
        return out
    return runs


def run_test(args, s, cfg) -> None:
    saved = guards(args.confirm_committed)
    cap = rad.read_cap(args.confirm_committed)
    start = time.time()
    tuned = {False: rbc.tuned_values()}
    rbc.BASELINES = rbc.PER_CLASS_BASELINES
    tuned[True] = rbc.tuned_values()
    conditions = ex.label_conditions(s)
    for model in DETECTORS:
        cal, setup = reference(model, s, cfg)
        if not rl.matches(saved[model], cal, setup):
            raise SystemExit(f"The {model} reference differs from configs/kyoto.toml.")
        val = validation_frame(model)[rbc.COLUMNS]
        mon = test_frame(model)
        print(f"\n===== {model}: {len(mon) // s.window_size} test windows =====", flush=True)
        info = {"run": f"kyoto_{model}",
                "configs_sha256": {p.name: frozen.config_hash(p) for p in CONFIGS_USED},
                "test_windows": int(len(mon) // s.window_size),
                "test_attack_share": float(np.mean(mon["TrueLabel"]))}
        for per_class in (False, True):
            out = OUT / model / ("test_per_class" if per_class else "test")
            out.mkdir(parents=True, exist_ok=True)
            rbc.monitor(val, mon, s, cfg, tuned[per_class], args.draws, per_class, out, info)
        m = bl.fit_calibrator(val["AttackProbability"], val["TrueLabel"]).predict(
            mon["AttackProbability"])
        rpb.save("test_sequential", *rpb.stream_draws(
            val, mon, saved[f"{model}_thresholds"], s, cfg, args.draws, conditions,
            sequential_runs(m, cap)), OUT / model)
    (OUT / "test.json").write_text(json.dumps(
        {"draws": args.draws, "cap": cap, "minutes": round((time.time() - start) / 60, 1),
         **run_metadata()}, indent=2, default=str) + "\n", encoding="utf-8")
    print("Done.")


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="step", required=True)
    sub.add_parser("prepare")
    t = sub.add_parser("train")
    t.add_argument("--model", choices=DETECTORS, required=True)
    sub.add_parser("validation")
    x = sub.add_parser("test")
    x.add_argument("--confirm-committed", action="store_true")
    x.add_argument("--draws", type=int, default=50)
    args = parser.parse_args()
    cfg = frozen.read_config(rbc.STRATEGIES)
    s = frozen.settings_from_config(cfg)
    if args.step == "prepare":
        prepare()
    elif args.step == "train":
        train(args.model)
    elif args.step == "validation":
        write_config(s, cfg)
    else:
        run_test(args, s, cfg)


if __name__ == "__main__":
    main()
