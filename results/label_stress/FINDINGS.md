# D26: imperfect labelling (label noise and audit-rate drift)

Design: `RESEARCH_DECISIONS.md` D26 and its amendment (approved 2026-12-06 before the full runs). Nothing was recalibrated: B, B_ipw_ess and the tuned D24 and D25 detectors use their frozen settings, and the monitor is not told about the stress.

The stresses are added after the usual label draw, with seeds of their own (`nadmon.label_stress`):

- **noise01, noise05, noise10:** each released label is flipped with probability 1%, 5% or 10%, in both directions.
- **audit_half:** from window 11, the labelling probability halves. With random labels, every record is affected; with alert-first labels, only records without an alert are, and B_ipw / B_ipw_ess keep the old weights.

B and B_ipw_ess ran on 200 streams per scenario; the detectors on the first 50. Validation and test agree within a few points. Below are the test results (`test/stream_results.csv.gz`).

## B and B_ipw_ess (test, 200 streams per scenario)

| Stress | Labels | Method | False alarms (stable + harmless) | Harmful detected |
|---|---|---|---:|---:|
| audit_half | random | B, B_ipw_ess | 0.0% | 88.9% |
| audit_half | alert-first | B_ipw_ess | 0.0% | 91.5% |
| noise01 | random | B, B_ipw_ess | 25.1% (all on H1; S0 0.0%, H2 0.1%, H3 0.2%) | 100% |
| noise01 | alert-first | B_ipw_ess | 25.0% (H1) | 100% |
| noise05, noise10 | all | B, B_ipw_ess | 100% | 0% |

The detection lost under audit drift comes from the rare-attack scenarios with 20% labels. Halving the labels leaves too few labelled attacks, so B answers "insufficient evidence" instead of a verdict.

## Drift detectors on the same stresses (test, first 50 streams)

| Stress | Labels | Method | False alarms | Harmful detected |
|---|---|---|---:|---:|
| audit_half | random | ADWIN per-class, tuned | 6% | 100% |
| audit_half | alert-first | ADWIN per-class, tuned | **100%** | 97% |
| audit_half | alert-first | Page-Hinkley per-class, tuned | **100%** | 87% |
| noise05 | random | ADWIN per-class, tuned | 30% (H1 100%, S0 5%) | 100% |
| noise10 | random | ADWIN per-class, tuned | 32% (H1 100%, S0 8%) | 100% |
| noise05 | random | HDDM_A per-class, tuned | 74% | 100% |

## What we learn

1. **The monitor's guarantee assumes accurate labels.** With 1% label errors, B keeps its false-alarm rate at most 0.2% on stable and harmless streams. The exception is **H1** (fewer attacks): wrong "attack" labels on normal records then make up a large share of the labelled attacks, so every stream alarms. With 5% or 10% errors, B alarms on every stream and detects nothing. B compares calibrated F1 with a reference computed on correct labels, so a *constant* level of label noise reads as harm.
2. **Change detectors tolerate constant label noise better.** They watch for changes in the error rate, and constant noise is not a change. Per-class ADWIN keeps 5–8% false alarms on stable streams and full detection at 5–10% noise; only H1 (100%) breaks it, for the same reason as B. This is the one stress under which a baseline clearly beats B, and the paper must say so: **B needs labels that are about 99% correct.**
3. **Unannounced audit drift does not break B_ipw_ess, but it breaks the per-class detectors under alert-first labels.** When non-alerted records are audited half as often, the miss stream and the false-positive stream themselves change, and per-class ADWIN and Page-Hinkley alarm on every harmless stream. B_ipw_ess keeps 0% false alarms with stale weights. Its weights are wrong by the same factor for misses and true negatives, and the resulting bias in calibrated F1 is below the 0.05 harm threshold.
4. The predictions written into D26 held for noise (a "boundary of validity" at a few per cent) and for audit drift under random labels (only evidence is lost). The prediction for alert-first audit drift ("B_ipw_ess may false-alarm") did not happen.

## Consequence for the paper

State the boundary explicitly. The guarantee holds for label error rates up to about 1%, with an exception when attack traffic falls sharply. It holds under unannounced changes in audit intensity. It does not hold under heavier label noise. Recommend a periodic label-quality check (re-audit a sample) as part of deployment.
