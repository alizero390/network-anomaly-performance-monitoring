"""Alarm explanations and labelling-rate checks (build step M4; API_DESIGN_SPEC.md S6, S7).

Explaining an alarm (S7). The cohorts that raised it are combined; their recall and
false-positive rate are compared with validation, and the cause is named with the
thesis rules (``nadmon.window_attribution.cause``, Paper 1): missed attacks, a
false-positive burst, or neither alone (attack-share effect). When labels carry an
attack category, the categories are listed with their share of the cohort's attacks and
their recall, next to the validation values: on UNSW-NB15 most drops in recall come from
a change of this mix (thesis Section 6.3).

Checking the labelling (S6). From the counts frozen at release the service knows, per
window, how many records were flagged and unflagged and how many of each got a label.
The observed rates are compared with the declared ones and with the minimum audit rate
m_min / (unflagged records per window x max_span) (thesis Section 8.2.4).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from nadmon import window_attribution as wa

if TYPE_CHECKING:
    from nadmon_service.engine import Monitor

RECENT_WINDOWS = 20  # labelling rates are checked on the last released windows
MIN_FLAGGED = 200  # enough records for a rate to be worth checking
MIN_UNFLAGGED = 1000
TOLERANCE = 1.25  # observed audit rate this much above declared: warning

CAUSE_TEXT = {
    "missed_attacks": "missed attacks",
    "false_positive_burst": "false-positive burst",
    "attack_share_effect": "no single cause (recall and false-positive rate both near normal)",
}


def _rates(tp: float, fp: float, fn: float, tn: float) -> tuple[float, float]:
    recall = tp / (tp + fn) if tp + fn > 0 else float("nan")
    fpr = fp / (fp + tn) if fp + tn > 0 else float("nan")
    return recall, fpr


def _alarm_cohorts(cohorts: pd.DataFrame, index: int, need: int) -> pd.DataFrame:
    """The last ``need`` judged cohorts up to and including the alarming one."""
    judged = cohorts.iloc[: index + 1]
    judged = judged[judged["eligible_eval"]]
    return judged.tail(need)


def _category_table(monitor: Monitor, first: int, last: int) -> list[dict]:
    """Attack categories of the labelled attacks in windows first..last (weighted)."""
    cfg = monitor.config
    w_f = 1 / cfg.p_alert if cfg.weighted else 1.0
    w_u = 1 / cfg.p_normal if cfg.weighted else 1.0
    caught: dict[str, float] = {}
    missed: dict[str, float] = {}
    for w in range(first, last + 1):
        counts = monitor.released.get(w)
        if counts is None:
            continue
        for name, (flagged, unflagged) in counts.categories.items():
            caught[name] = caught.get(name, 0.0) + flagged * w_f
            missed[name] = missed.get(name, 0.0) + unflagged * w_u
    total = sum(caught.values()) + sum(missed.values())
    if total == 0:
        return []
    reference = {name: (share, recall) for name, share, recall in cfg.reference_categories}
    rows = []
    for name in set(caught) | set(missed):
        attacks = caught.get(name, 0.0) + missed.get(name, 0.0)
        ref_share, ref_recall = reference.get(name, (None, None))
        rows.append(
            {
                "category": name,
                "share": attacks / total,
                "reference_share": ref_share,
                "recall": caught.get(name, 0.0) / attacks if attacks else None,
                "reference_recall": ref_recall,
                "missed": missed.get(name, 0.0),
            }
        )
    return sorted(rows, key=lambda r: (-r["missed"], r["category"]))


def explain_alarms(monitor: Monitor) -> list[dict]:
    cohorts = monitor.cohorts()
    if cohorts.empty:
        return []
    cfg = monitor.config
    refs = wa.References(
        pi0=cfg.attack_share,
        recall=cfg.reference_recall,
        fpr=cfg.reference_fpr,
        f1_calibrated=cfg.reference_f1_calibrated,
        n_min=0,  # the cohorts of an alarm are eligible by definition
        drop=cfg.drop,
    )
    out = []
    for index in np.flatnonzero(cohorts["alarm"].to_numpy()):
        run = _alarm_cohorts(cohorts, int(index), cfg.consecutive)
        sums = run[["tp", "fp", "fn", "tn"]].sum()
        recall, fpr = _rates(*(float(sums[c]) for c in ("tp", "fp", "fn", "tn")))
        cause = wa.cause(1, recall, fpr, refs)
        row = cohorts.iloc[int(index)]
        first, last = int(run["first"].min()), int(run["last"].max())
        categories = _category_table(monitor, first, last)
        out.append(
            {
                "raised_at": int(row["available_at"]),
                "first": int(row["first"]),
                "last": int(row["last"]),
                "value": float(row["value"]),
                "cohorts": [
                    [int(a), int(b)] for a, b in zip(run["first"], run["last"], strict=True)
                ],
                "recall": recall,
                "fpr": fpr,
                "reference_recall": cfg.reference_recall,
                "reference_fpr": cfg.reference_fpr,
                "cause": cause,
                "categories": categories,
                "summary": _summary(cause, recall, fpr, cfg, categories),
            }
        )
    return out


def _summary(cause, recall, fpr, cfg, categories) -> str:
    text = (
        f"{CAUSE_TEXT[cause].capitalize()}: recall {recall:.3f} (validation "
        f"{cfg.reference_recall:.3f}), false-positive rate {fpr:.2%} (validation "
        f"{cfg.reference_fpr:.2%})."
    )
    if cause == "missed_attacks" and categories and categories[0]["missed"] > 0:
        top = categories[0]
        text += f" Most missed attacks are {top['category']}: {top['share']:.0%} of attacks"
        if top["reference_share"] is not None:
            text += f" (validation {top['reference_share']:.0%})"
        if top["recall"] is not None:
            text += f", recall {top['recall']:.2f}"
            if top["reference_recall"] is not None:
                text += f" (validation {top['reference_recall']:.2f})"
        text += "."
    return text


def labelling_check(monitor: Monitor) -> dict:
    """Observed labelling rates on recent released windows, with warnings (S6)."""
    cfg = monitor.config
    recent = sorted(monitor.released)[-RECENT_WINDOWS:]
    flagged = sum(monitor.released[w].flagged for w in recent)
    unflagged = sum(monitor.released[w].records - monitor.released[w].flagged for w in recent)
    lab_f = sum(monitor.released[w].labelled_flagged for w in recent)
    lab_u = sum(monitor.released[w].labelled_unflagged for w in recent)
    p_alert = lab_f / flagged if flagged else None
    p_normal = lab_u / unflagged if unflagged else None
    unflagged_per_window = unflagged / len(recent) if recent else 0
    minimum = (
        min(1.0, cfg.m_min / (unflagged_per_window * cfg.max_span))
        if unflagged_per_window
        else None
    )
    result = {
        "policy": cfg.labelling,
        "declared": {"p_alert": cfg.p_alert, "p_normal": cfg.p_normal} if cfg.weighted else None,
        "observed": {"p_alert": p_alert, "p_normal": p_normal, "windows": len(recent)},
        "minimum_audit_rate": minimum,
    }
    warnings: list[dict] = []
    enough = flagged >= MIN_FLAGGED and unflagged >= MIN_UNFLAGGED
    if enough and not cfg.weighted and p_alert > 2 * max(p_normal, 1e-12):
        warnings.append(
            {
                "level": "warning",
                "code": "labels_look_alert_first",
                "message": (
                    f"Alerts are labelled far more often ({p_alert:.0%}) than other records "
                    f"({p_normal:.1%}), but the config says labelling is random. Without "
                    "weights this makes a healthy detector look broken (thesis Chapter 8). "
                    "Register the detector with labelling = alert_first and these rates."
                ),
            }
        )
    if enough and cfg.weighted and p_normal > TOLERANCE * cfg.p_normal:
        warnings.append(
            {
                "level": "warning",
                "code": "audit_rate_above_declared",
                "message": (
                    f"Unflagged records are labelled at {p_normal:.1%}, more than the declared "
                    f"{cfg.p_normal:.1%}. The weights are then too large and can cause false "
                    "alarms (thesis Section 8.4.4). Correct p_normal in the config."
                ),
            }
        )
    if enough and cfg.weighted and p_normal < cfg.p_normal / TOLERANCE:
        warnings.append(
            {
                "level": "info",
                "code": "audit_rate_below_declared",
                "message": (
                    f"Unflagged records are labelled at {p_normal:.1%}, less than the declared "
                    f"{cfg.p_normal:.1%}. This direction is nearly harmless (thesis Section "
                    "8.4.4), but the config should match the real rate."
                ),
            }
        )
    if enough and minimum is not None and p_normal < minimum:
        warnings.append(
            {
                "level": "warning",
                "code": "audit_rate_below_minimum",
                "message": (
                    f"Unflagged records are labelled at {p_normal:.1%}, below the minimum of "
                    f"{minimum:.1%} needed for {cfg.m_min} labelled normal records in "
                    f"{cfg.max_span} windows. Most cohorts will be judged 'insufficient "
                    "evidence' (thesis Section 8.2.4). Audit more unflagged traffic."
                ),
            }
        )
    result["warnings"] = warnings
    return result
