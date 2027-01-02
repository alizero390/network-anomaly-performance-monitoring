# Findings: window size (D31 c)

Run 2026-12-07 (`scripts/run_d31.py grid --set w2500 / w10000`), February validation
(check), then the test grid once per size: 10 scenarios x 200 streams x 10 label
conditions, 40 windows, change at window 21; n_min, m_min, pooling, thresholds and
horizon unchanged. The 5,000-record rows are the recorded D24/D28/D29 test results.

Pooled over conditions: share of stable and harmless streams with any alarm (7,200
random-label / 800 alert-first streams), share of harmful streams detected, median delay
in windows.

| Window | Monitor | False alarms, random | False alarms, alert-first | Detected, random | Detected, alert-first | Median delay |
|---|---|---|---|---|---|---|
| 2,500 | B | 0% | 93.8% | 88.9% | 62.7% | 9 / 8 |
| 2,500 | B_ipw_ess | 0% | **0%** | 88.9% | 96.9% | 9 / 11 |
| 2,500 | PR_per_class | 0% | 56.0% | 95.6% | 71.3% | 10 / 5 |
| 2,500 | AV_ipw | 0% | **0%** | 96.1% | 85.8% | 10 / 10 |
| 5,000 | B | 0% | 98.5% | 99.99% | 59.8% | 8 / 7 |
| 5,000 | B_ipw_ess | 0% | **0%** | 99.99% | 99.9% | 8 / 8 |
| 5,000 | PR_per_class | 0% | 92.5% | 98.8% | 87.3% | 9 / 5 |
| 5,000 | AV_ipw | 0% | **0%** | 99.0% | 90.3% | 9 / 8 |
| 10,000 | B | 0% | 100% | 100% | 64.5% | 6 / 6 |
| 10,000 | B_ipw_ess | 0% | **0%** | 100% | 100% | 6 / 6 |
| 10,000 | PR_per_class | 0% | 99.9% | 100% | 97.9% | 8 / 5 |
| 10,000 | AV_ipw | 0% | **0%** | 100% | 98.9% | 8 / 7 |

Median delay: random / alert-first, all harmful scenarios and delays pooled. Detection of
the unweighted monitors under alert-first labels counts streams detected after earlier
false alarms.

## What we learn

1. **The false-alarm result does not depend on the window size.** At 2,500, 5,000 and
   10,000 records, the two weighted monitors raised no alarm on any of 24,000 stable or
   harmless streams; the unweighted ones false-alarm under alert-first labels at every
   size, and more often with larger windows (more labels make the bias more visible).
2. **Small windows cost detection.** In the rare variants the attack share falls to 2%;
   with 2,500 records and 20% labels a window then holds about 10 labelled attacks, and
   five pooled windows (about 50) stay below n_min = 68, so B and B_ipw_ess report
   insufficient evidence and miss both rare changes (0%). AV_ipw, which needs no minimum,
   detects the rare false-positive burst in every stream but the rare hard-attack change
   in only 39%. Both rules need enough labels per change.
3. **Larger windows help both monitors and shorten the delay in windows** (although each
   window lasts longer in time).
