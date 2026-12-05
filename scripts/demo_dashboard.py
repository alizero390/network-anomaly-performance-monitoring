"""Fill a demo database for the dashboard (DASHBOARD_DESIGN_SPEC.md, DS7; build step M6.4).

Usage (repository root, virtual environment with requirements-service.txt, raw data):

    python scripts/demo_dashboard.py                 # writes service_data/demo.db
    $env:NADMON_API_KEY = "my-secret-key"
    python -m nadmon_service --db service_data/demo.db
    # open http://127.0.0.1:8000/dashboard/

The February test stream is replayed through the API (as in the M5 acceptance test,
same label draws as the thesis) for three detectors:

    feb_rf_all_labels    all labels, no delay              (thesis condition d0_p100)
    feb_rf_random_20     20% random labels, delay 5        (d5_p20)
    feb_rf_alert_first   alert-first labels 0.9 / 0.1, delay 5, weighted (d5_alert_first)

The database can be deleted and rebuilt at any time; it is git-ignored.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))
import register_detector  # noqa: E402
import replay_service_test as acceptance  # noqa: E402
from nadmon import experiment as ex  # noqa: E402
from nadmon import frozen  # noqa: E402
from nadmon import labels as lb  # noqa: E402
from nadmon.config import PROJECT_DIR  # noqa: E402
from nadmon_service import replay as rp  # noqa: E402
from nadmon_service.app import create_app  # noqa: E402

DEMOS = [
    # (detector id, thesis condition, labelling in the service config)
    ("feb_rf_all_labels", "d0_p100", "random"),
    ("feb_rf_random_20", "d5_p20", "random"),
    ("feb_rf_alert_first", "d5_alert_first", "alert_first"),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", default=str(PROJECT_DIR / "service_data" / "demo.db"))
    args = parser.parse_args()
    db = Path(args.db)
    if db.exists():
        raise SystemExit(f"{db} exists; delete it first to rebuild the demo.")
    db.parent.mkdir(parents=True, exist_ok=True)

    config = acceptance.CONFIG
    # the validation attack-category mix, so alarms are compared with validation (S7)
    base = (
        config.read_text(encoding="utf-8").rstrip()
        + "\n"
        + register_detector.category_section(register_detector.DEFAULT_CATEGORIES)
    )
    settings = frozen.settings_from_config(frozen.read_config(config))
    W = settings.window_size
    print("1. Test partition ...")
    y, p, category = acceptance.load_test()
    n = len(y) // W
    y, p, category = y[: n * W], p[: n * W], category[: n * W]
    conditions = {c.name: (k, c) for k, c in enumerate(ex.label_conditions(settings))}

    with TestClient(create_app(db, rp.KEY)) as client:
        for detector, name, labelling in DEMOS:
            k, cond = conditions[name]
            mask = lb.label_mask(
                len(y),
                cond.availability,
                seed=settings.seed + 1000 * (k + 1),
                mode=cond.mode,
                y_pred=p,
                p_alert=cond.p_alert,
                p_normal=cond.p_normal,
            )
            toml = rp.service_toml(
                base, detector, cond.delay, labelling, cond.p_alert, cond.p_normal
            )
            print(f"2. {detector} ({name}) ...")
            result = rp.replay(client, toml, y, p, category, mask, W)
            print(f"   alarms at windows {result['alarm_windows'] or 'none'}")
    print(f"\nDemo database: {db}")
    print("Start the service on it and open http://127.0.0.1:8000/dashboard/")


if __name__ == "__main__":
    main()
