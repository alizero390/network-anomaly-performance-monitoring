"""Acceptance test of the monitoring service (API_DESIGN_SPEC.md, S9; build step M5).

Usage (repository root, virtual environment with requirements-service.txt, raw data):

    python scripts/replay_service_test.py

The February test stream (87 windows of 5,000 records, time order) is sent through the
service's HTTP API under each of the ten label conditions of the thesis, with the same
label draws as the offline test run (seed and order of nadmon.experiment.run_natural).
The service's alarms must equal:

    rule B (labelling = "random" in the service config): the B row of
        results/strategies/test/natural_test.csv, for all ten conditions;
    rule B_ipw_ess (labelling = "alert_first", 0.9 / 0.1): the offline thesis pipeline on
        the same alert-first labels (computed here; the natural run had no B_ipw_ess).

Descriptive only: nothing is calibrated, and the frozen config is used unchanged. The
service runs in this process on a temporary database (FastAPI TestClient), so no server
has to be started. Exit status 1 if any condition differs.

Outputs in results/service_acceptance/ (small; commit them): acceptance.csv,
alarms_d0_p100.json, alarms_d5_alert_first_weighted.json, labelling_d5_alert_first.json,
summary.md, run.json.
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from nadmon import experiment as ex
from nadmon import february, frozen
from nadmon import labels as lb
from nadmon.config import PROJECT_DIR, load_paths
from nadmon.provenance import run_metadata
from nadmon_service import replay as rp
from nadmon_service.app import create_app
from nadmon_service.config import from_toml

CONFIG = PROJECT_DIR / "configs" / "strategies.toml"
NATURAL = PROJECT_DIR / "results" / "strategies" / "test" / "natural_test.csv"
PREDICTIONS = PROJECT_DIR / "results" / "strategies" / "test" / "test_predictions.csv"
OUT = PROJECT_DIR / "results" / "service_acceptance"


def load_test():
    paths = load_paths()
    X, y, category = february.load_frames(paths, "test")
    if PREDICTIONS.is_file():
        pred = pd.read_csv(PREDICTIONS)
        if len(pred) == len(y) and (pred["TrueLabel"].to_numpy() == y).all():
            p = pred["Prediction"].to_numpy(dtype=int)
            return np.asarray(y, dtype=int), p, np.asarray(category, dtype=object)
    model = joblib.load(paths.models_dir / "random_forest_baseline.joblib")
    return (
        np.asarray(y, dtype=int),
        model.predict(X).astype(int),
        np.asarray(category, dtype=object),
    )


def expected_b(natural: pd.DataFrame, condition: str) -> list[int]:
    row = natural[(natural["strategy"] == "B") & (natural["condition"] == condition)]
    text = str(row["alarm_windows"].iloc[0])
    return [] if text in ("", "nan") else [int(x) for x in text.split()]


def main() -> None:
    start = time.time()
    base = CONFIG.read_text(encoding="utf-8")
    settings = frozen.settings_from_config(frozen.read_config(CONFIG))
    W = settings.window_size
    natural = pd.read_csv(NATURAL)

    print("1. Test partition ...")
    y, p, category = load_test()
    n = len(y) // W
    y, p, category = y[: n * W], p[: n * W], category[: n * W]
    print(f"   {n} windows of {W} records")

    rows, saved = [], {}
    # ignore_cleanup_errors: on Windows a file still held by another process (an
    # antivirus scan, for example) must not turn a finished test into a crash.
    with (
        tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp,
        TestClient(create_app(Path(tmp) / "replay.db", rp.KEY)) as client,
    ):
        for k, cond in enumerate(ex.label_conditions(settings)):
            mask = lb.label_mask(
                len(y),
                cond.availability,
                seed=settings.seed + 1000 * (k + 1),
                mode=cond.mode,
                y_pred=p,
                p_alert=cond.p_alert,
                p_normal=cond.p_normal,
            )
            runs = [("B", "random", expected_b(natural, cond.name), "natural_test.csv")]
            if cond.mode == "alert_first":
                runs.append(("B_ipw_ess", "alert_first", None, "offline pipeline"))
            for rule, labelling, expected, source in runs:
                toml = rp.service_toml(
                    base,
                    f"feb_rf_{cond.name}_{rule}",
                    cond.delay,
                    labelling,
                    cond.p_alert,
                    cond.p_normal,
                )
                cfg = from_toml(toml)
                offline = rp.offline_alarm_windows(y, p, mask, cfg, W)
                if expected is None:
                    expected = offline
                print(f"2. {cond.name}, rule {rule} ...")
                result = rp.replay(client, toml, y, p, category, mask, W, progress=print)
                got = result["alarm_windows"]
                match = got == expected == offline
                rows.append(
                    {
                        "condition": cond.name,
                        "rule": rule,
                        "expected": " ".join(map(str, expected)),
                        "expected_from": source,
                        "offline_here": " ".join(map(str, offline)),
                        "service": " ".join(map(str, got)),
                        "match": match,
                        "warnings": " ".join(
                            w["code"] for w in result["status"]["labelling"]["warnings"]
                        ),
                    }
                )
                print(f"   expected {expected}, service {got}: {'MATCH' if match else 'DIFFERENT'}")
                if cond.name == "d0_p100":
                    saved["alarms_d0_p100.json"] = result["alarms"]
                if cond.mode == "alert_first" and rule == "B_ipw_ess":
                    saved["alarms_d5_alert_first_weighted.json"] = result["alarms"]
                if cond.mode == "alert_first":
                    saved.setdefault("labelling_d5_alert_first.json", {})[rule] = result["status"][
                        "labelling"
                    ]

    OUT.mkdir(parents=True, exist_ok=True)
    table = pd.DataFrame(rows)
    table.to_csv(OUT / "acceptance.csv", index=False, lineterminator="\n")
    for name, data in saved.items():
        (OUT / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    passed = bool(table["match"].all())
    lines = [
        "# Service acceptance test (S9)",
        "",
        f"February test stream, {n} windows; {len(table)} replays through the HTTP API. "
        f"Result: **{'PASSED' if passed else 'FAILED'}** "
        f"({int(table['match'].sum())} of {len(table)} identical).",
        "",
        "| Condition | Rule | Expected (source) | Service | Match | Labelling warnings |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['condition']} | {r['rule']} | {r['expected'] or 'none'} ({r['expected_from']}) "
            f"| {r['service'] or 'none'} | {'yes' if r['match'] else 'NO'} | {r['warnings']} |"
        )
    (OUT / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    info = {
        "passed": passed,
        "config_sha256": frozen.config_hash(CONFIG),
        "minutes": round((time.time() - start) / 60, 1),
        **run_metadata(),
    }
    (OUT / "run.json").write_text(json.dumps(info, indent=2, default=str) + "\n", encoding="utf-8")

    pd.set_option("display.width", 200)
    print()
    print(
        table[["condition", "rule", "expected", "service", "match", "warnings"]].to_string(
            index=False
        )
    )
    print(f"\nAcceptance test {'PASSED' if passed else 'FAILED'} in {info['minutes']} minutes.")
    print(f"Outputs in {OUT}")
    if not passed:
        sys.exit(1)


if __name__ == "__main__":
    main()
