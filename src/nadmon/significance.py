"""Paired significance tests between monitors on the same streams (D31 b)."""

from __future__ import annotations

import numpy as np
from scipy.stats import binom


def mcnemar_exact(a: np.ndarray, b: np.ndarray) -> tuple[int, int, float]:
    """Exact two-sided McNemar test of paired binary outcomes.

    Returns (n10, n01, p): n10 = pairs with a true and b false, n01 the reverse, and the
    exact binomial p-value of the discordant pairs (1.0 when there are none).
    """
    a, b = np.asarray(a, dtype=bool), np.asarray(b, dtype=bool)
    if a.shape != b.shape:
        raise ValueError("outcomes must be paired")
    n10, n01 = int((a & ~b).sum()), int((~a & b).sum())
    n = n10 + n01
    if n == 0:
        return n10, n01, 1.0
    return n10, n01, float(min(1.0, 2 * binom.cdf(min(n10, n01), n, 0.5)))


def holm(p: np.ndarray) -> np.ndarray:
    """Holm-adjusted p-values (family-wise error control)."""
    p = np.asarray(p, dtype=float)
    m = len(p)
    order = np.argsort(p)
    adj = np.empty(m)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, (m - rank) * p[i])
        adj[i] = min(1.0, running)
    return adj
