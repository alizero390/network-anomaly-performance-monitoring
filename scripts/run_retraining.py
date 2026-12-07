"""Monitoring a self-updating detector on Kyoto 2006+ (RESEARCH_DECISIONS.md D34).

Usage (repository root, virtual environment active, NADMON_KYOTO_DIR set, after
scripts/run_kyoto.py prepare):

    python scripts/run_retraining.py --confirm-committed     # once

A gradient-boosting detector, first trained on a fixed 200,000-record stratified sample of
2006-2009, is retrained before test windows 7, 13, ..., 55 on that sample plus the labels
released so far (rules: unweighted, or weighted by 1/q), or never (rule "none"). The three
most recently released windows are held out as the new model's reference. AV_ipw,
B_ipw_ess and PR_per_class restart at each retrain (AV_ipw: horizon 6, level 0.05/10).
Truth per window: the in-force model's calibrated F1 with all labels against its oracle
reference (all labels on the holdout). Random 20% labels (delay 0) and alert-first labels
(delay 5), 10 label draws with the D33 seeds. Outputs in results/retraining/.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_baselines_cic as rbc  # noqa: E402
import run_d31 as rd31  # noqa: E402
import run_kyoto as rk  # noqa: E402
import train_luflow as tl  # noqa: E402
from nadmon import anytime_valid as av  # noqa: E402
from nadmon import experiment as ex  # noqa: E402
from nadmon import frozen  # noqa: E402
from nadmon import kyoto as ky  # noqa: E402
from nadmon import labels as lb  # noqa: E402
from nadmon import natural_bias as nb  # noqa: E402
from nadmon import retraining as rt  # noqa: E402
from nadmon import sequential_risk as sr  # noqa: E402
from nadmon import strategies as st  # noqa: E402
from nadmon.config import PROJECT_DIR  # noqa: E402
from nadmon.models import MODELS  # noqa: E402
from nadmon.provenance import run_metadata  # noqa: E402

OUT = PROJECT_DIR / "results" / "retraining"
BASE_SIZE = 200_000
PERIOD = 6
HOLDOUT = 3
SEGMENTS = 10
DRAWS = 10
RULES = ("none", "unweighted", "weighted")
CONDITIONS = ("d0_p20", "d5_alert_first")
G: dict = {}


def fit(X, y, weight=None):
    model = MODELS["hgb"](ky.CATEGORICAL, ky.NUMERIC)
    model.fit(X, y, classifier__sample_weight=weight)
    return model


def reference(model, X, y, weight, pi0) -> tuple[ex.Calibration, dict, ex.Calibration]:
    """(monitor calibration, AV thresholds, oracle calibration) of a model on its holdout.
    ``weight`` is 1/q of each labelled holdout record and 0 otherwise."""
    p = model.predict(X).astype(int)
    r = rt.weighted_rates(y, p, weight)
    f1c = rt.calibrated_f1(r["recall"], r["fpr"], pi0)
    cal = ex.Calibration(pi0=pi0, recall=r["recall"], n_min=lb.n_min_for_recall(r["recall"]),
                         reference_f1_calibrated=f1c, reference_f1=f1c)
    o = rt.weighted_rates(y, p, np.ones(len(y)))
    of1 = rt.calibrated_f1(o["recall"], o["fpr"], pi0)
    oracle = ex.Calibration(pi0=pi0, recall=o["recall"], n_min=lb.n_min_for_recall(o["recall"]),
                            reference_f1_calibrated=of1, reference_f1=of1)
    return cal, rt.thresholds(r["recall"], r["fpr"], pi0), oracle


def score(alarms: pd.DataFrame, full, cal, truth) -> dict:
    return nb.score(alarms, nb.judge_alarms(alarms, full, cal), truth)


def run(job: tuple[str, str, int]) -> tuple[list[dict], list[dict]]:
    cond_name, rule, draw = job
    s, W = G["settings"], G["settings"].window_size
    cond, c = G["conditions"][cond_name]
    Xt, yt = G["Xt"], G["yt"]
    win = G["win"]  # test window of each record, counted from 0
    n_w = len(yt) // W
    u = np.random.default_rng(s.seed + 1000 * (c + 1) + draw).random(len(yt))
    q_alert = (lb.P_ALERT, lb.P_NORMAL) if cond.mode == "alert_first" else None
    lab = np.zeros(len(yt), bool)
    q = np.zeros(len(yt))
    model = G["model0"]
    cal, thr, oracle = G["ref0"]
    rows, truth_rows = [], []
    for k in range(SEGMENTS):
        a, b = k * PERIOD, min((k + 1) * PERIOD, n_w)
        t = a
        if k > 0 and rule != "none":
            train_w, hold_w = rt.split_released(rt.released_windows(t, cond.delay), HOLDOUT)
            tr = np.isin(win, train_w) & lab
            ho = np.isin(win, hold_w)
            w_new = 1 / q[tr] if rule == "weighted" else np.ones(tr.sum())
            X = pd.concat([G["Xb"], Xt[tr]], ignore_index=True)
            y = np.concatenate([G["yb"], yt[tr]])
            wt = np.concatenate([np.ones(len(G["yb"])), w_new])
            model = fit(X, y, wt)
            ho_w = np.where(lab[ho], 1 / np.where(lab[ho], q[ho], 1.0), 0.0)
            cal, thr, oracle = reference(model, Xt[ho], yt[ho], ho_w, G["pi0"])
        seg = slice(a * W, b * W)
        p = model.predict(Xt[seg]).astype(int)
        y = yt[seg]
        qs = (np.where(p == 1, *q_alert) if q_alert else np.full(len(p), cond.availability))
        q[seg] = qs
        lab[seg] = u[seg] < qs
        ls = lab[seg]
        q_min = min(q_alert) if q_alert else cond.availability
        full = lb.cohort_counts(y, p, np.ones(len(y), bool), W)
        truth = nb.window_truth(y, p, W, oracle)
        for i, v in enumerate(truth.calibrated):
            truth_rows.append({"condition": cond_name, "rule": rule, "draw": draw, "segment": k,
                               "window": a + i, "calibrated_f1": v,
                               "reference": oracle.reference_f1_calibrated,
                               "harmful": bool(truth.harmful[i])})
        av_w = av.av_alarms(y, p, ls, qs, q_min, W, thr, horizon=b - a,
                            delta=av.DELTA / SEGMENTS)
        pr_w = sr.pr_alarms(y, p, ls, W, "per_class", {"err": 0.5, **thr})
        counts = lb.cohort_counts(y, p, ls, W)
        cohorts, rule_b = rd31.b_variants(counts, cond, cal, s, "core")["B_ipw_ess"]
        mon = st.b_monitor(cohorts, rule_b)
        b_alarms = mon.loc[mon["alarm"], ["first", "last", "available_at"]]
        for name, alarms in (("AV_ipw", rbc.one_window_alarms(av_w, cond.delay)),
                             ("PR_per_class", rbc.one_window_alarms(pr_w, cond.delay)),
                             ("B_ipw_ess", b_alarms)):
            rows.append({"condition": cond_name, "rule": rule, "draw": draw, "segment": k,
                         "method": name, **score(alarms, full, oracle, truth)})
    return rows, truth_rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--confirm-committed", action="store_true")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    if (OUT / "run.json").is_file():
        raise SystemExit("A D34 run already exists: it is run once.")
    script = Path(__file__)
    if frozen.committed_unchanged(script, PROJECT_DIR) is False and not args.confirm_committed:
        raise SystemExit("Commit scripts/run_retraining.py before the run.")
    start = time.time()
    cfg = frozen.read_config(rbc.STRATEGIES)
    s = frozen.settings_from_config(cfg)
    conds = ex.label_conditions(s)
    G["conditions"] = {c.name: (c, i) for i, c in enumerate(conds) if c.name in CONDITIONS}
    G["settings"] = s
    G["pi0"] = float(__import__("tomllib").loads(rk.CONFIG.read_text())["hgb"]["pi0"])
    print("1. Data ...", flush=True)
    pool = pd.read_parquet(rk.prepared_dir() / "train_pool.parquet")
    base = tl.training_sample(pool, n=BASE_SIZE)
    G["Xb"], G["yb"] = base[ky.FEATURES].reset_index(drop=True), base["y"].to_numpy()
    test = rk.windows_of("test")
    G["test"], G["Xt"], G["yt"] = test, test[ky.FEATURES].reset_index(drop=True), \
        test["y"].to_numpy(int)
    G["win"] = (test["window"] - test["window"].min()).to_numpy()
    val = rk.windows_of("validation")
    hold = val[val["window"] >= val["window"].max() - HOLDOUT + 1]
    print("2. Initial model ...", flush=True)
    G["model0"] = fit(G["Xb"], G["yb"])
    G["ref0"] = reference(G["model0"], hold[ky.FEATURES], hold["y"].to_numpy(int),
                          np.ones(len(hold)), G["pi0"])
    jobs = [(c, r, d) for c in CONDITIONS for r in RULES for d in range(DRAWS)]
    print(f"3. {len(jobs)} runs ...", flush=True)
    rows, truth = [], []
    OUT.mkdir(parents=True, exist_ok=True)
    with mp.get_context("fork").Pool(args.workers) as pool_:
        for i, (r, t) in enumerate(pool_.imap_unordered(run, jobs)):
            rows += r
            truth += t
            if (i + 1) % 10 == 0:
                print(f"   {i + 1}/{len(jobs)}", flush=True)
    res = pd.DataFrame(rows)
    res.to_csv(OUT / "segments.csv.gz", index=False, lineterminator="\n")
    pd.DataFrame(truth).to_csv(OUT / "truth.csv.gz", index=False, lineterminator="\n")
    per_run = res.groupby(["condition", "rule", "method", "draw"], as_index=False)[
        ["events", "events_detected", "alarms", "false_alarms", "borderline_alarms"]].sum()
    table = per_run.groupby(["condition", "rule", "method"]).agg(
        events=("events", "mean"), detected=("events_detected", "sum"),
        events_total=("events", "sum"), any_false_alarm=("false_alarms", lambda v: (v > 0).mean()),
        mean_false_alarms=("false_alarms", "mean")).reset_index()
    table["detection_rate"] = table["detected"] / table["events_total"].clip(lower=1)
    table.to_csv(OUT / "table.csv", index=False, lineterminator="\n")
    tr = pd.DataFrame(truth)
    harm = tr.groupby(["condition", "rule"]).harmful.mean().reset_index(name="harmful_share")
    harm.to_csv(OUT / "harm.csv", index=False, lineterminator="\n")
    (OUT / "run.json").write_text(json.dumps(
        {"base_size": BASE_SIZE, "period": PERIOD, "holdout": HOLDOUT, "draws": DRAWS,
         "minutes": round((time.time() - start) / 60, 1), **run_metadata()},
        indent=2, default=str) + "\n", encoding="utf-8")
    print(table.to_string(index=False))
    print(harm.to_string(index=False))


if __name__ == "__main__":
    main()
