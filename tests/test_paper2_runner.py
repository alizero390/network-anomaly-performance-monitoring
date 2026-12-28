"""Paper 2 runner (D35): settings file and one synthetic stream."""

from dataclasses import replace

import numpy as np

from nadmon import paper2 as p2
from nadmon.config import PROJECT_DIR


def test_config_matches_the_approved_design():
    s, n_hist = p2.read_settings(PROJECT_DIR / "configs" / "paper2.toml")
    assert s == p2.Settings() and n_hist == 10
    assert list(p2.processes(s)) == ["L1", "L2", "L3", "L4", "L5_g1.25", "L5_g1.5", "L5_g2"]


def test_run_stream_gives_every_monitor_and_error_rows():
    s = replace(p2.Settings(), window_size=1000, capacity=200)
    rng = np.random.default_rng(0)
    n = 20 * 1000
    y = (rng.random(n) < 0.2).astype(int)
    score = np.where(y == 1, rng.beta(6, 1.5, n), rng.beta(1, 12, n))
    p = (score >= 0.5).astype(int)
    hy = y[:5000].copy()
    alarms, errors = p2.run_stream(y, p, score, (hy, p[:5000], score[:5000]), 1,
                                   {"miss": 0.1288, "fp": 0.0332}, s, only=["L1", "L3"])
    monitors = {m for (_, m) in alarms}
    assert monitors == {"M0", "M1", "M2", "M3", "M4_g1.05", "M4_g1.1", "M4_g1.25", "M4_g1.5"}
    assert {e["process"] for e in errors} == {"L1", "L3"}
    assert all(e["gamma_hat"] >= 1 and e["true_gamma"] >= 1 for e in errors)
    # same seed, same result
    again, _ = p2.run_stream(y, p, score, (hy, p[:5000], score[:5000]), 1,
                             {"miss": 0.1288, "fp": 0.0332}, s, only=["L1", "L3"])
    assert again == alarms
