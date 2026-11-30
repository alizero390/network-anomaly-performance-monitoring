"""Register a detector with the running monitoring service from a frozen config file.

Usage (PowerShell, service running, same API key as the service):

    $env:NADMON_API_KEY = "my-secret-key"
    python scripts/register_detector.py configs/strategies.toml --detector feb_rf --label-delay 5
    python scripts/register_detector.py configs/strategies.toml --detector feb_rf --label-delay 5 `
        --labelling alert_first --p-alert 0.9 --p-normal 0.1
    python scripts/register_detector.py configs/strategies.toml --detector feb_rf `
        --label-delay 5 --dry-run

The frozen file is read unchanged; the script adds the [service] section and, by default,
the validation attack-category mix from results/attack_share/category_recall.csv (used to
explain alarms). With --dry-run it prints the config and sends nothing.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATEGORIES = ROOT / "results" / "attack_share" / "category_recall.csv"


def category_section(path: Path) -> str:
    """[reference.categories] from a file with columns AttackCategory, records, recall."""
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    lines = ["", "[reference.categories]"]
    for row in rows:
        name = row["AttackCategory"].strip().replace('"', "")
        lines.append(
            f'"{name}" = {{ share = {int(row["records"])}, recall = {float(row["recall"]):.6f} }}'
        )
    return "\n".join(lines) + "\n"


def build_config(args) -> str:
    text = Path(args.config).read_text(encoding="utf-8")
    if "[service]" in text:
        raise SystemExit("The config already has a [service] section; use it as it is.")
    if args.categories and "[reference.categories]" not in text:
        text = text.rstrip() + "\n" + category_section(Path(args.categories))
    service = [
        "",
        "[service]",
        f'detector_id = "{args.detector}"',
        f"label_delay = {args.label_delay}",
        f'labelling = "{args.labelling}"',
    ]
    if args.labelling == "alert_first":
        service += [f"p_alert = {args.p_alert}", f"p_normal = {args.p_normal}"]
    return text.rstrip() + "\n" + "\n".join(service) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("config", help="frozen config, e.g. configs/strategies.toml")
    parser.add_argument("--detector", required=True, help="detector id, e.g. feb_rf")
    parser.add_argument("--label-delay", type=int, required=True, help="windows until labels")
    parser.add_argument("--labelling", choices=("random", "alert_first"), default="random")
    parser.add_argument("--p-alert", type=float, default=0.9, help="share of alerts labelled")
    parser.add_argument("--p-normal", type=float, default=0.1, help="audit rate of the rest")
    parser.add_argument(
        "--categories",
        default=str(DEFAULT_CATEGORIES) if DEFAULT_CATEGORIES.is_file() else "",
        help="validation category mix (CSV); empty string for none",
    )
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="service address")
    parser.add_argument("--dry-run", action="store_true", help="print the config, send nothing")
    args = parser.parse_args()

    config = build_config(args)
    if args.dry_run:
        print(config)
        return
    key = os.environ.get("NADMON_API_KEY", "")
    if not key:
        raise SystemExit('Set the service key first: $env:NADMON_API_KEY = "..."')
    request = urllib.request.Request(
        args.url.rstrip("/") + "/detectors",
        data=json.dumps({"config_toml": config}).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-API-Key": key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request) as response:
            reply = json.load(response)
    except urllib.error.HTTPError as error:
        detail = json.loads(error.read() or b"{}").get("detail", error.reason)
        sys.exit(f"Not registered ({error.code}): {detail}")
    except urllib.error.URLError as error:
        sys.exit(f"Cannot reach the service at {args.url}: {error.reason}. Is it running?")
    print(
        f"Registered {reply['detector_id']}: threshold {reply['threshold']:.4f}, "
        f"label delay {reply['label_delay']}, labelling {reply['labelling']}"
    )


if __name__ == "__main__":
    main()
