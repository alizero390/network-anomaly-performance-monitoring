"""Doubly robust anytime-valid monitor AV_dr (RESEARCH_DECISIONS.md D32).

Usage (repository root, virtual environment active, raw data and predictions available):

    python scripts/run_av_dr.py calibrate [--quick]   # validation: chooses the cap c,
                                                      # writes configs/av_dr.toml
    python scripts/run_av_dr.py grid --confirm-committed     # February test, new seeds
    python scripts/run_av_dr.py real --confirm-committed     # UNSW, CIC Friday, LUFlow

The predictor m(s) is the isotonic calibrator of the attack probability (as CBPE, D24),
fitted on each detector's validation partition. The cap c is chosen on the February
validation grid only: highest detection of harmful scenarios under alert-first labels with
no alarm on any stable or harmless stream, ties to the smaller c. c = 0 is run as a
diagnostic (it differs from AV_ipw only by a tighter scaling bound). Thresholds are the
D28 values (configs/pr_baseline.toml). The February test grid uses new stream seeds
(salt 5); February, CIC and LUFlow results are indicative only (D32): the clean test is
Kyoto 2006+ (D33). Outputs in results/av_dr/.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import sys
import time
import tomllib
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_baselines as rb  # noqa: E402
import run_baselines_cic as rbc  # noqa: E402
import run_d31 as rd31  # noqa: E402
import run_luflow as rl  # noqa: E402
import run_pr_baseline as rpb  # noqa: E402
from nadmon import anytime_valid as av  # noqa: E402
from nadmon import baselines as bl  # noqa: E402
from nadmon import evaluation as ev  # noqa: E402
from nadmon import experiment as ex  # noqa: E402
from nadmon import frozen  # noqa: E402
from nadmon import labels as lb  # noqa: E402
from nadmon import scenarios as sc  # noqa: E402
from nadmon import strategies as st  # noqa: E402
from nadmon.config import PROJECT_DIR  # noqa: E402
from nadmon.provenance import run_metadata  # noqa: E402

OUT = PROJECT_DIR / "results" / "av_dr"
CONFIG = PROJECT_DIR / "configs" / "av_dr.toml"
CAPS = (0.05, 0.1, 0.2, 0.5)
DIAGNOSTIC_CAPS = (0.0,)
TEST_SALT = 5
G: dict = {}


def q_by_prediction(policy: str) -> dict[int, float]:
    if policy == "alert_first":
        return {0: lb.P_NORMAL, 1: lb.P_ALERT}
    a = int(policy[1:]) / 100
    return {0: a, 1: a}


def dr_runs(m: np.ndarray, caps: dict[str, float]):
    """A runs function (run_pr_baseline format) for AV_dr at the given caps (None: AV_ipw),
    for a stream whose predicted attack chances are ``m``."""
    def runs(y, p, mask_of, n_policies, thr, W, stop):
        out = {}
        for pol, mask in mask_of.items():
            q, q_min = av.labelling_probabilities(p, pol, lb.P_ALERT, lb.P_NORMAL)
            out[pol] = {name: av.av_alarms(y, p, mask, q, q_min, W, thr, stop_when=stop)
                        if c is None else
                        av.av_alarms(y, p, mask, q, q_min, W, thr, stop_when=stop,
                                     attack_chance=m[: len(y)], cap=c,
                                     q_by_prediction=q_by_prediction(pol))
                        for name, c in caps.items()}
        return out
    return runs


def _stream(job: tuple[int, int]) -> list[dict]:
    j, k = job
    s, pool = G["settings"], G["pool"]
    scen = G["scenarios"][j]
    harmful = scen.intended == "harmful"
    rng = ex._stream_rng(s, j, k, salt=G["salt"])
    idx = sc.build_stream(scen, G["index"], rng, s.window_size, s.n_windows, s.onset)
    seed = int(rng.integers(0, 2**31 - 1))
    y, p = pool.y[idx], pool.p[idx]
    conds = G["conditions"]
    masks = {pol: lb.label_mask(len(idx), conds[c].availability, seed=seed + 1000 * (c + 1),
                                mode=conds[c].mode, y_pred=p, p_alert=conds[c].p_alert,
                                p_normal=conds[c].p_normal)
             for pol, c in rb.policies(conds).items()}
    runs = dr_runs(G["m"][idx], G["caps"])(y, p, masks, len(masks), G["thr"], s.window_size,
                                           bl.decided(s.onset, harmful))
    rows = []
    for c, cond in enumerate(conds):
        if G.get("with_b"):  # B_ipw_ess on the same streams and draws, as D24
            counts = lb.cohort_counts(y, p, lb.label_mask(
                len(idx), cond.availability, seed=seed + 1000 * (c + 1), mode=cond.mode,
                y_pred=p, p_alert=cond.p_alert, p_normal=cond.p_normal), s.window_size)
            cohorts, rule = rd31.b_variants(counts, cond, G["cal"], s, "core")["B_ipw_ess"]
            data, times = ex._alarms(st.b_monitor(cohorts, rule))
            rows.append({"scenario": scen.name, "harmful": harmful, "stream": k,
                         "condition": cond.name, "delay": cond.delay, "method": "B_ipw_ess",
                         **ev.score_events(data, times, s.onset, harmful)})
        for method, data in runs[rb.policy_of(cond)].items():
            times = [w + cond.delay for w in data]
            rows.append({"scenario": scen.name, "harmful": harmful, "stream": k,
                         "condition": cond.name, "delay": cond.delay, "method": method,
                         **ev.score_events(data, times, s.onset, harmful)})
    return rows


def run_grid(partition: str, caps: dict, salt: int, out: Path, quick: bool,
             workers: int, with_b: bool = False) -> pd.DataFrame:
    start = time.time()
    scfg = frozen.read_config(rb.STRATEGIES)
    cal = frozen.calibration_from_config(scfg)
    s = frozen.settings_from_config(scfg)
    if quick:
        s = replace(s, n_streams=20)
    val, vscore = rb.load("validation")
    calibrator = bl.fit_calibrator(vscore, val.y)
    if partition == "validation":
        part, score = val, vscore
        _, pool_idx = ex.split_validation(len(part.y), s.seed)
        part, score = part.subset(pool_idx), score[pool_idx]
    else:
        part, score = rb.load("test")
    scenarios = rb.scenarios_for(part, cal)
    G.update(settings=s, thr=rpb.read_thresholds(True, False)["unsw"], pool=part,
             m=calibrator.predict(score), caps=caps, salt=salt, cal=cal, with_b=with_b,
             conditions=ex.label_conditions(s), scenarios=scenarios,
             index=sc.stratum_index(part.strata))
    parts_dir = out / "parts"
    parts_dir.mkdir(parents=True, exist_ok=True)
    tables = []
    with mp.get_context("fork").Pool(workers) as pool:
        for j, scen in enumerate(scenarios):
            path = parts_dir / f"{j:02d}_{scen.name}.csv.gz"
            if path.is_file():
                tables.append(pd.read_csv(path))
                continue
            rows = []
            for r in pool.imap(_stream, [(j, k) for k in range(s.n_streams)], chunksize=4):
                rows += r
            pd.DataFrame(rows).to_csv(path, index=False, lineterminator="\n")
            tables.append(pd.DataFrame(rows))
            print(f"   {scen.name} done", flush=True)
    results = pd.concat(tables, ignore_index=True)
    results.to_csv(out / "stream_results.csv.gz", index=False, lineterminator="\n")
    summary = ev.summarise(results.rename(columns={"method": "strategy"}),
                           ["scenario", "condition", "strategy"])
    summary.to_csv(out / "summary.csv", index=False, lineterminator="\n")
    (out / "run.json").write_text(json.dumps(
        {"partition": partition, "caps": caps, "salt": salt, "quick": quick,
         "streams_per_scenario": s.n_streams, "minutes": round((time.time() - start) / 60, 1),
         **run_metadata()}, indent=2, default=str) + "\n", encoding="utf-8")
    return results


def choose_cap(results: pd.DataFrame) -> tuple[float | None, pd.DataFrame]:
    """D32 rule: highest alert-first detection with no stable/harmless alarm; ties smaller."""
    rows = []
    for c in CAPS:
        r = results[results["method"] == f"AV_dr_c{c:g}"]
        rows.append({"cap": c,
                     "harmless_any_alarm": int(r.loc[~r["harmful"], "any_false_alert"].sum()),
                     "alert_first_detected": r.loc[r["harmful"]
                                                   & (r["condition"] == "d5_alert_first"),
                                                   "detected"].mean()})
    table = pd.DataFrame(rows)
    ok = table[table["harmless_any_alarm"] == 0]
    if ok.empty:
        return None, table
    best = ok["alert_first_detected"].max()
    return float(ok.loc[ok["alert_first_detected"] == best, "cap"].min()), table


def calibrate(args) -> None:
    caps = {f"AV_dr_c{c:g}": c for c in DIAGNOSTIC_CAPS + CAPS}
    out = OUT / ("validation" + ("_quick" if args.quick else ""))
    results = run_grid("validation", caps, 3, out, args.quick, args.workers)
    cap, table = choose_cap(results)
    table.to_csv(out / "cap_choice.csv", index=False, lineterminator="\n")
    print(table.to_string(index=False))
    if cap is None:
        raise SystemExit("No cap keeps every stable and harmless validation stream silent: "
                         "D32 stops here and is reported.")
    if not args.quick:
        CONFIG.write_text(
            "# D32: cap of the doubly robust monitor, chosen on the February validation grid\n"
            "# by scripts/run_av_dr.py calibrate (highest alert-first detection, no stable or\n"
            "# harmless alarm, ties to the smaller cap). Commit before any test run.\n"
            f"cap = {cap!r}\n", encoding="utf-8")
        print(f"Chosen cap {cap}; written to {CONFIG}. Commit it before any test run.")


def read_cap(confirm: bool) -> float:
    if not CONFIG.is_file():
        raise SystemExit("Run the calibrate step first.")
    committed = frozen.committed_unchanged(CONFIG, PROJECT_DIR)
    if committed is False or (committed is None and not confirm):
        raise SystemExit(f"Commit {CONFIG.name} before any test run.")
    return float(tomllib.loads(CONFIG.read_text(encoding="utf-8"))["cap"])


def real(args) -> None:
    cap = read_cap(args.confirm_committed)
    out = OUT / "real"
    if (out / "real.json").is_file():
        raise SystemExit("A D32 real-traffic run already exists: it is run once.")
    caps = {"AV_dr": cap}
    thr = rpb.read_thresholds(True, False)
    scfg = frozen.read_config(rb.STRATEGIES)
    s = frozen.settings_from_config(scfg)
    conds = ex.label_conditions(s)
    out.mkdir(parents=True, exist_ok=True)
    val, vscore = rb.load("validation")
    _, tscore = rb.load("test")
    m = bl.fit_calibrator(vscore, val.y).predict(tscore)
    rpb.natural_unsw(thr["unsw"], s, conds, dr_runs(m, caps)).to_csv(
        out / "natural.csv", index=False, lineterminator="\n")
    for model in ("rf", "hgb"):
        run_dir = rbc.RESULTS / "runs" / f"cic2_{model}"
        v, mon = rbc.load(run_dir, "validation"), rbc.load(run_dir, "monitor")
        m = bl.fit_calibrator(v["AttackProbability"], v["TrueLabel"]).predict(
            mon["AttackProbability"])
        rpb.save(f"cic2_{model}", *rpb.stream_draws(v, mon, thr[f"cic2_{model}"], s, scfg,
                                                    args.draws, conds, dr_runs(m, caps)), out)
        v, mon = rl.validation(model)[rbc.COLUMNS], rl.test_windows(model)
        m = bl.fit_calibrator(v["AttackProbability"], v["TrueLabel"]).predict(
            mon["AttackProbability"])
        rpb.save(f"luflow_{model}", *rpb.stream_draws(v, mon, thr[f"luflow_{model}"], s, scfg,
                                                      args.draws, conds, dr_runs(m, caps)), out)
    (out / "real.json").write_text(json.dumps({"cap": cap, "draws": args.draws,
                                               **run_metadata()}, indent=2, default=str) + "\n",
                                   encoding="utf-8")
    print(f"Done. Outputs in {out}")


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="step", required=True)
    c = sub.add_parser("calibrate")
    c.add_argument("--quick", action="store_true")
    c.add_argument("--workers", type=int, default=2)
    g = sub.add_parser("grid")
    g.add_argument("--workers", type=int, default=2)
    g.add_argument("--confirm-committed", action="store_true")
    r = sub.add_parser("real")
    r.add_argument("--draws", type=int, default=50)
    r.add_argument("--confirm-committed", action="store_true")
    args = parser.parse_args()
    if args.step == "calibrate":
        calibrate(args)
    elif args.step == "grid":
        cap = read_cap(args.confirm_committed)
        out = OUT / "test_new_seeds"
        if (out / "run.json").is_file():
            raise SystemExit("A D32 February test run already exists: it is run once.")
        # AV_ipw and B_ipw_ess on the same new-seed streams, for a paired comparison
        run_grid("test", {"AV_dr": cap, "AV_ipw": None}, TEST_SALT, out, False, args.workers,
                 with_b=True)
        print(f"Done. Outputs in {out}")
    else:
        real(args)


if __name__ == "__main__":
    main()
