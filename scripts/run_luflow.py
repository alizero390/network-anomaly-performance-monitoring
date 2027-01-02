"""Monitoring on LUFlow: August reference, then one test run (RESEARCH_DECISIONS.md D27).

Usage (repository root, virtual environment active, after prepare_luflow.py and
train_luflow.py for both models):

    python scripts/run_luflow.py --partition validation           # writes configs/luflow.toml
    python scripts/run_luflow.py --partition test --confirm-committed   # once

Validation: from each detector's August predictions, the reference of D27 (pi0 = August
attack share; recall, n_min and calibrated F1 as for the cic2 detectors) and the
label-free setup (thresholds on the August windows in time order, at most 5% flagged)
are written to configs/luflow.toml. Nothing is tuned on LUFlow: detectors run with
library defaults and the values tuned on UNSW-NB15 validation (D24 and D25 configs).

Test: refuses to run unless configs/luflow.toml, configs/baselines.toml and
configs/baselines_per_class.toml are committed and unchanged and no test run exists;
recomputes the reference and checks it equals the saved one; predicts the test windows
(September 2020 to February 2021) with the saved models; then runs every method with
the D20 rules (``run_baselines_cic.monitor``), once with one error stream (D24) and once
with per-class streams (D25). Outputs in results/luflow/<model>/test/ and
results/luflow/<model>/test_per_class/.
"""

from __future__ import annotations

import argparse
import sys
import tomllib
from dataclasses import replace

import joblib
import numpy as np
import pandas as pd

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))

import run_baselines_cic as rbc  # noqa: E402
import train_luflow as tl  # noqa: E402
from nadmon import frozen  # noqa: E402
from nadmon import label_bias as lbs  # noqa: E402
from nadmon import luflow as lf  # noqa: E402
from nadmon.config import PROJECT_DIR  # noqa: E402

MODELS = ("rf", "hgb")
CONFIG = PROJECT_DIR / "configs" / "luflow.toml"
CONFIGS_USED = (CONFIG, rbc.BASELINES, rbc.PER_CLASS_BASELINES)
OUT = PROJECT_DIR / "results" / "luflow"


def validation(model: str) -> pd.DataFrame:
    path = OUT / model / "validation_predictions.csv"
    if not path.is_file():
        raise SystemExit(f"{path} is missing. Run scripts/train_luflow.py --model {model}.")
    return pd.read_csv(path)


def reference(model: str, s, cfg) -> tuple[object, dict]:
    """D27 reference and label-free setup from the August predictions only."""
    val = validation(model)
    y = val["TrueLabel"].to_numpy(dtype=int)
    cal = lbs.model_reference(
        frozen.calibration_from_config(cfg), y, val["Prediction"].to_numpy(dtype=int)
    )
    cal = replace(cal, pi0=float(y.mean()))
    setup = rbc.label_free(val[rbc.COLUMNS], val[rbc.COLUMNS], cal, s)["setup"]
    return cal, setup


def config_text(values: dict) -> str:
    lines = [
        "# LUFlow reference values from the August 2020 validation windows (D27).",
        "# Written by scripts/run_luflow.py --partition validation. Commit before the test",
        "# run; the test run recomputes these values and refuses to run if they differ.",
        f"windows_per_day = {5000}",
        "",
    ]
    for model, (cal, setup) in values.items():
        lines += [
            f"[{model}]",
            f"pi0 = {cal.pi0!r}",
            f"recall = {cal.recall!r}",
            f"n_min = {cal.n_min}",
            f"f1_calibrated = {cal.reference_f1_calibrated!r}",
            f"f1 = {cal.reference_f1!r}",
            *(f"{k} = {float(v)!r}" for k, v in setup.items()),
            "",
        ]
    return "\n".join(lines)


def matches(saved: dict, cal, setup: dict, tol: float = 1e-9) -> bool:
    return (
        lbs.reference_matches(saved, cal, tol)
        and abs(float(saved["pi0"]) - cal.pi0) <= tol
        and all(abs(float(saved[k]) - float(v)) <= tol for k, v in setup.items())
    )


def test_windows(model: str) -> pd.DataFrame:
    """Predictions for the test windows, in time order (read only by the test run)."""
    days = pd.read_csv(OUT / "days.csv")
    test_ids = days.loc[days["period"] == "test", "window"].to_numpy()
    windows = pd.read_csv(tl.prepared_dir() / "windows.csv.gz")
    test = windows[windows["window"].isin(set(test_ids))]
    test = test.sort_values(["window", "time_start"], kind="stable").reset_index(drop=True)
    if (test.groupby("window").size() != 5000).any():
        raise SystemExit("every test window must hold 5,000 flows")
    pipeline = joblib.load(tl.MODELS_DIR / f"luflow_{model}.joblib")
    return pd.DataFrame({
        "TrueLabel": test["y"].to_numpy(dtype=int),
        "Prediction": pipeline.predict(test[lf.FEATURES]).astype(int),
        "AttackProbability": pipeline.predict_proba(test[lf.FEATURES])[:, 1],
    })


def guards(confirm: bool) -> dict:
    for path in CONFIGS_USED:
        if not path.is_file():
            raise SystemExit(f"{path} not found.")
        committed = frozen.committed_unchanged(path, PROJECT_DIR)
        if committed is False:
            raise SystemExit(f"{path.name} has uncommitted changes. Commit it first.")
        if committed is None and not confirm:
            raise SystemExit(f"Commit {path.name}, then run with --confirm-committed.")
    for model in MODELS:
        if (OUT / model / "test" / "run.json").is_file():
            raise SystemExit("A LUFlow test run already exists: the test period is used once.")
    return tomllib.loads(CONFIG.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--partition", choices=("validation", "test"), required=True)
    parser.add_argument("--confirm-committed", action="store_true")
    parser.add_argument("--draws", type=int, default=50)
    args = parser.parse_args()
    cfg = frozen.read_config(rbc.STRATEGIES)
    s = frozen.settings_from_config(cfg)

    if args.partition == "validation":
        values = {m: reference(m, s, cfg) for m in MODELS}
        CONFIG.write_text(config_text(values), encoding="utf-8")
        for m, (cal, _setup) in values.items():
            print(f"{m}: pi0 {cal.pi0:.4f}, recall {cal.recall:.4f}, n_min {cal.n_min}, "
                  f"calibrated F1 {cal.reference_f1_calibrated:.4f}")
        print(f"Written to {CONFIG}. Commit it before the test run.")
        return

    saved = guards(args.confirm_committed)
    tuned = {False: rbc.tuned_values()}
    rbc.BASELINES = rbc.PER_CLASS_BASELINES
    tuned[True] = rbc.tuned_values()
    for model in MODELS:
        cal, setup = reference(model, s, cfg)
        if not matches(saved[model], cal, setup):
            raise SystemExit(f"The {model} reference differs from configs/luflow.toml.")
        val = validation(model)[rbc.COLUMNS]
        mon = test_windows(model)
        print(f"\n===== {model}: {len(mon) // s.window_size} test windows =====", flush=True)
        for per_class in (False, True):
            out = OUT / model / ("test_per_class" if per_class else "test")
            out.mkdir(parents=True, exist_ok=True)
            info = {"run": f"luflow_{model}",
                    "configs_sha256": {p.name: frozen.config_hash(p) for p in CONFIGS_USED},
                    "test_windows": int(len(mon) // s.window_size),
                    "test_attack_share": float(np.mean(mon["TrueLabel"]))}
            rbc.monitor(val, mon, s, cfg, tuned[per_class], args.draws, per_class, out, info)


if __name__ == "__main__":
    main()
