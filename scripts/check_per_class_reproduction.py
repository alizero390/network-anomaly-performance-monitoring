"""D25 check: B, B_ipw_ess and the label-free methods equal D24, stream by stream.

Usage (repository root):

    python scripts/check_per_class_reproduction.py validation
    python scripts/check_per_class_reproduction.py test

The D25 run (run_baselines.py --per-class) changes only how the label-based detectors
read the labels. Every other method must give exactly the D24 result on every stream;
this compares results/baselines_per_class/<partition>/stream_results.csv.gz with
results/baselines/<partition>/stream_results.csv.gz and writes reproduction.txt.
"""

from __future__ import annotations

import sys

import pandas as pd

from nadmon.config import PROJECT_DIR

SAME = ("B", "B_ipw_ess", "CBPE", "ATC", "OutputKS")
KEY = ["scenario", "stream", "condition", "method"]
COLS = ["detected", "detection_delay", "false_alerts", "alarms"]


def compare(d24: pd.DataFrame, d25: pd.DataFrame) -> dict[str, bool]:
    out = {}
    for m in SAME:
        a = d24[d24["method"] == m].set_index(KEY).sort_index()[COLS]
        b = d25[d25["method"] == m].set_index(KEY).sort_index()[COLS]
        out[m] = len(a) > 0 and a.equals(b)
    return out


def main() -> None:
    partition = sys.argv[1] if len(sys.argv) > 1 else "validation"
    res = PROJECT_DIR / "results"
    d24 = pd.read_csv(res / "baselines" / partition / "stream_results.csv.gz")
    d25 = pd.read_csv(res / "baselines_per_class" / partition / "stream_results.csv.gz")
    same = compare(d24, d25)
    lines = [f"D25 {partition}: non-detector methods against D24, stream by stream."]
    lines += [f"{m}: {'identical' if ok else 'DIFFERENT'}" for m, ok in same.items()]
    text = "\n".join(lines) + "\n"
    out = res / "baselines_per_class" / partition / "reproduction.txt"
    out.write_text(text, encoding="utf-8")
    print(text, end="")
    if not all(same.values()):
        raise SystemExit("D25 does not reproduce D24.")


if __name__ == "__main__":
    main()
