"""Tests for the closed-form propositions (nadmon.theory)."""

from __future__ import annotations

import numpy as np
import pytest

from nadmon import baselines as bl
from nadmon import theory as th

# Frozen February reference (configs/strategies.toml)
PI0, R0, F1_REF = 0.198035, 0.967868, 0.972821


def test_calibrated_f1_agrees_with_the_baselines_module():
    for r, f in [(0.9, 0.01), (R0, 0.0054), (0.5, 0.2)]:
        assert th.calibrated_f1(r, f, PI0) == pytest.approx(
            float(bl.calibrated_f1(np.array([r]), np.array([f]), PI0)[0])
        )


def test_reference_fpr_and_error_rate():
    fpr = th.fpr_from_reference(F1_REF, R0, PI0)
    assert th.calibrated_f1(R0, fpr, PI0) == pytest.approx(F1_REF)
    assert th.error_rate(PI0, R0, fpr) == pytest.approx(0.0107, abs=5e-5)


def test_recall_at_drop_gives_exactly_the_drop():
    fpr = th.fpr_from_reference(F1_REF, R0, PI0)
    r1 = th.recall_at_drop(0.05, R0, fpr, PI0)
    assert th.calibrated_f1(r1, fpr, PI0) == pytest.approx(F1_REF - 0.05)


def test_masking_share_keeps_the_error_rate_at_the_reference():
    fpr = th.fpr_from_reference(F1_REF, R0, PI0)
    r1 = th.recall_at_drop(0.05, R0, fpr, PI0)
    s_star = th.masking_share(PI0, R0, r1, fpr)
    e0 = th.error_rate(PI0, R0, fpr)
    assert th.error_rate(s_star, r1, fpr) == pytest.approx(e0)
    assert th.error_rate(0.9 * s_star, r1, fpr) < e0  # lower share: error rate falls
    assert th.error_rate(1.1 * s_star, r1, fpr) > e0
    assert 0 < s_star < PI0


def test_equivalent_harmless_window_has_the_same_error_rate():
    fpr = th.fpr_from_reference(F1_REF, R0, PI0)
    r1 = th.recall_at_drop(0.05, R0, fpr, PI0)
    s2 = th.equivalent_harmless_share(PI0, r1, R0, fpr)
    assert th.error_rate(s2, R0, fpr) == pytest.approx(th.error_rate(PI0, r1, fpr))
    with pytest.raises(ValueError):
        th.equivalent_harmless_share(0.9, 0.1, R0, fpr)  # would need a share above 1


def test_alert_first_compresses_the_miss_rate_and_ipw_recovers_it():
    for r in (R0, 0.9, 0.8):
        obs = th.observed_miss_rate(r, pa=0.9, pn=0.1)
        assert obs < 1 - r
        assert th.ipw_miss_rate(obs, pa=0.9, pn=0.1) == pytest.approx(1 - r)
    assert th.observed_miss_rate(0.9, pa=0.5, pn=0.5) == pytest.approx(0.1)  # random


def test_masking_needs_miss_rate_above_fpr():
    with pytest.raises(ValueError):
        th.masking_share(0.2, 0.99, 0.95, 0.06)
