"""Summary tables of the baseline comparison (D24) for results/baselines/FINDINGS.md.

Usage (repository root):

    python scripts/summarise_baselines.py validation
    python scripts/summarise_baselines.py test
    python scripts/summarise_baselines.py validation baselines_per_class   # D25

Reads results/baselines/<partition>/stream_results.csv.gz and writes
results/baselines/<partition>/comparison.csv and comparison.md: per method and labelling
group (random labels pooled over the nine conditions; alert-first), the share of stable
and harmless streams with a false alarm, the share of harmful streams detected, both
with 95% Wilson intervals, and the median detection delay.
"""

from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from nadmon import evaluation as ev
from nadmon.config import PROJECT_DIR

ORDER = [
    "B", "B_ipw_ess",
    "DDM_default", "DDM_tuned", "EDDM_default", "EDDM_tuned", "ADWIN_default", "ADWIN_tuned",
    "HDDM_A_default", "HDDM_A_tuned", "HDDM_W_default", "HDDM_W_tuned",
    "PageHinkley_default", "PageHinkley_tuned",
    "CBPE", "ATC", "OutputKS",
]


def group_of(condition: str) -> str:
    if condition == "no_labels":
        return "no labels"
    return "alert-first" if "alert_first" in condition else "random"


def table(results: pd.DataFrame) -> pd.DataFrame:
    r = results.assign(group=results["condition"].map(group_of))
    rows = []
    for (method, group), g in r.groupby(["method", "group"], sort=False):
        quiet = g[~g["harmful"].astype(bool)]
        harm = g[g["harmful"].astype(bool)]
        fa = int(quiet["any_false_alert"].astype(bool).sum())
        det = int(harm["detected"].astype(bool).sum())
        h1 = quiet[quiet["scenario"] == "H1_fewer_attacks"]
        rare = harm[harm["scenario"].str.endswith("_rare")]
        fa_rate, fa_lo, fa_hi = ev.wilson(fa, len(quiet))
        d_rate, d_lo, d_hi = ev.wilson(det, len(harm))
        rows.append(
            {
                "method": method,
                "labels": group,
                "quiet_streams": len(quiet),
                "false_alarm_rate": fa_rate,
                "false_alarm_lo": fa_lo,
                "false_alarm_hi": fa_hi,
                "false_alarm_H1": float(h1["any_false_alert"].astype(bool).mean()),
                "harmful_streams": len(harm),
                "detection_rate": d_rate,
                "detection_lo": d_lo,
                "detection_hi": d_hi,
                "detection_rare": float(rare["detected"].astype(bool).mean()),
                "median_delay": float(np.nanmedian(harm["detection_delay"]))
                if det else np.nan,
            }
        )
    out = pd.DataFrame(rows)
    out["order"] = out["method"].map({m: i for i, m in enumerate(ORDER)})
    return out.sort_values(["labels", "order"]).drop(columns="order").reset_index(drop=True)


def markdown(t: pd.DataFrame, partition: str, design: str = "D24") -> str:
    def pct(v):
        return "–" if pd.isna(v) else f"{v:.1%}"

    lines = [
        f"# Baselines against Strategy B: February {partition} ({design})",
        "",
        "Stable and harmless streams: S0, H1-H3. Harmful: X1, X2 with rare and gradual "
        "variants. Random labels: nine conditions pooled. 95% Wilson intervals.",
        "",
        "| Labels | Method | False alarms (stable + harmless) | H1 (fewer attacks) | "
        "Harmful detected | Rare attacks detected | Median delay |",
        "|---|---|---|---:|---|---:|---:|",
    ]
    for r in t.itertuples(index=False):
        delay = "–" if pd.isna(r.median_delay) else f"{r.median_delay:g}"
        lines.append(
            f"| {r.labels} | {r.method} | {pct(r.false_alarm_rate)} "
            f"({pct(r.false_alarm_lo)}-{pct(r.false_alarm_hi)}) | {pct(r.false_alarm_H1)} | "
            f"{pct(r.detection_rate)} ({pct(r.detection_lo)}-{pct(r.detection_hi)}) | "
            f"{pct(r.detection_rare)} | {delay} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    partition = sys.argv[1] if len(sys.argv) > 1 else "validation"
    folder = sys.argv[2] if len(sys.argv) > 2 else "baselines"
    out = PROJECT_DIR / "results" / folder / partition
    t = table(pd.read_csv(out / "stream_results.csv.gz"))
    t.to_csv(out / "comparison.csv", index=False, lineterminator="\n")
    design = "D25: detectors on per-class error streams" if folder != "baselines" else "D24"
    (out / "comparison.md").write_text(markdown(t, partition, design), encoding="utf-8")
    print(markdown(t, partition, design))


if __name__ == "__main__":
    main()
