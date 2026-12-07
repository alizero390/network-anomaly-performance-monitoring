"""Weighted anytime-valid monitor AV_ipw (RESEARCH_DECISIONS.md D29).

Usage (repository root, virtual environment active, raw data and predictions available):

    python scripts/run_av_monitor.py grid --partition validation [--quick]
    python scripts/run_av_monitor.py grid --partition test    # once
    python scripts/run_av_monitor.py real                     # once: UNSW test windows,
                                                              # CIC Friday, LUFlow test

Nothing is tuned: the thresholds theta_miss and theta_fp are the committed D28 values in
configs/pr_baseline.toml, the bet grid and delta are fixed in nadmon.anytime_valid, and the
horizon is the length of each stream. Streams, scenarios, label draws, release times and
scoring are exactly those of D24 and D28 (the D28 runner is reused with another monitor).
Outputs in results/av_monitor/, in the same layout as results/pr_baseline/.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_pr_baseline as rpb  # noqa: E402
from nadmon import anytime_valid as av  # noqa: E402
from nadmon import labels as lb  # noqa: E402
from nadmon.config import PROJECT_DIR  # noqa: E402

OUT = PROJECT_DIR / "results" / "av_monitor"


def av_runs(y, p, mask_of, n_policies, thr, W, stop) -> dict[str, dict[str, list[int]]]:
    """Per labelling policy: alarm data windows of AV_ipw (delay 0)."""
    out = {}
    for pol, mask in mask_of.items():
        q, q_min = av.labelling_probabilities(p, pol, lb.P_ALERT, lb.P_NORMAL)
        out[pol] = {"AV_ipw": av.av_alarms(y, p, mask, q, q_min, W, thr, stop_when=stop)}
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="step", required=True)
    g = sub.add_parser("grid")
    g.add_argument("--partition", choices=("validation", "test"), required=True)
    g.add_argument("--quick", action="store_true")
    g.add_argument("--workers", type=int, default=2)
    g.add_argument("--confirm-committed", action="store_true")
    r = sub.add_parser("real")
    r.add_argument("--draws", type=int, default=50)
    r.add_argument("--confirm-committed", action="store_true")
    args = parser.parse_args()
    if args.step == "grid":
        if args.quick and args.partition == "test":
            raise SystemExit("--quick is for validation only.")
        rpb.run_grid(args, av_runs, OUT, "D29")
    else:
        rpb.run_real(args, av_runs, OUT, "D29")


if __name__ == "__main__":
    main()
