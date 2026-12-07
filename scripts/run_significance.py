"""Paired significance of the controlled test results (RESEARCH_DECISIONS.md D31 b).

Usage (repository root, virtual environment active):

    python scripts/run_significance.py

Reads recorded test results only (no new use of test data): D24 (results/baselines),
D25 (results/baselines_per_class, detectors prefixed pc_), D28 (results/pr_baseline) and
D29 (results/av_monitor). All ran on the same streams; at delay 0 and with alert-first
labels they also share the label draws, so only those conditions are compared.

For each reference monitor (B_ipw_ess and AV_ipw), condition and outcome, every other
monitor is compared on the same streams with an exact McNemar test; Holm correction
within each (reference, condition, outcome) family. Outcomes: detected (harmful
scenarios) and any false alarm (stable and harmless scenarios). Writes
results/significance/mcnemar.csv and summary.md.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from nadmon import significance as sg
from nadmon.config import PROJECT_DIR
from nadmon.provenance import run_metadata

RESULTS = PROJECT_DIR / "results"
OUT = RESULTS / "significance"
CONDITIONS = ("d0_p100", "d0_p50", "d0_p20", "d5_alert_first")
REFERENCES = ("B_ipw_ess", "AV_ipw")
KEY = ["scenario", "stream", "condition"]


def load() -> pd.DataFrame:
    base = pd.read_csv(RESULTS / "baselines/test/stream_results.csv.gz")
    base = base[base["condition"].isin(CONDITIONS)]
    pc = pd.read_csv(RESULTS / "baselines_per_class/test/stream_results.csv.gz")
    pc = pc[pc["condition"].isin(CONDITIONS) & ~pc["method"].isin(["B", "B_ipw_ess"])]
    pc = pc[~pc["method"].isin(["CBPE", "ATC", "OutputKS"])]
    pc = pc.assign(method="pc_" + pc["method"])
    pr = pd.read_csv(RESULTS / "pr_baseline/test/stream_results.csv.gz")
    avm = pd.read_csv(RESULTS / "av_monitor/test/stream_results.csv.gz")
    data = pd.concat([base, pc, pr, avm], ignore_index=True)
    data = data[data["condition"].isin(CONDITIONS)]
    if data.duplicated(KEY + ["method"]).any():
        raise SystemExit("duplicate stream results")
    data["outcome"] = np.where(data["harmful"], data["detected"].astype(bool),
                               data["any_false_alert"].astype(bool))
    return data


def compare(data: pd.DataFrame) -> pd.DataFrame:
    wide = data.pivot_table(index=KEY + ["harmful"], columns="method", values="outcome",
                            aggfunc="first").reset_index()
    rows = []
    for ref in REFERENCES:
        for cond in CONDITIONS:
            for harmful, outcome in ((True, "detected"), (False, "any_false_alarm")):
                sub = wide[(wide["condition"] == cond) & (wide["harmful"] == harmful)]
                fam = []
                for m in sorted(c for c in wide.columns if c not in KEY + ["harmful", ref]):
                    pair = sub[[ref, m]].dropna()
                    if pair.empty:
                        continue
                    a, b = pair[ref].astype(bool), pair[m].astype(bool)
                    n10, n01, p = sg.mcnemar_exact(a, b)
                    fam.append({"reference": ref, "condition": cond, "outcome": outcome,
                                "method": m, "streams": len(pair), "rate_reference": a.mean(),
                                "rate_method": b.mean(), "reference_only": n10,
                                "method_only": n01, "p": p})
                if fam:
                    f = pd.DataFrame(fam)
                    f["p_holm"] = sg.holm(f["p"].to_numpy())
                    rows.append(f)
    return pd.concat(rows, ignore_index=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    table = compare(load())
    table.to_csv(OUT / "mcnemar.csv", index=False, lineterminator="\n", float_format="%.6g")
    lines = ["# Paired McNemar tests on the controlled test grid (D31 b)", "",
             "Written by `scripts/run_significance.py`. Reference better = the reference "
             "monitor detects more (detected) or false-alarms less (any_false_alarm) on the "
             "same streams, Holm-adjusted p < 0.05.", ""]
    for (ref, cond, outcome), f in table.groupby(["reference", "condition", "outcome"],
                                                 sort=False):
        better_det = outcome == "detected"
        sig = f[f["p_holm"] < 0.05]
        if better_det:
            win = sig[sig["rate_reference"] > sig["rate_method"]]["method"].tolist()
            lose = sig[sig["rate_reference"] < sig["rate_method"]]["method"].tolist()
        else:
            win = sig[sig["rate_reference"] < sig["rate_method"]]["method"].tolist()
            lose = sig[sig["rate_reference"] > sig["rate_method"]]["method"].tolist()
        lines.append(f"- **{ref}, {cond}, {outcome}** (rate {f['rate_reference'].iloc[0]:.3f}):"
                     f" significantly better than {len(win)} of {len(f)}; worse than "
                     f"{', '.join(lose) if lose else 'none'}.")
    (OUT / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / "run.json").write_text(json.dumps({**run_metadata()}, indent=2, default=str) + "\n",
                                  encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
