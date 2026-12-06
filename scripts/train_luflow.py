"""Train the LUFlow detectors and predict the August validation windows (D27).

Usage (repository root, virtual environment active, after scripts/prepare_luflow.py):

    python scripts/train_luflow.py --model rf
    python scripts/train_luflow.py --model hgb

Model families, settings and the 0.5 threshold are those of the cic2 detectors
(``nadmon.models``); ``proto`` is the categorical feature, every other feature numeric.
Training data: a label-stratified sample of at most 1,000,000 flows from the June-July
2020 training pool (fixed seed). Only the validation windows (August 2020) are predicted
here; the test windows are predicted by the one-time test run of the monitor, after its
settings are frozen and committed, so no test result exists before then.

Outputs in results/luflow/<model>/: summary.json, validation_window_metrics.csv
(committed); validation_predictions.csv (not committed). Model: models/luflow_<model>.joblib
(not committed).
"""

from __future__ import annotations

import argparse
import json
import time

import joblib
import numpy as np
import pandas as pd

from nadmon import luflow as lf
from nadmon.config import PROJECT_DIR, load_luflow_dir
from nadmon.metrics import binary_metrics
from nadmon.models import MODELS, RANDOM_STATE
from nadmon.provenance import run_metadata

MAX_TRAIN = 1_000_000
CATEGORICAL = ["proto"]
NUMERIC = [f for f in lf.FEATURES if f not in CATEGORICAL]
OUT = PROJECT_DIR / "results" / "luflow"
MODELS_DIR = PROJECT_DIR / "models"


def prepared_dir():
    root = load_luflow_dir()
    return root.parent / f"{root.name}_prepared"


def training_sample(pool: pd.DataFrame, n: int = MAX_TRAIN, seed: int = RANDOM_STATE):
    """Label-stratified sample of at most ``n`` flows (each class keeps its share)."""
    if len(pool) <= n:
        return pool
    frac = n / len(pool)
    parts = [g.sample(n=int(np.floor(len(g) * frac)), random_state=seed)
             for _, g in pool.groupby("y", sort=True)]
    return pd.concat(parts).sort_index()


def window_table(windows: pd.DataFrame, pred: np.ndarray) -> pd.DataFrame:
    rows = []
    for w, g in windows.assign(pred=pred).groupby("window", sort=True):
        m = binary_metrics(g["y"].to_numpy(), g["pred"].to_numpy())
        rows.append({"window": int(w), "day": g["day"].iloc[0], "records": len(g),
                     "attacks": int(g["y"].sum()), **{k: m[k] for k in
                     ("recall", "false_positive_rate", "precision", "f1")}})
    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=sorted(MODELS), required=True)
    args = parser.parse_args()
    run = f"luflow_{args.model}"
    out = OUT / args.model
    out.mkdir(parents=True, exist_ok=True)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    prepared = prepared_dir()

    print("1. Training sample ...", flush=True)
    pool = pd.read_csv(prepared / "train_pool.csv.gz")
    train = training_sample(pool)
    print(f"   pool {len(pool):,} -> {len(train):,} flows; attack share "
          f"{pool['y'].mean():.3f} -> {train['y'].mean():.3f}")

    print(f"2. Training {args.model} ...", flush=True)
    pipeline = MODELS[args.model](CATEGORICAL, NUMERIC)
    start = time.time()
    pipeline.fit(train[lf.FEATURES], train["y"].to_numpy())
    seconds = time.time() - start
    joblib.dump(pipeline, MODELS_DIR / f"{run}.joblib")
    print(f"   {seconds:.0f} s")

    print("3. August validation windows ...", flush=True)
    days = pd.read_csv(OUT / "days.csv")
    val_windows = set(days.loc[days["period"] == "validation", "window"])
    windows = pd.read_csv(prepared / "windows.csv.gz")
    val = windows[windows["window"].isin(val_windows)].reset_index(drop=True)
    pred = pipeline.predict(val[lf.FEATURES]).astype(int)
    prob = pipeline.predict_proba(val[lf.FEATURES])[:, 1]
    pd.DataFrame({"window": val["window"], "day": val["day"], "TrueLabel": val["y"],
                  "Prediction": pred, "AttackProbability": prob}).to_csv(
        out / "validation_predictions.csv", index=False, lineterminator="\n")
    table = window_table(val, pred)
    table.to_csv(out / "validation_window_metrics.csv", index=False, lineterminator="\n")
    overall = binary_metrics(val["y"].to_numpy(), pred)
    for key in ("recall", "false_positive_rate", "precision", "f1"):
        print(f"   {key}: {overall[key]:.4f}")

    summary = {
        "run": run,
        "dataset": "LUFlow (Lancaster University), github.com/ruzzzzz/LUFlow @ db78471",
        "split": "train June-July 2020 | validation August 2020 | test Sep 2020-Feb 2021",
        "training_flows": len(train),
        "training_pool_flows": len(pool),
        "training_attack_share": float(train["y"].mean()),
        "features": {"categorical": CATEGORICAL, "numeric": NUMERIC},
        "validation": {**overall, "records": len(val), "windows": len(val_windows),
                       "attack_share": float(val["y"].mean())},
        "random_state": RANDOM_STATE,
        "threshold": 0.5,
        "classifier": repr(pipeline.named_steps["classifier"]),
        "training_seconds": float(seconds),
        "provenance": run_metadata(),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=4, default=str) + "\n",
                                      encoding="utf-8")
    print(f"Saved to {out}")


if __name__ == "__main__":
    main()
