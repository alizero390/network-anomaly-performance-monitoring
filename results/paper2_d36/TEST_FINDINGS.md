# Paper 2 test results (D36)

Run: `scripts/run_paper2.py --design D36 --partition test --confirm-committed`, 10 scenarios × 200 streams, on Ali Raza's computer in December 2026, 648.9 minutes, at code version c8a953b (`test/run.json`). Settings were frozen in `configs/paper2_d36.toml` before the run. This is the one use of the February test partition for D36.

False alarm = share of S0 and H1–H3 streams with any alarm (highest over the four scenarios). Detection = share of harmful streams detected (mean over the six harmful scenarios). There are 200 streams per cell. A 0% cell has a 95% Wilson interval of 0–1.9%.

## Headline

M5 never raised a false alarm on the test partition. It was silent on all 5,600 stable or harmless streams across the seven labelling behaviours (95% Wilson interval 0–0.1%), including the strongest analyst hunches (L5s, Γ_true = 3). Counting labels as they come (M1) false-alarms on 99–100% of streams under every behaviour. Under smooth and workload labelling, M5 keeps 95–96% of the oracle's detection.

## Results against the success criteria

| Criterion | Test result | Validation result | Verdict on test |
|---|---|---|---|
| (1) M5 false alarms at most 5% under L1–L4 | 0% in every cell | 0% | Met |
| (1) M5 detection at least 90% of M0's under L1–L4 | L1: 85.4 / 89.6 = 95%. L2: 86.6 / 89.8 = 96%. L3: 87.0 / 99.9 = 87%. L4: 50.1 / 85.2 = 59% | 95%, 96%, 100%, 60% | Met for L1, L2; failed for L3 (narrowly) and L4 |
| (2) Cumulative Γ̂ covers the true Γ in at least 95% of refits | M3: 100%, 79%, 0%, 63%. M5: 3%, 18%, 3%, 17% | Same pattern | Failed except M3 under L1 |
| (2) Median cumulative Γ̂ at the last refit at most 1.25 under L1, L2 | M3: 1.29, 1.12. M5: 1.38, 1.16 | 1.29, 1.12; 1.45, 1.16 | Met for L2 only |
| (3) M6 false alarms at most 5% under L1–L4 | 0% in every cell | 0% | Met |
| (3) M6 detection at least 80% of M0's under L1, L2 | L1: 32.3 / 89.6 = 36%. L2: 64.2 / 89.8 = 71% | 51%, 80% | Failed |
| (4) False alarms under L5s | M3: 0%, 0%, 23.5% (Wilson 18.2–29.8%) at Γ_true 1.5, 2, 3. M5 and M6: 0% | M3 at Γ_true 3: 97% | Reported |

## False alarms, highest over S0 and H1–H3 (%)

| Monitor | L1 | L2 | L3 | L4 | L5s 1.5 | L5s 2 | L5s 3 |
|---|---|---|---|---|---|---|---|
| M0 true probabilities | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| M1 unweighted | 100 | 99.0 | 100 | 100 | 100 | 100 | 100 |
| M2 counted rates | 97.5 | 0 | 100 | 0 | 0 | 0 | 100 |
| M3 logistic | 0 | 0 | 7.0 | 0 | 0 | 0 | 23.5 |
| M5 flexible | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| M6 flexible with measured Γ̂ | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

M3 under L3 false-alarmed on 7.0% of H1 streams (14 of 200, Wilson 4.2–11.4%), above the 5% bound. On validation the figure was 3.0%.

## Detection, mean over the six harmful scenarios (%), and median delay (windows)

| Monitor | L1 | L2 | L3 | L4 |
|---|---|---|---|---|
| M0 | 89.6 (9.5) | 89.8 (9.0) | 99.9 (11.0) | 85.2 (10.5) |
| M3 | 88.4 (9.5) | 89.3 (9.0) | 66.7 (7.0) | 59.6 (15.0) |
| M5 | 85.4 (10.0) | 86.6 (10.0) | 87.0 (13.5) | 50.1 (7.0) |
| M6 | 32.3 (14.5) | 64.2 (15.0) | 15.8 (15.0) | 30.8 (5.0) |

M4's cost curve (logistic with a fixed margin) under L1: 86.5%, 83.7%, 57.3% and 0% detection at Γ = 1.05, 1.1, 1.25 and 1.5.

## Findings

1. **Validation held on test.** Every pattern seen on validation appears again on test, with detection a few points lower across all monitors, the oracle included (M0 under L1: 89.6% against 92.0%).
2. **Estimation keeps false alarms at zero where naive monitoring fails completely.** M5: 0 of 5,600 stable or harmless streams. M1: 99–100% under every behaviour. M2: 97.5–100% under L1, L3 and L5s at Γ_true 3.
3. **Triage is mostly fixed, not completely.** Under L3, M5 detects 87% (M0: 99.9%; M3: 66.7%). It catches the false-positive burst in 76% of streams and its gradual version in 46%, where M3 caught none. On validation M5 caught both in 100%.
4. **The flexible model makes hidden analyst preferences mostly visible.** At Γ_true = 3, M3 false-alarms on 23.5% of streams and M5 on 0%. Missed attacks score higher than correctly passed normal records, so a model that follows the score learns most of the preference. This protection is observed in the runs, not proved.
5. **Two limits remain, as on validation.**
   - *Habit changes.* M5 reaches 59% of the oracle under L4. Neither model weights recent decisions more (validation findings, finding 2).
   - *The measured margin.* Γ̂ is too wide for detection (M6: 36% of the oracle under L1) and, being group-level, cannot certify per-record errors.
