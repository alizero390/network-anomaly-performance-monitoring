# D25: drift detectors on per-class error streams

Design: `RESEARCH_DECISIONS.md` D25 (approved 2026-12-06 before any D25 code was written). Settings were calibrated on February validation and frozen in `configs/baselines_per_class.toml` (commit 4fa3993) before the single test run.

Each label-based detector (DDM, EDDM, ADWIN, HDDM_A, HDDM_W, Page-Hinkley; `river` 0.27.0) reads two streams of the same labelled records, in the same order and with the same release times as in D24:

- a **miss stream** of labelled attacks, where 1 means the attack was missed;
- a **false-positive stream** of labelled normal records, where 1 means a false alarm.

An alarm on either stream counts as an alarm on its window. Streams, scenarios and label draws are those of D24. On both partitions, B, B_ipw_ess, CBPE, ATC and OutputKS are identical to D24 on every stream (`validation/reproduction.txt`, `test/reproduction.txt`).

The full tables are `test/comparison.md` and `validation/comparison.md`. They give false alarms on stable and harmless streams, detection of harmful streams, 95% Wilson intervals and median delays.

## Test results (February test, 200 streams per scenario)

| Labels | Method | False alarms (stable + harmless) | Harmful detected | Rare attacks detected | Median delay |
|---|---|---|---|---:|---:|
| random | B, B_ipw_ess | 0.0% (0.0–0.1%) | 100.0% (99.9–100%) | 100% | 8 |
| random | ADWIN per-class, default | 4.3% (3.8–4.8%) | 100.0% | 100% | 5 |
| random | HDDM_A per-class, default | 0.1% (0.0–0.2%) | 100.0% | 100% | 7 |
| random | Page-Hinkley per-class, default | 6.7% (6.2–7.3%) | 100.0% | 100% | 6 |
| random | ADWIN single stream, tuned (D24) | 33.4% (32.3–34.5%) | 83.6% | 51% | 5 |
| alert-first | B (no correction) | 98.5% (97.4–99.1%) | 59.8% | 58% | 7 |
| alert-first | B_ipw_ess | 0.0% (0.0–0.5%) | 99.9% (99.5–100%) | 99.8% | 8 |
| alert-first | ADWIN per-class, default | 0.1% (0.0–0.7%) | 100.0% (99.7–100%) | 100% | 5 |
| alert-first | HDDM_A per-class, default | 0.0% (0.0–0.5%) | 77.4% (75.0–79.7%) | 50% | 6 |
| alert-first | Page-Hinkley per-class, default | 0.4% (0.1–1.1%) | 83.5% (81.3–85.5%) | 51% | 6 |
| alert-first | ADWIN single stream, tuned (D24) | 27.5% (24.5–30.7%) | 100.0% | 100% | 5 |

Validation gave the same picture within a few points (`validation/comparison.md`).

## What we learn

1. **Separating the classes removes most of the failure of the error-rate detectors.** The single-stream detectors of D24 alarm on H1 (fewer attacks) and miss rare-attack changes, as Propositions 1 and 2 predict. On per-class streams, ADWIN, HDDM_A and Page-Hinkley detect every harmful scenario under random labels, rare attacks included.
2. **Per-class detectors flag harmless improvements.** In H3 the detector's recall *rises*. Per-class ADWIN alarms on 42% of H3 streams with full labels, and per-class ADWIN and Page-Hinkley at their tuned settings on 70–78%. The detectors watch for any change; B watches only for harm.
3. **Under alert-first labels, per-class ADWIN (default) matches B_ipw_ess.**
   - False alarms are statistically tied: 0.1% against 0.0%, with overlapping intervals.
   - Both detect every harmful change.
   - ADWIN is 3 windows faster (median 5 against 8).

   This is what D25's pre-registered success criterion describes, so the paper must say so. Proposition 3 (a weaker signal under alert-first labels) did not stop ADWIN: with about a thousand labelled attacks per window, the weaker signal is still detectable. The weakness predicted by Proposition 3 shows with fewer labelled attacks: per-class HDDM_A and Page-Hinkley miss half of the rare-attack changes under alert-first labels.
4. **No single detector and setting matched B_ipw_ess in every condition.**
   - Per-class ADWIN raises false alarms on harmless improvements with random labels.
   - Per-class HDDM_A misses harmful changes under alert-first labels.
   - Tuning on stable streams (the D10 rule) made ADWIN and Page-Hinkley *more* sensitive and so *worse* on harmless changes.

   B_ipw_ess is the only method with no false alarm and full detection under every labelling condition. Its delay is known in advance (d + 1 windows at full labels), and it answers "insufficient evidence" when the labels cannot support a verdict. The detectors are 1–3 windows faster.
5. **DDM fails again.** It alarms on 92–98% of stable and harmless streams at every setting, as in D24.

## Consequence for the paper's claim

The claim narrows from "standard drift detectors fail" to the following. Detectors on the usual single error stream fail, for a structural reason (Proposition 2). Detectors on per-class streams can match the calibrated monitor within one labelling regime, but no detector setting tested matched it in all regimes. Per-class detectors also flag harmless improvements, give no advance delay guarantee, and have no "insufficient evidence" outcome. D26 adds that under alert-first audit drift, per-class ADWIN (tuned) false-alarms on every harmless stream while B_ipw_ess does not.
