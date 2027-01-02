# Paper 2 follow-up: validation findings (D38)

D38 was chosen after the D36 and D37 test runs and is reported as a follow-up; it never replaces a D36 or D37 number.

Run: `scripts/run_paper2.py --design D38 --partition validation`, 10 scenarios × 200 streams, 31 December 2026 on Ali Raza's computer, 633.4 minutes. Validation partition only. The grid test partition and the six real streams are untouched.

M5 and M6 are from the D36 validation run on the same label draws. As a check, D38's M0 and M1 match D36's exactly: 140 rows, with a largest difference of 0.0.

## Result against success criterion (1), grid validation

| Labelling | M7 false alarms (highest over S0, H1–H3) | M7 detection / M0 detection | Verdict | For comparison: M5 (D36) |
|---|---|---|---|---|
| L1 score-based | 0% | 87.2 / 92.0 = 95% | Met | 87.8% (95%) |
| L2 alert-first, workload | 0% | 90.5 / 93.8 = 96% | Met | 90.3% (96%) |
| L3 triage | 0% | 100 / 100 = 100% | Met | 100% |
| L4 habit change | 0% | 70.6 / 86.2 = 82% | Failed (needs 90%) | 52.1% (60%) |

## Findings

1. **Time weighting recovers much of the habit-change loss without costing anything elsewhere.**
   - *Habit change (L4).* M7 detects 70.6% of harmful streams, against M5's 52.1% and M0's 86.2%. X1 hard-attack mix goes from 4% to 68% and its gradual version from 8% to 55%. That is still short of the 90% criterion.
   - *The price.* Detection comes later: a median delay of 14.5 windows against M5's 8.0 (M5 detected far fewer streams).
   - *Elsewhere.* Under L1–L3, M7 equals M5 within 0.6 points, with no false alarm anywhere.

2. **The window-position fix cannot be judged here.** The grid's scores have no ties at the triage cut-off, so L3 behaves as in D36: 100% detection for both. The arrival-order failure occurred only on LUFlow rf (D37). Only the real-traffic run can show whether the fix works.

3. **Hunches (L5s) stay harmless on the grid.** M7 raises no false alarms, like M5 (on real traffic M5 did not hold up; D37, finding 4).

4. **The measured margin stays the weak step.**
   - *Detection.* M8 detects 40.2% under L1 and 65.9% under L2, slightly below M6's 47.0% and 75.4%.
   - *Why.* Time weighting uses fewer effective records, so M7's estimates are noisier than M5's. The median true Γ under L1 is 3.02 against M5's 2.76, and Γ̂ at the last refit is 1.47 against 1.45.
   - *Coverage.* Cumulative Γ̂ covers the true Γ in only 1–10% of refits under L1–L4.

## Decision for Ali

D38 says its test runs happen only if Ali decides so after this validation run:

- the grid test partition once;
- the six D37 real streams once, with the same label draws.

The real streams are where finding 2 can be tested.
