# Paper 2 validation findings (D35)

Run: `scripts/run_paper2.py --partition validation`, 10 scenarios × 200 streams, finished 28 December 2026 on Ali Raza's computer in 55.3 minutes (`validation/run.json`). It used the February validation partition only and tuned nothing. The test partition has not been touched.

False alarm = share of stable or harmless streams (S0, H1–H3) with any alarm. Detection = share of harmful streams (X1, X2 and their rare and gradual variants) detected. Each cell has 200 streams. A 0% cell has a 95% Wilson interval of 0–1.9%.

## Results against the success criteria

| Criterion | Result | Verdict |
|---|---|---|
| Q1: M3 false alarms at most 5% under L1–L4 | Highest: 3.0% (6 of 200, Wilson 1.4–6.4%), L3 H1. All other cells 0% | Met; the L3 H1 interval reaches above 5% |
| Q1: M3 detection at least 90% of M0's | L1: 91.2 / 92.0 = 99%. L2: 93.4 / 93.8 = 99.6%. L3: 66.7 / 100 = 67%. L4: 74.2 / 86.2 = 86% | Met for L1 and L2; failed for L3 and L4 |
| Q2: true Γ ≤ Γ̂ in at least 95% of refits | L1: 100%. L2: 98.7%. L4: 99.1%. L3: 5.1% | Met for L1, L2, L4; failed for L3 |
| Q3: cost of the margin | Table below | Reported |
| Q4: M4 at most 5% when its Γ ≥ Γ_true | 0% false alarms for every monitor except M1, at every Γ_true | Met, but uninformative (see 5) |

## False alarms, highest over S0 and H1–H3 (%)

| Monitor | L1 | L2 | L3 | L4 | L5 Γ 1.25 | L5 Γ 1.5 | L5 Γ 2 |
|---|---|---|---|---|---|---|---|
| M0 true probabilities | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| M1 unweighted | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| M2 counted rates | 99.5 | 0 | 100 | 0 | 0 | 0 | 0 |
| M3 estimated | 0 | 0 | 3.0 | 0 | 0 | 0 | 0 |
| M4, Γ = 1.05 to 1.5 | 0 | 0 | 0–0.5 | 0 | 0 | 0 | 0 |

## Detection, mean over the six harmful scenarios (%)

| Monitor | L1 | L2 | L3 | L4 |
|---|---|---|---|---|
| M0 | 92.0 | 93.8 | 100 | 86.2 |
| M3 | 91.2 | 93.4 | 66.7 | 74.2 |
| M4, Γ = 1.05 | 87.8 | 90.4 | 66.7 | 64.2 |
| M4, Γ = 1.1 | 85.8 | 86.6 | 66.7 | 55.6 |
| M4, Γ = 1.25 | 67.3 | 70.3 | 66.7 | 50.1 |
| M4, Γ = 1.5 | 25.1 | 50.0 | 66.7 | 50.0 |

M1 detects everything only because it alarms on every stream. Median delays are in `validation/summary.csv`. For M3 under L1 the median delay is 9 windows, the same as M0's.

## Findings

1. **Estimation works when a smooth model can describe the labelling (L1, L2).** M3 raised no false alarms and kept 99% of the oracle's detection. Without weights (M1), every stream false-alarms, as Paper 1 found for unweighted labels. Counted rates (M2) false-alarm on 99.5% of L1 streams, because they ignore the score.
2. **Triage with audit (L3) breaks the model.** M3 detects neither false-positive burst scenario (0 of 200 each), while M0 detects all of them. The true Γ is 17.7 (median). The logistic curve in the score cannot represent the step from "always labelled" (top 1,000) to the 2.5% audit. The likely cause is that audited low-score records get estimates near the 1% floor instead of 2.5%. They are then weighted up to 2.5 times too much, which pushes the estimated false-positive rate down. Not yet verified record by record.
3. **A habit change (L4) is followed with a lag.** After the audit rate halves at window 11, the model needs a refit plus the 5-window label delay to catch up. In that time it overestimates the chance of labelling non-alerts, so missed attacks count too little. Detection: X1 gradual 51% (M0 100%), X1 rare 4.5% (M0 17%). The median delay is 14 windows against M0's 9.5.
4. **The measured Γ̂ is far too wide.** Γ̂ covers the true value, but its medians are 2.02 (L1), 1.33 (L2) and 2.46 (L4), against true values of 1.06, 1.08 and 1.70. Used as the margin, Γ̂ would cut detection: under L1 (Γ̂ 2.02, beyond the largest margin tested) to below M4's 25.1% at Γ = 1.5, and under L2 (Γ̂ 1.33) to between 70.3% and 50.0%. Γ̂ does not shrink over the stream (L1: 2.02 at window 0, 2.00 at window 35). It is computed on each 5-window period separately, so its width is set by the few labelled low-probability records in one period. **Measuring Γ, not estimating the probabilities, is the weak step.**
5. **The hidden factor (L5) was too weak to test Q4.** Even M3 without a margin raised no false alarms at Γ_true = 2. Labelling missed attacks twice as often adds miss evidence only in proportion to the share of missed attacks among non-alerts, which is small on stable streams, and the miss threshold has a tolerance of 9.24 points. Γ̂ cannot see a hidden factor (coverage 4–12% at Γ_true ≥ 1.5), as expected.

## What this means for the design

Under the protocol these are findings, and the D35 design stays as recorded. Any change before the test run needs a new decision (D36), recorded first, and its own validation run. Options:

- **(a)** A model that can follow a step in the score (for example, monotone isotonic regression of labelled-or-not on the score, per alert flag) for L3.
- **(b)** Γ̂ computed on all decisions released so far rather than one period, so its interval narrows as history grows.
- **(c)** A stronger L5, in which hunches act on all non-alerted records, not only missed attacks.
