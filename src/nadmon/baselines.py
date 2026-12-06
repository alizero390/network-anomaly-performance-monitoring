"""Published baselines for the comparison with Strategy B (RESEARCH_DECISIONS.md D24).

Two groups:

- **Label-based drift detectors** from ``river`` (DDM, EDDM, ADWIN, HDDM_A, HDDM_W,
  Page-Hinkley). They read the stream of errors of the *labelled* records (1 = the
  detector's prediction was wrong), in record order, at the moment each window's labels
  are released. They get exactly the label draws Strategy B gets.
- **Label-free estimators** from the frozen model's attack probabilities: CBPE
  (confidence-based performance estimation), ATC (average thresholded confidence) and
  output drift (KS test on the attack probabilities).

An alarm is a pair (data window, time raised), scored with
:func:`nadmon.evaluation.score_events` exactly as for Strategy B. Windows are numbered
from 0, as in :mod:`nadmon.labels`.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
from river import drift
from river.drift import binary
from scipy import stats
from sklearn.isotonic import IsotonicRegression

from nadmon import strategies as st

# ----------------------------------------------------------------------------
# Label-based drift detectors
# ----------------------------------------------------------------------------


@dataclass(frozen=True)
class DetectorSpec:
    """A river detector with one sensitivity parameter.

    ``grid`` runs from the most sensitive value to the least sensitive one and contains
    the library ``default`` with values on both sides of it.
    """

    name: str
    make: Callable[[float], object]
    parameter: str
    default: float
    grid: tuple[float, ...]


DETECTORS: dict[str, DetectorSpec] = {
    spec.name: spec
    for spec in (
        # Drift when error rate + std exceeds its minimum by drift_threshold std's.
        DetectorSpec(
            "DDM",
            lambda v: binary.DDM(warning_threshold=min(2.0, v - 0.5), drift_threshold=v),
            "drift_threshold",
            3.0,
            (2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 15.0, 20.0),
        ),
        # Drift when the distance between errors shrinks below beta of its maximum.
        DetectorSpec(
            "EDDM",
            lambda v: binary.EDDM(alpha=max(0.95, v + 0.01), beta=v),
            "beta",
            0.9,
            (0.94, 0.92, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2),
        ),
        # Drift when two sub-windows differ with confidence delta (smaller = stricter).
        DetectorSpec(
            "ADWIN",
            lambda v: drift.ADWIN(delta=v),
            "delta",
            0.002,
            (0.1, 0.05, 0.02, 0.01, 0.005, 0.002, 1e-3, 1e-4, 1e-5, 1e-6, 1e-8, 1e-10, 1e-12),
        ),
        DetectorSpec(
            "HDDM_A",
            lambda v: binary.HDDMA(drift_confidence=v, warning_confidence=max(2 * v, 0.005)),
            "drift_confidence",
            0.001,
            (0.1, 0.05, 0.02, 0.01, 0.005, 0.001, 1e-4, 1e-5, 1e-6, 1e-8, 1e-10, 1e-12, 1e-15),
        ),
        DetectorSpec(
            "HDDM_W",
            lambda v: binary.HDDMW(drift_confidence=v, warning_confidence=max(2 * v, 0.005)),
            "drift_confidence",
            0.001,
            (0.1, 0.05, 0.02, 0.01, 0.005, 0.001, 1e-4, 1e-5, 1e-6, 1e-8, 1e-10, 1e-12, 1e-15),
        ),
        # Cumulative deviation from the mean beyond threshold (mode "both", the default).
        DetectorSpec(
            "PageHinkley",
            lambda v: drift.PageHinkley(threshold=v),
            "threshold",
            50.0,
            (5.0, 10.0, 20.0, 30.0, 50.0, 100.0, 200.0, 400.0, 800.0, 1600.0, 3200.0, 6400.0),
        ),
    )
}


def error_stream_alarms(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    labelled: np.ndarray,
    delay: int,
    window_size: int,
    detector: object,
    stop_when: Callable[[int], bool] | None = None,
) -> tuple[list[int], list[int]]:
    """Feed the errors of the labelled records to ``detector``, window by window.

    Window ``w``'s labels are released at window ``w + delay`` (as for Strategy B); its
    labelled records are read in record order. A drift signal while reading window ``w``
    is one alarm on data window ``w`` raised at ``w + delay`` (at most one per window);
    the detector then continues as river resets it.

    ``stop_when(w)`` is asked after each alarm; if it returns True, reading stops (the
    stream's score is decided, e.g. the first alarm after the onset). Later alarms are
    then not counted.

    Returns (alarm data windows, alarm times).
    """
    n = len(y_true) // window_size
    errors = np.asarray(y_true[: n * window_size]) != np.asarray(y_pred[: n * window_size])
    lab = np.asarray(labelled[: n * window_size], dtype=bool)
    data, times = [], []
    for w in range(n):
        sl = slice(w * window_size, (w + 1) * window_size)
        fired = False
        for e in errors[sl][lab[sl]]:
            detector.update(int(e))
            if detector.drift_detected:
                fired = True
        if fired:
            data.append(w)
            times.append(w + delay)
            if stop_when is not None and stop_when(w):
                break
    return data, times


def per_class_alarms(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    labelled: np.ndarray,
    delay: int,
    window_size: int,
    make_detector: Callable[[], object],
    stop_when: Callable[[int], bool] | None = None,
) -> tuple[list[int], list[int]]:
    """D25: one detector on the miss stream, one on the false-positive stream.

    The miss stream is the labelled attacks (1 = attack predicted normal); the
    false-positive stream is the labelled normal records (1 = normal predicted attack).
    Each gets a fresh detector from ``make_detector`` and is read exactly as in
    :func:`error_stream_alarms` (same order, same release times). An alarm on either
    stream is an alarm on its window, counted once per window. With ``stop_when``, the
    merged alarms are cut after the first window where it returns True, so scoring
    matches a single detector stopped at the same point.

    Returns (alarm data windows, alarm times).
    """
    lab = np.asarray(labelled, dtype=bool)
    attack = np.asarray(y_true) == 1
    windows: set[int] = set()
    for mask in (lab & attack, lab & ~attack):
        data, _ = error_stream_alarms(
            y_true, y_pred, mask, delay, window_size, make_detector(), stop_when
        )
        windows.update(data)
    data = []
    for w in sorted(windows):
        data.append(w)
        if stop_when is not None and stop_when(w):
            break
    return data, [w + delay for w in data]


def decided(onset: int, harmful: bool) -> Callable[[int], bool]:
    """Stopping rule for scoring: the first alarm on a harmless stream already makes it a
    false alert; on a harmful stream the first alarm at or after the onset is the
    detection (earlier alarms are false alerts and are kept)."""
    return (lambda w: w >= onset) if harmful else (lambda w: True)


def stable_alarm_rate(alarm_lists: Sequence[Sequence[int]]) -> float:
    """Share of (stable) streams with at least one alarm."""
    return float(np.mean([len(a) > 0 for a in alarm_lists])) if alarm_lists else float("nan")


def pick_sensitivity(rates: Sequence[float], grid: Sequence[float], target: float = 0.05):
    """Most sensitive grid value whose stable-stream alarm rate is at most ``target``.

    ``rates[i]`` belongs to ``grid[i]`` (most sensitive first). Returns (value, met):
    if no value meets the target, the least sensitive value and ``False``.
    """
    for value, rate in zip(grid, rates, strict=True):
        if rate <= target:
            return float(value), True
    return float(grid[-1]), False


# ----------------------------------------------------------------------------
# Alarm rule shared by the label-free estimators
# ----------------------------------------------------------------------------


def rule_alarms(degraded: np.ndarray, consecutive: int = 2, rearm: int = 2) -> list[int]:
    """Strategy B's alarm rule on a per-window flag: alarm when ``consecutive`` windows
    in a row are degraded; after an alarm, ``rearm`` healthy windows in a row are needed
    before the next one. Returns the alarm windows."""
    out, run, healthy, armed = [], 0, 0, True
    for i, d in enumerate(np.asarray(degraded, dtype=bool)):
        if d:
            run, healthy = run + 1, 0
        else:
            run, healthy = 0, healthy + 1
            if not armed and healthy >= rearm:
                armed = True
        if armed and run >= consecutive:
            out.append(i)
            armed, run = False, 0
    return out


def calibrated_f1(recall: np.ndarray, fpr: np.ndarray, pi0: float) -> np.ndarray:
    """F1 with precision computed at the reference attack share ``pi0`` (Siblini 2020)."""
    recall, fpr = np.asarray(recall, dtype=float), np.asarray(fpr, dtype=float)
    with np.errstate(invalid="ignore", divide="ignore"):
        precision = recall * pi0 / (recall * pi0 + fpr * (1 - pi0))
        return 2 * precision * recall / (precision + recall)


# ----------------------------------------------------------------------------
# CBPE: confidence-based performance estimation
# ----------------------------------------------------------------------------


def fit_calibrator(score: np.ndarray, y: np.ndarray) -> IsotonicRegression:
    """Isotonic map from the attack probability to the chance of being an attack."""
    iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip")
    iso.fit(np.asarray(score, dtype=float), np.asarray(y, dtype=float))
    return iso


def cbpe_windows(
    calibrated: np.ndarray, y_pred: np.ndarray, window_size: int, pi0: float
) -> np.ndarray:
    """Estimated calibrated F1 per window from calibrated attack probabilities.

    Expected confusion counts: a predicted attack contributes c to TP and 1 - c to FP,
    a predicted normal record c to FN and 1 - c to TN (c = calibrated probability).
    """
    n = len(calibrated) // window_size
    c = np.asarray(calibrated[: n * window_size], dtype=float).reshape(n, window_size)
    p = np.asarray(y_pred[: n * window_size]).reshape(n, window_size) == 1
    tp, fp = (c * p).sum(1), ((1 - c) * p).sum(1)
    fn, tn = (c * ~p).sum(1), ((1 - c) * ~p).sum(1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return calibrated_f1(tp / (tp + fn), fp / (fp + tn), pi0)


# ----------------------------------------------------------------------------
# ATC: average thresholded confidence (Garg et al. 2022)
# ----------------------------------------------------------------------------


def confidence(score: np.ndarray) -> np.ndarray:
    """Probability of the predicted class (maximum class probability)."""
    s = np.asarray(score, dtype=float)
    return np.maximum(s, 1 - s)


def atc_threshold(conf: np.ndarray, correct: np.ndarray) -> float:
    """Threshold t with share(conf > t) equal to the accuracy on the reference data."""
    acc = float(np.mean(correct))
    return float(np.quantile(np.asarray(conf, dtype=float), 1 - acc))


def atc_windows(conf: np.ndarray, threshold: float, window_size: int) -> np.ndarray:
    """Estimated accuracy per window: share of records with confidence above t."""
    n = len(conf) // window_size
    return (np.asarray(conf[: n * window_size]).reshape(n, window_size) > threshold).mean(1)


# ----------------------------------------------------------------------------
# Output drift: KS test on the attack probabilities (Rabanser et al. 2019)
# ----------------------------------------------------------------------------


def ks_windows(score: np.ndarray, reference: np.ndarray, window_size: int) -> np.ndarray:
    """KS statistic of each window's attack probabilities against the reference."""
    n = len(score) // window_size
    ref = np.sort(np.asarray(reference, dtype=float))
    s = np.asarray(score[: n * window_size], dtype=float).reshape(n, window_size)
    return np.array([stats.ks_2samp(row, ref, method="asymp").statistic for row in s])


def threshold_alarms(values: np.ndarray, threshold: float, consecutive: int = 2) -> list[int]:
    """Warnings when ``values >= threshold`` in ``consecutive`` windows (Strategy A's rule)."""
    return st.a_warnings(values, threshold, consecutive)


def calibrate_threshold(stable: Sequence[np.ndarray], target: float = 0.05) -> float:
    """Smallest threshold with at most ``target`` of stable streams warning (rule D10)."""
    return st.calibrate_q(stable, target, 2)
