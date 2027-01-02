"""D37 runner: one synthetic natural stream through prepare, a draw and the summary."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import run_paper2_real as r  # noqa: E402
import run_baselines_cic as rbc  # noqa: E402
from dataclasses import replace  # noqa: E402
from nadmon import frozen  # noqa: E402
from nadmon import paper2 as p2  # noqa: E402


def _frame(n_windows, W, seed, drop_from=None):
    rng = np.random.default_rng(seed)
    n = n_windows * W
    y = (rng.random(n) < 0.3).astype(int)
    score = np.where(y == 1, rng.beta(6, 1.5, n), rng.beta(1, 12, n))
    if drop_from is not None:  # a harmful change: many attacks scored low
        late = (np.arange(n) >= drop_from * W) & (y == 1) & (rng.random(n) < 0.5)
        score[late] = rng.beta(1, 12, late.sum())
    return pd.DataFrame({"TrueLabel": y, "Prediction": (score >= 0.5).astype(int),
                         "AttackProbability": score})


def test_prepare_draw_and_summary():
    W = 1000
    val, mon = _frame(6, W, 101), _frame(24, W, 102, drop_from=16)
    thr = {"miss": 0.12, "fp": 0.03}
    scfg = frozen.read_config(rbc.STRATEGIES)
    s = frozen.settings_from_config(scfg)
    p2s = replace(p2.Settings(), window_size=W, capacity=200, design="D36")
    shared, n, nh = r.prepare("demo", lambda: (val, mon, thr), s, scfg, p2s)
    assert (n, nh) == (24, 6) and len(shared["truth"].events) >= 1
    r._init(shared)
    rows, errs = r._draw(0)
    table = r.summarise(pd.DataFrame(rows), len(shared["truth"].events))
    assert set(table["method"]) >= {"M0", "M1", "M3", "M5", "M6"}
    assert table["detection_rate"].between(0, 1).all() and errs
    m0 = table[(table.condition == "L1") & (table.method == "M0")].iloc[0]
    assert m0["any_false_alarm"] == 0


def test_d39_draw_includes_b2_with_paper1_rule():
    W = 1000
    val, mon = _frame(6, W, 101), _frame(24, W, 102, drop_from=16)
    thr = {"miss": 0.12, "fp": 0.03}
    scfg = frozen.read_config(rbc.STRATEGIES)
    s = frozen.settings_from_config(scfg)
    p2s = replace(p2.Settings(), window_size=W, capacity=200, design="D39")
    shared, _, _ = r.prepare("demo", lambda: (val, mon, thr), s, scfg, p2s)
    r._init(shared)
    rows, _ = r._draw(0)
    table = r.summarise(pd.DataFrame(rows), len(shared["truth"].events))
    assert set(table["method"]) == {"M0", "M1", "M5", "M6", "B1", "B2", "B3"}
