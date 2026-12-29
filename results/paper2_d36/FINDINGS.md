# Paper 2 validation findings, revised design (D36)

Run: `scripts/run_paper2.py --design D36 --partition validation`, 10 scenarios × 200 streams, 28–29 December 2026 on Ali Raza's computer, 630.8 minutes. It used the February validation partition only. The test partition is untouched.

**Reproduction check.** M0–M4 under L1–L4 match the D35 run exactly: 320 scenario × process × monitor rows, with a largest difference of 0.0 in both false alarms and detection.

False alarm = share of S0 and H1–H3 streams with any alarm (highest over the four scenarios). Detection = share of harmful streams detected (mean over the six harmful scenarios). There are 200 streams per cell.

## Results against the success criteria

| Criterion | Result | Verdict |
|---|---|---|
| (1) M5 false alarms at most 5% under L1–L4 | 0% in every cell | Met |
| (1) M5 detection at least 90% of M0's under L1–L4 | L1: 87.8 / 92.0 = 95%. L2: 90.3 / 93.8 = 96%. L3: 100 / 100 = 100%. L4: 52.1 / 86.2 = 60% | Met for L1–L3; failed for L4 |
| (2) Cumulative Γ̂ covers the true Γ in at least 95% of refits under L1–L4 | M3: 100%, 80%, 0%, 64%. M5: 3%, 17%, 2%, 18% | Failed except M3 under L1 |
| (2) Median cumulative Γ̂ at the last refit at most 1.25 under L1 and L2 | M3: 1.29, 1.12. M5: 1.45, 1.16 | Met for L2 only |
| (3) M6 false alarms at most 5% under L1–L4 | 0% in every cell | Met |
| (3) M6 detection at least 80% of M0's under L1 and L2 | L1: 47.0 / 92.0 = 51%. L2: 75.4 / 93.8 = 80.4% | Failed for L1; met for L2 |
| (4) False alarms under L5s (no pass mark) | Table below | Reported |

## False alarms, highest over S0 and H1–H3 (%)

| Monitor | L1 | L2 | L3 | L4 | L5s 1.5 | L5s 2 | L5s 3 |
|---|---|---|---|---|---|---|---|
| M0 true probabilities | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| M1 unweighted | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| M2 counted rates | 99.5 | 0 | 100 | 0 | 0 | 2.0 | 100 |
| M3 logistic | 0 | 0 | 3.0 | 0 | 0 | 0 | 97.0 |
| M4 logistic, Γ = 1.05 / 1.1 / 1.25 / 1.5 | 0 | 0 | 0.5 / 0 / 0 / 0 | 0 | 0 | 0 | 76.5 / 31.5 / 0 / 0 |
| M5 flexible | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| M6 flexible with measured Γ̂ | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## Detection, mean over the six harmful scenarios (%), and median delay (windows)

| Monitor | L1 | L2 | L3 | L4 |
|---|---|---|---|---|
| M0 | 92.0 (9.0) | 93.8 (8.5) | 100 (9.5) | 86.2 (9.5) |
| M3 | 91.2 (9.0) | 93.4 (8.5) | 66.7 (5.0) | 74.2 (14.0) |
| M5 | 87.8 (9.5) | 90.3 (9.0) | 100 (12.5) | 52.1 (8.0) |
| M6 | 47.0 (9.0) | 75.4 (13.0) | 18.2 (19.5) | 39.7 (5.0) |

## Findings

1. **The flexible estimator fixes triage.** Under L3, M5 detects all six harmful scenarios (100%, like M0), with no false alarms. M3 missed both false-positive bursts entirely (0 of 200). The cost is time: the median delay is 12.5 windows against M0's 9.5.
2. **The flexible estimator handles the habit change worse than the logistic one, because its errors multiply.** Under L4, M5 detects X1 hard-attack mix in 4% of streams, against M3's 90% and M0's 100%. Its overall detection is 52.1%, against M3's 74.2%. `validation/gamma.csv.gz` shows why (median true Γ per refit period, flexible / logistic):

    | Refit period starts at window | 0 | 5 | 10 | 15 | 20 | 25 | 30 | 35 |
    |---|---|---|---|---|---|---|---|---|
    | L2 (no change) | 1.80 / 1.12 | 1.79 / 1.12 | 1.57 / 1.08 | 1.56 / 1.07 | 1.56 / 1.09 | 1.59 / 1.09 | 1.57 / 1.06 | 1.47 / 1.06 |
    | L4 (audit halved from window 11) | 1.71 / 1.12 | 1.71 / 1.12 | 3.06 / 2.14 | 2.97 / 2.10 | 2.99 / 1.96 | 2.92 / 1.80 | 2.27 / 1.54 | 2.10 / 1.31 |

    - *Both models overestimate after the change.* Halving the audit makes both estimate the chance of labelling a non-alert about 2 times too high, so missed attacks count about half as much.
    - *M5's errors multiply.* Its worst records were already off by about 1.7 before the change, so the two errors combine to about 3 (1.7 × 2 = 3.4 at most). The logistic model starts at 1.1, reaches about 2.1, and recovers to 1.31 by window 35. The flexible model only reaches 2.10.
    - *Neither model can tell old from new.* Neither has a time variable, so pre-change history keeps pulling the estimates back. Giving recent decisions more weight is the natural fix. It is left for a later design, because changing it now would be tuning on validation.

3. **The flexible estimator absorbs most of the hunch effect.** At Γ_true = 3, the logistic M3 false-alarms on 97% of stable or harmless streams, and even M4 with Γ = 1.1 on 31.5%. M5 raises none. The likely reason: missed attacks have higher scores than correctly passed normal records, so a model that follows the score and rank closely learns most of the analysts' "hidden" preference. A hidden factor is only hidden to the extent that the detector's score does not reflect it. M5 does not cover the true per-record Γ (median true 8.9 at Γ_true = 3), so its protection here is empirical, not proved.
4. **The measured margin is still the weak step, for two opposite reasons.**
   - *Too wide for detection.* M6 keeps no false alarms but loses detection. Under L1 its Γ̂ (median 1.45 at the last refit) raises the miss threshold to about 24%, above the harmful miss rates, so it detects none of the X1 streams.
   - *Too narrow for the proof.* Γ̂ checks the estimates group by group (10 groups of similar probability). The margin lemma needs every single record within Γ. The worst records are off by far more: the median true Γ is 2.76 for M5 under L1, even though its group-level calibration is good. Cumulative Γ̂ therefore cannot cover the true Γ for a flexible model.
   - *Conclusion.* Data can check average calibration, but the bound needs worst-case calibration. Closing this gap, for example with a version of the lemma that needs only group-level calibration, is an open theoretical question.
5. **Cumulative Γ̂ is narrower than per-period Γ̂, as intended.** For M3 under L1 the median falls from 2.02 to 1.29 at the last refit, and under L2 to 1.12. After the L4 habit change it widens again (2.15 at the last refit), since post-change errors show up in the pool.

## What this means for Paper 2

The results support a clear paper, without further redesign:

- **Estimation works.** M5 keeps false alarms at 0% and detection at 95–100% of the oracle's for smooth, workload and triage labelling.
- **The method has limits.** Habit changes cost detection (finding 2).
- **A measured margin is not yet usable** (finding 4), so the Γ results belong in the paper as a sensitivity analysis: M4's cost curve and the L5s results.

Redesigning again on the same validation data would turn validation into tuning. The recommended next step is to freeze D36 as it is and run the test partition once, after Prof. Kotenko's view on the methods or Ali's decision.
