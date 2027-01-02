"""Paper 2 on real traffic (RESEARCH_DECISIONS.md D37): the D36 design on the natural
test streams of Paper 1 (Kyoto 2006+, LUFlow, CIC-IDS-2017 Friday).

Usage (repository root, virtual environment active, Paper 1's models and prediction
files present, as for scripts/run_kyoto.py, run_luflow.py and run_pr_baseline.py):

    python scripts/run_paper2_real.py --check          # load everything, run 1 draw, write nothing
    python scripts/run_paper2_real.py --workers 4      # the one D37 run (all six streams)

Per stream: 50 label draws; in each draw every labelling process of D36 draws its labels
and the monitors M0-M6 run (nadmon.paper2.run_stream, configs/paper2_d36.toml unchanged).
The labelling history is the stream's own reference period (Kyoto 2010, LUFlow August
2020, CIC Thursday validation half). Alarms are judged with the D20 rules
(nadmon.natural_bias). Outputs: results/paper2_d37/<stream>/draws.csv.gz, table.csv,
gamma.csv.gz and run.json. Each stream is used once for D37: the script refuses to run a
stream again when its run.json exists. --streams runs only the named streams.
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import argparse  # noqa: E402
import json  # noqa: E402
import multiprocessing as mp  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
import tomllib  # noqa: E402
from dataclasses import replace  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_baselines_cic as rbc  # noqa: E402
import run_kyoto as rk  # noqa: E402
import run_luflow as rl  # noqa: E402
import run_pr_baseline as rpb  # noqa: E402
from nadmon import frozen  # noqa: E402
from nadmon import label_bias as lbs  # noqa: E402
from nadmon import labels as lb  # noqa: E402
from nadmon import natural_bias as nb  # noqa: E402
from nadmon import paper2 as p2  # noqa: E402
from nadmon.config import PROJECT_DIR  # noqa: E402
from nadmon.provenance import run_metadata  # noqa: E402

DESIGNS = {"D37": (PROJECT_DIR / "configs" / "paper2_d36.toml",
                   PROJECT_DIR / "results" / "paper2_d37", "D36"),
           "D38": (PROJECT_DIR / "configs" / "paper2_d38.toml",
                   PROJECT_DIR / "results" / "paper2_d38_real", "D38"),
           "D39": (PROJECT_DIR / "configs" / "paper2_d39.toml",
                   PROJECT_DIR / "results" / "paper2_d39_real", "D39")}
CONFIG, OUT, _ = DESIGNS["D37"]
CONFIGS_USED = (CONFIG, rpb.CONFIG, rk.CONFIG)
DRAWS = 50
SEED_OFFSET = 37000
G: dict = {}


def luflow_test(m: str) -> pd.DataFrame:
    """LUFlow test predictions: the saved file when present (made by the reproduced
    detector where the LUFlow clone is, D37 amendment), else from the model."""
    path = rl.OUT / m / "test_predictions.csv.gz"
    return pd.read_csv(path) if path.is_file() else rl.test_windows(m)


def streams() -> list[tuple[str, callable]]:
    """(name, loader) for the six streams; a loader returns (history, test, thresholds)."""
    pr = tomllib.loads(rpb.CONFIG.read_text(encoding="utf-8"))
    ky = tomllib.loads(rk.CONFIG.read_text(encoding="utf-8"))
    out = []
    for m in ("rf", "hgb"):
        out.append((f"kyoto_{m}", lambda m=m: (rk.validation_frame(m), rk.test_frame(m),
                                               ky[f"{m}_thresholds"])))
        out.append((f"luflow_{m}", lambda m=m: (rl.validation(m), luflow_test(m),
                                                pr[f"luflow_{m}"])))
        run_dir = rbc.RESULTS / "runs" / f"cic2_{m}"
        out.append((f"cic2_{m}", lambda m=m, d=run_dir: (rbc.load(d, "validation"),
                                                         rbc.load(d, "monitor"),
                                                         pr[f"cic2_{m}"])))
    return out


def _init(shared: dict) -> None:
    G.update(shared)


def _draw(d: int) -> tuple[list[dict], list[dict]]:
    p2s, W = G["p2"], G["p2"].window_size
    alarms, errors = p2.run_stream(G["y"], G["p"], G["score"], G["history"],
                                   G["seed"] + SEED_OFFSET + 1000 * d, G["thr"], p2s,
                                   b_inputs=(G["cal"], G["rule_settings"]))
    rows = []
    for (process, monitor), windows in alarms.items():
        cohorts = rbc.one_window_alarms(windows, p2s.delay)
        verdicts = nb.judge_alarms(cohorts, G["full"], G["cal"])
        rows.append({"condition": process, "method": monitor, "draw": d,
                     **nb.score(cohorts, verdicts, G["truth"])})
    for e in errors:
        e["draw"] = d
    return rows, errors


def summarise(draws: pd.DataFrame, n_events: int) -> pd.DataFrame:
    t = (draws.assign(any_false_alarm=draws["false_alarms"] > 0)
         .groupby(["condition", "method"], sort=False)
         .agg(draws=("draw", "size"), event_draws_detected=("events_detected", "sum"),
              any_false_alarm=("any_false_alarm", "mean"),
              mean_false_alarms=("false_alarms", "mean"),
              median_delay=("median_delay", "median"))
         .reset_index())
    t["events"] = n_events
    total = t["draws"] * n_events
    t["detection_rate"] = np.where(total > 0, t["event_draws_detected"] / total.clip(lower=1),
                                   np.nan)
    return t


def prepare(name, loader, s, scfg, p2s):
    val, mon, thr = loader()
    W = p2s.window_size
    yv = val["TrueLabel"].to_numpy(dtype=int)
    cal = lbs.model_reference(frozen.calibration_from_config(scfg), yv,
                              val["Prediction"].to_numpy(dtype=int))
    cal = replace(cal, pi0=float(yv.mean()))
    n, nh = len(mon) // W, len(val) // W
    y = mon["TrueLabel"].to_numpy(dtype=int)[: n * W]
    p = mon["Prediction"].to_numpy(dtype=int)[: n * W]
    score = mon["AttackProbability"].to_numpy(dtype=float)[: n * W]
    history = tuple(val[c].to_numpy()[: nh * W] for c in rbc.COLUMNS)  # y, p, score
    truth = nb.window_truth(y, p, W, cal)
    full = lb.cohort_counts(y, p, np.ones(len(y), dtype=bool), W)
    return dict(y=y, p=p, score=score, history=history, thr={"miss": float(thr["miss"]),
                "fp": float(thr["fp"])}, cal=cal, truth=truth, full=full, p2=p2s,
                seed=s.seed, rule_settings=s), n, nh


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--confirm-committed", action="store_true")
    parser.add_argument("--streams", nargs="+", help="run only these streams, e.g. kyoto_rf")
    parser.add_argument("--design", choices=tuple(DESIGNS), default="D37",
                        help="D37 (D36 settings), D38 (the follow-up) or D39 (published "
                             "comparison methods); all use the same label draws")
    args = parser.parse_args()
    global CONFIG, OUT, CONFIGS_USED
    CONFIG, OUT, settings_design = DESIGNS[args.design]
    CONFIGS_USED = (CONFIG, rpb.CONFIG, rk.CONFIG)
    names = [n for n, _ in streams()]
    chosen = args.streams or names
    if set(chosen) - set(names):
        raise SystemExit(f"unknown streams: {sorted(set(chosen) - set(names))}; known: {names}")
    if not args.check:
        for cfg in CONFIGS_USED:
            committed = frozen.committed_unchanged(cfg, PROJECT_DIR)
            if committed is False:
                raise SystemExit(f"{cfg.name} has uncommitted changes. Commit it first.")
            if committed is None and not args.confirm_committed:
                raise SystemExit(f"Commit {cfg.name}, then run with --confirm-committed.")
        done = [n for n in chosen if (OUT / n / "run.json").is_file()]
        if done:
            raise SystemExit(f"Already run (each stream is used once for {args.design}): {done}")
    p2s, _ = p2.read_settings(CONFIG)
    if p2s.design != settings_design:
        raise SystemExit(f"{CONFIG.name} is not the {args.design} configuration.")
    scfg = frozen.read_config(rbc.STRATEGIES)
    s = frozen.settings_from_config(scfg)
    start, info = time.time(), {}
    method = "fork" if "fork" in mp.get_all_start_methods() else "spawn"
    for name, loader in streams():
        if name not in chosen:
            continue
        print(f"== {name}: loading ...", flush=True)
        shared, n, nh = prepare(name, loader, s, scfg, p2s)
        ev = len(shared["truth"].events)
        print(f"   {n} test windows, {nh} history windows, {ev} harmful events", flush=True)
        if args.check:
            _init(shared)
            rows, errs = _draw(0)
            print(f"   check draw: {len(rows)} monitor results, {len(errs)} refit rows")
            continue
        out = OUT / name
        out.mkdir(parents=True, exist_ok=True)
        rows, errs = [], []
        with mp.get_context(method).Pool(args.workers, initializer=_init,
                                         initargs=(shared,)) as pool:
            for r, e in pool.imap(_draw, range(DRAWS)):
                rows += r
                errs += e
        draws = pd.DataFrame(rows)
        draws.to_csv(out / "draws.csv.gz", index=False, lineterminator="\n")
        summarise(draws, ev).to_csv(out / "table.csv", index=False, lineterminator="\n")
        pd.DataFrame(errs).to_csv(out / "gamma.csv.gz", index=False, lineterminator="\n")
        info[name] = {"test_windows": n, "history_windows": nh, "events": ev,
                      "events_windows": shared["truth"].events}
        (out / "run.json").write_text(json.dumps(
            {"decision": args.design, "stream": name, "draws": DRAWS, **info[name],
             "configs_sha256": {c.name: frozen.config_hash(c) for c in CONFIGS_USED},
             "minutes": round((time.time() - start) / 60, 1), **run_metadata()},
            indent=2, default=str) + "\n", encoding="utf-8")
        print(f"   done ({(time.time() - start) / 60:.0f} min)", flush=True)
    if args.check:
        print("Check finished; nothing written.")
        return
    print(f"Done in {(time.time() - start) / 60:.1f} minutes. Outputs in {OUT}")


if __name__ == "__main__":
    main()
