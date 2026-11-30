"""Alarm explanations and labelling checks (build step M4)."""

from dataclasses import replace

import numpy as np
import pytest

from nadmon_service.config import ServiceConfig, from_toml
from nadmon_service.engine import Monitor

W = 1000
CATS = ("Exploits", "Fuzzers", "Generic")
BASE = ServiceConfig(
    detector_id="t",
    attack_share=0.2,
    reference_f1_calibrated=0.957,
    reference_recall=0.95,
    n_min=20,
    m_min=100,
    max_span=5,
    drop=0.05,
    consecutive=2,
    rearm=2,
    window_size=W,
    label_delay=0,
    reference_categories=(("Exploits", 0.2, 0.95), ("Fuzzers", 0.1, 0.6), ("Generic", 0.7, 1.0)),
)


def _run(cfg, harm, n=20, onset=10, p_alert=1.0, p_normal=1.0, seed=0, n_windows=None):
    """Synthetic stream; after the onset either more Fuzzers (missed) or more false positives."""
    rng = np.random.default_rng(seed)
    mon = Monitor(cfg)
    for w in range(n_windows or n):
        after = w >= onset
        y = (rng.random(W) < 0.2).astype(int)
        mix = [0.2, 0.6, 0.2] if (after and harm == "fuzzers") else [0.2, 0.1, 0.7]
        cat = rng.choice(CATS, W, p=mix)
        recall = np.select([cat == "Fuzzers", cat == "Exploits"], [0.6, 0.95], 1.0)
        fpr = 0.06 if (after and harm == "fp") else 0.005
        p = np.where(y == 1, rng.random(W) < recall, rng.random(W) < fpr).astype(int)
        ids = [f"{w}-{i}" for i in range(W)]
        mon.add_window(w, list(zip(ids, p.tolist(), strict=True)))
        keep = rng.random(W) < np.where(p == 1, p_alert, p_normal)
        mon.add_labels(
            [
                {
                    "id": ids[i],
                    "label": int(y[i]),
                    "source": "alert" if p[i] else "audit",
                    "category": str(cat[i]) if y[i] else None,
                }
                for i in np.flatnonzero(keep)
            ]
        )
    mon.release(mon.last_window)
    return mon


def test_reference_fpr_matches_validation():
    text = open("configs/strategies.toml", encoding="utf-8").read()
    cfg = from_toml(text + '\n[service]\ndetector_id = "x"\nlabel_delay = 5\n')
    assert cfg.reference_fpr == pytest.approx(0.00542, abs=1e-5)


def test_missed_attacks_alarm_names_fuzzers():
    mon = _run(BASE, "fuzzers")
    alarm = mon.alarms()[0]
    assert alarm["cause"] == "missed_attacks"
    assert alarm["recall"] < BASE.reference_recall - BASE.drop
    top = alarm["categories"][0]
    assert top["category"] == "Fuzzers"
    assert top["share"] > 0.4 and top["reference_share"] == pytest.approx(0.1)
    assert top["reference_recall"] == pytest.approx(0.6)
    assert "Most missed attacks are Fuzzers" in alarm["summary"]
    assert len(alarm["cohorts"]) == BASE.consecutive


def test_false_positive_burst_alarm():
    alarm = _run(BASE, "fp").alarms()[0]
    assert alarm["cause"] == "false_positive_burst"
    assert alarm["fpr"] > 2 * BASE.reference_fpr
    assert alarm["summary"].startswith("False-positive burst")


def test_weighted_categories_under_alert_first_labels():
    cfg = replace(BASE, labelling="alert_first", p_alert=0.9, p_normal=0.3)
    mon = _run(cfg, "fuzzers", p_alert=0.9, p_normal=0.3)
    alarm = mon.alarms()[0]
    fuzzers = next(c for c in alarm["categories"] if c["category"] == "Fuzzers")
    # weighting restores the true Fuzzers recall (0.6), which labelled-only counts overstate
    assert fuzzers["recall"] == pytest.approx(0.6, abs=0.08)
    assert mon.status()["labelling"]["warnings"] == []


def test_labelling_warnings():
    # alert-first labels, config says random
    mon = _run(BASE, None, p_alert=0.9, p_normal=0.1)
    codes = [w["code"] for w in mon.status()["labelling"]["warnings"]]
    assert "labels_look_alert_first" in codes
    # declared audit rate lower than the real one: the dangerous direction
    cfg = replace(BASE, labelling="alert_first", p_alert=0.9, p_normal=0.1)
    mon = _run(cfg, None, p_alert=0.9, p_normal=0.2)
    lab = mon.status()["labelling"]
    assert lab["observed"]["p_normal"] == pytest.approx(0.2, abs=0.02)
    assert [w["code"] for w in lab["warnings"]] == ["audit_rate_above_declared"]
    # declared higher than real: only information
    mon = _run(replace(cfg, p_normal=0.3), None, p_alert=0.9, p_normal=0.1)
    levels = {w["code"]: w["level"] for w in mon.status()["labelling"]["warnings"]}
    assert levels.get("audit_rate_below_declared") == "info"
    # audit below the minimum 100 / (800 x 5) = 2.5%
    mon = _run(replace(cfg, p_normal=0.01), None, p_alert=0.9, p_normal=0.01)
    lab = mon.status()["labelling"]
    assert lab["minimum_audit_rate"] == pytest.approx(0.025, abs=0.003)
    assert "audit_rate_below_minimum" in [w["code"] for w in lab["warnings"]]


def test_no_warnings_without_enough_data():
    mon = _run(BASE, None, p_alert=0.9, p_normal=0.1, n_windows=1)
    assert mon.status()["labelling"]["warnings"] == []


def test_reference_categories_are_read_and_normalised():
    text = open("configs/strategies.toml", encoding="utf-8").read()
    text += (
        '\n[reference.categories]\n"Generic" = { share = 6, recall = 1.0 }\n'
        '"Fuzzers" = { share = 2, recall = 0.6 }\n'
        '\n[service]\ndetector_id = "x"\nlabel_delay = 5\n'
    )
    cfg = from_toml(text)
    assert cfg.reference_categories == (("Fuzzers", 0.25, 0.6), ("Generic", 0.75, 1.0))
