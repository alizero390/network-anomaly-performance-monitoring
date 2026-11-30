"""Frozen settings of one monitored detector (API_DESIGN_SPEC.md, S3 and S5).

The file format is the one of ``configs/strategies.toml`` (written by the validation
run) plus a ``[service]`` section:

    [service]
    detector_id = "feb_rf"
    label_delay = 5            # labels of window w are judged at window w + label_delay
    labelling = "alert_first"  # or "random"
    p_alert = 0.9              # declared share of flagged records that get a label
    p_normal = 0.1             # declared share of unflagged records (audit rate)

Optional reference mix of attack categories on validation (used to explain alarms, S7):

    [reference.categories]
    "Generic" = { share = 0.69, recall = 0.9999 }
    "Fuzzers" = { share = 0.05, recall = 0.58 }

The service only reads these values; it never changes them.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass

from nadmon import labels as lb
from nadmon import strategies as st

LABELLING_POLICIES = ("random", "alert_first")


@dataclass(frozen=True)
class ServiceConfig:
    detector_id: str
    # Reference values measured on validation (D6)
    attack_share: float
    reference_f1_calibrated: float
    reference_recall: float
    # Strategy B rule (D8, D9)
    n_min: int
    m_min: int
    max_span: int
    drop: float
    consecutive: int
    rearm: int
    window_size: int
    # Label timing and labelling policy (S4, S5)
    label_delay: int
    labelling: str = "random"
    p_alert: float = 1.0
    p_normal: float = 1.0
    # (category, share of validation attacks, validation recall), optional
    reference_categories: tuple[tuple[str, float, float], ...] = ()

    def __post_init__(self) -> None:
        if self.labelling not in LABELLING_POLICIES:
            raise ValueError(f"labelling must be one of {LABELLING_POLICIES}")
        if self.label_delay < 0:
            raise ValueError("label_delay must be >= 0")
        for name in ("p_alert", "p_normal"):
            value = getattr(self, name)
            if not 0 < value <= 1:
                raise ValueError(f"{name} must be in (0, 1]")
        if not 0 < self.attack_share < 1:
            raise ValueError("attack_share must be in (0, 1)")

    # The objects the thesis functions expect -----------------------------------------
    @property
    def pooling_rule(self) -> lb.PoolingRule:
        return lb.PoolingRule(n_min=self.n_min, m_min=self.m_min, max_span=self.max_span)

    @property
    def b_rule(self) -> st.BRule:
        return st.BRule(
            reference=self.reference_f1_calibrated,
            metric="f1_calibrated",
            reference_share=self.attack_share,
            drop=self.drop,
            consecutive=self.consecutive,
            rearm=self.rearm,
        )

    @property
    def threshold(self) -> float:
        """A cohort at or below this calibrated F1 is flagged."""
        return self.reference_f1_calibrated - self.drop

    @property
    def weighted(self) -> bool:
        return self.labelling == "alert_first"

    @property
    def reference_fpr(self) -> float:
        """Validation false-positive rate implied by the reference recall and calibrated F1.

        Calibrated F1 is F1 at the reference attack share pi from recall R and FPR:
        precision_c = R pi / (R pi + FPR (1 - pi)). Solving for FPR gives the value below
        (0.0054 for feb_rf, the validation FPR).
        """
        r, f, pi = self.reference_recall, self.reference_f1_calibrated, self.attack_share
        precision = f * r / (2 * r - f)
        return r * pi * (1 / precision - 1) / (1 - pi)


def from_toml(text: str) -> ServiceConfig:
    """Read a service config from TOML text (format in the module docstring)."""
    data = tomllib.loads(text)
    try:
        ref, b, service = data["reference"], data["strategy_b"], data["service"]
        window_size = data["streams"]["window_size"]
    except KeyError as missing:
        raise ValueError(f"config is missing the section or key {missing}") from None
    if data.get("quick_run", False):
        raise ValueError("config comes from a quick run; use the full validation config")
    return ServiceConfig(
        detector_id=str(service["detector_id"]),
        attack_share=float(ref["attack_share"]),
        reference_f1_calibrated=float(ref["f1_calibrated"]),
        reference_recall=float(ref["recall"]),
        n_min=int(b["n_min"]),
        m_min=int(b["m_min"]),
        max_span=int(b["max_span"]),
        drop=float(b["drop"]),
        consecutive=int(b["consecutive"]),
        rearm=int(b["rearm"]),
        window_size=int(window_size),
        label_delay=int(service["label_delay"]),
        labelling=str(service.get("labelling", "random")),
        p_alert=float(service.get("p_alert", 1.0)),
        p_normal=float(service.get("p_normal", 1.0)),
        reference_categories=_categories(ref.get("categories", {})),
    )


def _categories(table: dict) -> tuple[tuple[str, float, float], ...]:
    """Reference category mix, normalised so the shares sum to 1."""
    if not table:
        return ()
    total = sum(float(v["share"]) for v in table.values())
    if total <= 0:
        raise ValueError("reference.categories shares must be positive")
    return tuple(
        (str(name), float(v["share"]) / total, float(v["recall"]))
        for name, v in sorted(table.items())
    )
