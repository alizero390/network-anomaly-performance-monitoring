# Paper 2 follow-up: test and real-traffic findings (D38)

D38 was chosen after the D36 and D37 test runs. It is reported as a follow-up and never replaces a D36 or D37 number.

## Runs

- **Grid test** (`results/paper2_d38/test/`). 10 scenarios × 200 streams on the February test partition. The run was interrupted once and resumed from its saved scenario parts: S0, H1 and H2 from the first session, the other seven in 422.1 minutes. No scenario ran twice.
- **Real traffic** (`results/paper2_d38_real/`). The six D37 streams with the same 50 label draws each. Five streams ran in an earlier session and were committed together with the grid test (992beae). `cic2_hgb` ran on 1 January 2027 in 106.4 minutes (39bfce7).
- **Comparison.** M5 and M6 are taken from D36 (grid) and D37 (real) on the same label draws.
- **Reproduction checks.** D38's M0 and M1 match D36's grid test exactly (140 rows) and D37's real runs exactly (84 rows).

## Results against the success criteria

| Criterion | M7 result | Verdict | M5 on the same draws |
|---|---|---|---|
| (1) Grid test: false alarms at most 5% under L1–L4 | 0% everywhere | Met | 0% |
| (1) Grid test: detection at least 90% of M0's | L1: 85.9 / 89.6 = 96%. L2: 86.5 / 89.8 = 96%. L3: 90.5 / 99.9 = 91%. L4: 60.2 / 85.2 = 71% | Met for L1–L3; failed for L4 | 95%, 96%, 87%, 59% |
| (2) Real traffic: a false alarm in at most 5% of draws on every stream under L1–L4 | L1: 0%. L2: 50% on LUFlow rf. L3: 100% on LUFlow rf. L4: 84% Kyoto rf, 74% LUFlow rf, 14% LUFlow hgb | Met for L1 only | L1 0%, L2 0%, L3 100%, L4 92/42/20% |
| (2) Real traffic: detection at least 90% of M0's event-draws under L1–L3 | 200 of 200 under each | Met | 200 of 200 |

## Findings

1. **The window-position feature did not fix the arrival-order failure.**
   - *The result.* On LUFlow rf under triage, M7 false-alarms on 100% of draws, exactly like M5. The true Γ of M7 there is 34.2 (median).
   - *Likely cause: two features work against each other.* M5's rank feature breaks tied scores in ascending order, so among records tied at score 1.0, the earliest gets the lowest rank. Triage labels the earliest tied records first, so the labelled records have the lowest ranks. The monotone constraint on rank only lets the chance of a label rise with rank, so it blocks exactly the pattern triage creates. The position feature could still show "early in the window is labelled". But the position where the cut falls changes from window to window, because it depends on how many alerts the window holds.
   - *What this means.* This cause was found after the run and is not yet checked record by record. Fixing it would need another design.

2. **Time weighting helps on the grid but hurts on real traffic.**
   - *On the grid.* Habit-change detection rose from 50.1% (M5) to 60.2% (M0: 85.2%), and triage detection from 87.0% to 90.5%.
   - *On real traffic.* M7 raised new false alarms where M5 had none: 50% of LUFlow rf draws under L2 and 32–40% under the weaker hunches. Under the habit change it did not improve overall: 84% against 92% on Kyoto rf, but 74% against 42% on LUFlow rf.
   - *Likely cause.* Weighting old decisions down leaves fewer effective records. On LUFlow rf, whose scores are mostly tied at 0 or 1, the estimates then become unstable.

3. **M7 with the measured margin (M8) removes the arrival-order false alarms, at a large cost.**
   - *The gain.* On LUFlow rf under triage, M8 false-alarms on 0% of draws, against M7's 100%.
   - *The cost.* M8 keeps 14–42% false alarms elsewhere on LUFlow rf, where M6 had 0% under L4. It detects only 50–75% of the real event-draws, and 12.4% of the harmful grid streams under L1.

4. **The D36 and D37 conclusions stand.** M5 remains the best estimator overall. D38's changes trade one failure for others.

## What this means for Paper 2

- D38 is reported as a documented negative follow-up.
  - Window position, as implemented, does not solve ties broken by arrival order.
  - Time weighting is not a safe default on real traffic.
- The most useful lesson for the paper is the interaction in finding 1: an estimator's features must break ties in the same direction as the team's triage.
- Further redesign on the same test streams would no longer be credible. A fix for finding 1 belongs in a later study with new data.
