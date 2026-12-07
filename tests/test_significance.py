"""Tests for paired significance tests (D31 b)."""

import numpy as np
import pytest

from nadmon import significance as sg


def test_mcnemar_exact_counts_and_p():
    a = np.array([1, 1, 1, 0, 0, 1], bool)
    b = np.array([1, 0, 0, 0, 1, 1], bool)
    n10, n01, p = sg.mcnemar_exact(a, b)
    assert (n10, n01) == (2, 1)
    assert p == pytest.approx(1.0)
    n10, n01, p = sg.mcnemar_exact(np.ones(20, bool), np.zeros(20, bool))
    assert (n10, n01) == (20, 0) and p == pytest.approx(2 * 0.5**20)
    assert sg.mcnemar_exact(np.ones(5, bool), np.ones(5, bool))[2] == 1.0
    with pytest.raises(ValueError):
        sg.mcnemar_exact(np.ones(3, bool), np.ones(4, bool))


def test_holm_adjustment():
    adj = sg.holm(np.array([0.01, 0.04, 0.03]))
    assert adj.tolist() == pytest.approx([0.03, 0.06, 0.06])
    assert (sg.holm(np.array([0.5, 0.9])) <= 1).all()
