"""Closed-form results behind the paper's propositions (error rate versus calibrated F1).

A window is described by the attack share ``s``, the detector's recall ``R`` and its
false-positive rate ``F``. Calibrated F1 fixes the attack share at the reference value
``pi0`` (see :func:`nadmon.baselines.calibrated_f1`), so it depends on ``R`` and ``F``
only; the error rate of the window also depends on ``s``.

Proposition 1 (masking): with ``F`` fixed and the miss rate above the false-positive
rate (``1 - R > F``), the error rate rises with the attack share. So a fall in recall
is hidden from the error rate whenever the attack share falls far enough
(:func:`masking_share`).

Proposition 2 (indistinguishability): for any harmful window (recall ``R1`` below the
reference ``R0``) there is a harmless window (recall ``R0``) with another attack share
and exactly the same error rate (:func:`equivalent_harmless_share`). Under random
labelling the error stream of either window is a sequence of independent Bernoulli draws
with that rate, so every detector that reads only the error stream alarms with the same
probability on both: it misses the harmful change or false-alarms on the harmless one.

Proposition 3 (alert-first labels): when alerts are labelled with probability ``pa``
and other records with ``pn``, the share of misses among labelled attacks is
:func:`observed_miss_rate`, a compressed image of the true miss rate ``1 - R``.
Weighting each labelled record by the inverse of its labelling probability recovers
``1 - R`` (:func:`ipw_miss_rate`).
"""

from __future__ import annotations


def error_rate(s: float, recall: float, fpr: float) -> float:
    """Share of wrong predictions: misses on attacks plus false positives on normal."""
    return s * (1.0 - recall) + (1.0 - s) * fpr


def calibrated_f1(recall: float, fpr: float, pi0: float) -> float:
    """F1 at attack share ``pi0``: 2 pi0 R / (pi0 (1 + R) + (1 - pi0) F)."""
    return 2.0 * pi0 * recall / (pi0 * (1.0 + recall) + (1.0 - pi0) * fpr)


def fpr_from_reference(f1_cal: float, recall: float, pi0: float) -> float:
    """False-positive rate implied by a calibrated F1 and a recall (inverse of the above)."""
    return (2.0 * pi0 * recall / f1_cal - pi0 * (1.0 + recall)) / (1.0 - pi0)


def recall_at_drop(drop: float, recall0: float, fpr: float, pi0: float) -> float:
    """Recall at which calibrated F1 is ``drop`` below its reference value (``fpr`` fixed)."""
    target = calibrated_f1(recall0, fpr, pi0) - drop
    # calibrated F1 = target  <=>  R (2 pi0 - target pi0) = target (pi0 + (1 - pi0) F)
    return target * (pi0 + (1.0 - pi0) * fpr) / (pi0 * (2.0 - target))


def masking_share(s0: float, recall0: float, recall1: float, fpr: float) -> float:
    """Largest attack share at which the error rate with recall ``recall1`` does not
    exceed the reference error rate (share ``s0``, recall ``recall0``), ``fpr`` fixed.

    Requires ``1 - recall1 > fpr``; then the error rate rises with the share, and every
    share at or below this value hides the fall in recall from the error rate.
    """
    if 1.0 - recall1 <= fpr:
        raise ValueError("needs a miss rate above the false-positive rate")
    return s0 * (1.0 - recall0 - fpr) / (1.0 - recall1 - fpr)


def equivalent_harmless_share(s1: float, recall1: float, recall0: float, fpr: float) -> float:
    """Attack share at which a window with recall ``recall0`` has the same error rate as
    a window with share ``s1`` and recall ``recall1`` (``fpr`` fixed)."""
    if 1.0 - recall0 <= fpr:
        raise ValueError("needs a miss rate above the false-positive rate")
    share = (error_rate(s1, recall1, fpr) - fpr) / (1.0 - recall0 - fpr)
    if not 0.0 <= share <= 1.0:
        raise ValueError("no attack share in [0, 1] gives the same error rate")
    return share


def observed_miss_rate(recall: float, pa: float, pn: float) -> float:
    """Share of misses among labelled attacks when alerts are labelled with probability
    ``pa`` and non-alerted records with ``pn`` (detected attacks raise alerts)."""
    missed, detected = (1.0 - recall) * pn, recall * pa
    return missed / (missed + detected)


def ipw_miss_rate(observed: float, pa: float, pn: float) -> float:
    """Miss rate recovered by weighting labelled misses by 1/pn and detected attacks by
    1/pa (the correction of B_ipw)."""
    missed, detected = observed / pn, (1.0 - observed) / pa
    return missed / (missed + detected)
