# Findings: weighted anytime-valid monitor AV_ipw (D29)

Run 2026-12-07 (`scripts/run_av_monitor.py`). Validation grid first (a check only:
nothing is tuned), then the February test grid once, then real traffic once. Thresholds
are the committed D28 values (`configs/pr_baseline.toml`); bet grid, delta = 0.05 and
horizon (stream length) fixed in `nadmon.anytime_valid` before any run. Same streams,
label draws, release times and scoring as D24 and D28, so every comparison below is paired.

## Controlled test grid (`test/summary.csv`; 200 streams per scenario and condition)

**False alarms.** No alarm on any of the 8,000 stable or harmless streams (S0, H1, H2, H3
x 10 label conditions; 95% Wilson upper bound 0.05% overall, 1.9% per cell), and no alarm
before the change on any of the 12,000 harmful streams. Under alert-first labels: 0 of
800 stable and harmless streams (upper bound 0.48%). The D28 test without weights
(PR_per_class) alarmed on 92.5% of the same alert-first streams, and B without weights
on 93.5-100%.

**Detection** (share of harmful streams detected; median delay in windows):

| Scenario | random 100% | random 20% | alert-first (d5) | B_ipw_ess, alert-first (D18 grid, pa90_pn10_d5) |
|---|---|---|---|---|
| X1 hard attack mix | 100% (0) | 100% (1) | 100% (7) | 100% (8) |
| X1 gradual | 100% (7) | 100% (9) | 100% (15) | – |
| X1 rare | 100% (3) | 82% (12) | 42% (19) | 99% (10) |
| X2 false-positive burst | 100% (0) | 100% (0) | 100% (5) | 100% (8) |
| X2 gradual | 100% (6) | 100% (8) | 100% (11) | – |
| X2 rare | 100% (0) | 100% (0) | 100% (5) | 100% (7) |

Delays at delay 5 and 10 are the delay-0 values plus the delay. With alert-first labels,
AV_ipw is faster than B_ipw_ess on every non-rare change (X1 7 vs 8 windows, X2 5 vs 8)
but detects the rare hard-attack change in only 42% of streams (Wilson 35-49%) against
99%: when attacks fall to 2% of traffic and only 10% of predicted-normal records are labelled,
few missed attacks are seen, and each carries weight 10, so the bettor's wealth grows slowly.

## Real traffic (`natural.csv`, `cic2_*`, `luflow_*`; 50 label draws per condition)

**CIC-IDS-2017 Friday, random forest (2 harmful events).** AV_ipw detected both events in
every draw of every condition with no false alarm; with alert-first labels the median
delay was 5 windows (the label delay itself). B and B_ipw_ess detected 82% (random) and
1% (alert-first); PR_per_class 100% with delay 8.5. **Gradient boosting (no event):** no
alarm in any draw.

**LUFlow test period (164 days, no harmful event).** AV_ipw raised **no alarm in any of
the 1,000 runs** (2 detectors x 10 conditions x 50 draws). PR_per_class, the same test
without weights, raised 39.6 (random forest) and 17.4 (gradient boosting) false alarms
per run under alert-first labels.

**UNSW-NB15 test windows (87 windows, one label draw per condition).** With 100% labels
AV_ipw alarmed at windows 2, 44, 50 and 53, all windows whose calibrated F1 is at least
0.05 below the reference (`results/test_alarm_attribution/FINDINGS.md`: window 2 is a
real recall loss on Fuzzers); with 50% labels at 50 and 53. With 20% labels and with
alert-first labels it raised **no alarm and missed the degradation**, which B_ipw
detected at window 46 under alert-first labels. The dip is moderate (attack share 6.5%,
calibrated-F1 drop 0.10-0.20 in four non-consecutive windows), the same weak spot as the
rare hard-attack streams.

## What we learn

1. **The guarantee holds in practice.** On 8,000 controlled stable and harmless streams,
   1,000 LUFlow runs and 400 CIC gradient-boosting runs, AV_ipw never alarmed, under
   random and alert-first labels. This is the first monitor in this study whose
   false-alarm control is both proved (Ville's inequality on the weighted e-detector;
   D29 conditions: known labelling probabilities > 0 that depend only on the prediction)
   and observed under alert-first labels. Success criterion (1) of D29 is met.
2. **Weighting is what makes the sequential test usable under alert-first labels.** The
   same thresholds and data without weights (PR_per_class) false-alarm on 92.5% of
   controlled alert-first streams and 17-40 times per LUFlow run; with weights, never.
3. **It closes the CIC gap.** On the real CIC Friday degradation under alert-first labels
   AV_ipw detects 100% of events at the minimum possible delay, where B_ipw_ess detects 1%.
   Success criterion (2) of D29 (non-rare harmful scenarios at least as detected as by
   B_ipw_ess under alert-first labels) is met.
4. **It is weaker when harm is carried by few, heavily weighted labels.** Rare hard-attack
   changes under alert-first labels (42% vs 99%) and the moderate UNSW dip with 20% or
   alert-first labels are missed. B_ipw_ess and AV_ipw are complementary (fast and
   proved vs. robust with few labels); the paper reports both and does not claim one
   dominates. Combining them was not designed or run here.
