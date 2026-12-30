# Paper 2 on real traffic: findings (D37)

Run: `scripts/run_paper2_real.py --workers 4`, on Ali Raza's computer, 30–31 December 2026, 706.6 minutes. The D36 design ran unchanged on Paper 1's natural test streams, with 50 label draws per stream. All four retrained detectors reproduce Paper 1 exactly (`REPRODUCTION.md`). Harmful events matched Paper 1: Kyoto rf 1, Kyoto hgb 1, CIC rf 2, and none on the other three streams.

False alarm = share of the 50 draws with at least one false alarm (D20 rules). Detection = share of event-draws detected (4 events × 50 draws = 200). With 50 draws, 0% has a 95% Wilson interval of 0–7.1%.

## Results against the success criteria

| Criterion | Result | Verdict |
|---|---|---|
| (1) M5 false alarm in at most 5% of draws on every stream, under each of L1–L4 | L1: 0% on all six streams. L2: 0% on all six. L3: 100% on LUFlow rf, 0% on the other five. L4: 92% Kyoto rf, 42% LUFlow rf, 20% LUFlow hgb, 0% on the other three | Met for L1, L2; failed for L3 and L4 |
| (2) M5 detects at least 90% of the event-draws M0 detects, under L1–L3 | 200 of 200 (100%) under each of L1, L2, L3; M0 also 200 of 200 | Met |
| (3) L4, L5s, M6 and Γ̂ | Below | Reported |

## False alarms of the main monitors (% of draws, highest over the six streams, with the stream)

| Monitor | L1 | L2 | L3 | L4 | L5s 1.5 | L5s 2 | L5s 3 |
|---|---|---|---|---|---|---|---|
| M0 true probabilities | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| M1 unweighted | 100 (Kyoto, LUFlow) | 100 | 100 | 100 | 100 | 100 | 100 |
| M3 logistic | 0 | 0 | 100 (LUFlow rf) | 92 (Kyoto rf) | 2 | 98 (CIC hgb) | 100 |
| M5 flexible | 0 | 0 | 100 (LUFlow rf) | 92 (Kyoto rf) | 2 | 4 | 96 (LUFlow hgb) |
| M6 flexible with measured Γ̂ | 0 | 0 | 100 (LUFlow rf) | 0 | 2 | 0 | 60 (LUFlow hgb) |

M1 raises no false alarm on CIC under any process. The CIC detectors raise almost no false positives (D20), so biased labels hide degradation there instead of creating alarms. M1 also misses one of CIC rf's two events under L4.

M6 detects 200 of 200 event-draws under L1, L2 and L4, but only 100 of 200 under L3: it misses both CIC rf events (0 of 100).

## Findings

1. **Smooth and workload-limited labelling transfer to real traffic.** Under L1 and L2, M5 and M6 raise no false alarm on any of the six streams (0 of 600 draws) and detect all 200 event-draws. Unweighted labels (M1) false-alarm on every draw of the four Kyoto and LUFlow streams.

2. **Triage with tied scores breaks every estimator.**
   - *What happens.* The LUFlow random forest gives the score exactly 1.0 to a median of 2,111 records per window, more than the triage capacity of 1,000 (98.8% of windows). Top-1,000 triage then breaks the ties by arrival order: among records scored 1.0, the earliest in the window are labelled.
   - *Why the estimators fail.* No estimator sees the arrival order, so all of them treat the tied records alike. M3, M4, M5 and M6 false-alarm on 100% of draws. M0, which knows the true chances, raises none.
   - *Why the grid did not show it.* The LUFlow gradient-boosting scores are continuous (median 2 records tied at the cut-off), and that stream has 0% false alarms. The controlled grid's scores have no such ties either.
   - *Lesson.* Wherever ties are broken by time, an estimator needs the record's position in its window. This is a finding for the paper, not repaired here.

3. **A habit change causes false alarms on real traffic, not only lost detection.**
   - *The failures.* Under L4, M5 false-alarms on 92% of Kyoto rf draws and 20–42% of LUFlow draws. M3 is similar: 92% on Kyoto rf, 42–86% on LUFlow.
   - *What helps.* M6's measured margin prevents all of them (0%) and still detects all 200 event-draws.
   - *Contrast with the grid.* On the controlled grid the same change only cost detection (D36). Here the overestimated chance of labelling non-alerts underweights correctly passed normal records, which inflates the estimated false-positive rate.

4. **Hunches are not absorbed on real traffic.** On the grid, M5 raised no false alarm at Γ_true = 3. Here it false-alarms on 96% of LUFlow hgb draws and 52% of Kyoto rf draws; M6 on 60% of LUFlow hgb. At Γ_true = 2, M5 stays at 0–4%. The grid finding (D36, finding 4) depended on how well the score separates missed attacks from passed normal records, and that separation is weaker on LUFlow and Kyoto.

5. **The measured Γ̂ is narrower on real traffic, but still below the true Γ.**
   - *Values.* At the last refit, the median cumulative Γ̂ of M5 under L2 is 1.11–1.24 across the six streams, and under L1 it is 1.20–1.51. The median true Γ is higher: 1.15–1.56 under L2 and 1.40–2.19 under L1.
   - *Same pattern as the grid.* Γ̂ checks groups of records, while the bound needs every record.

## What this means for Paper 2

- **The positive claim holds on real traffic.** Estimating the labelling chance from past decisions removes the false alarms that biased labels cause, for smooth and workload-limited labelling, on three datasets and six detectors.
- **The negative findings are as important.** On real traffic the method also fails in three concrete ways: ties broken by arrival order, habit changes and strong hunches. The measured margin (M6) helps against the second.
- **Next design.** A next design would add the window position as a feature and give recent decisions more weight. It would need a new decision and new test data.
