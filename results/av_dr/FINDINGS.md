# Findings: doubly robust anytime-valid monitor AV_dr (D32), February, CIC and LUFlow

Run 2026-12-07 (`scripts/run_av_dr.py`). **These results are indicative, not the clean
test**: D32 was designed after D29's results on these data were seen. The clean test is
Kyoto 2006+ (D33), still to come.

## Calibration (`validation/cap_choice.csv`; February validation grid, 200 streams)

No cap produced any alarm on a stable or harmless validation stream. Detection of the
harmful scenarios under alert-first labels: c = 0.05: 95.8%, 0.1: 95.6%, 0.2: 93.3%,
0.5: 90.5% (c = 0, i.e. no prediction: 94.2%). All the difference is in the rare
hard-attack scenario (65% at c = 0, 75% at c = 0.05, 43% at c = 0.5): a larger cap trusts
the validation calibrator more, and its predictions are wrong where the attack mix has
changed. **c = 0.05 was chosen and frozen** in `configs/av_dr.toml` before any test run.

## February test, new stream seeds (`test_new_seeds/`; 200 streams, salt 5)

AV_dr, AV_ipw and B_ipw_ess on the same new streams and label draws:

- **False alarms:** none of the three raised any alarm on the 8,000 stable or harmless
  streams.
- **Detection** differs only in the rare hard-attack scenario:

| Condition | AV_ipw | AV_dr | B_ipw_ess | AV_dr vs AV_ipw (McNemar) |
|---|---|---|---|---|
| alert-first | 44.5% (delay 18) | **52.5%** (19) | 98.5% (10) | 18 vs 2 discordant streams, p = 0.0004 |
| random 20% | 79.0% (12) | **85.0%** (11) | 100% (7) | 13 vs 1, p = 0.002 |

Every other harmful scenario is detected in 100% of streams by all three.

## Real traffic (`real/`; 50 label draws per condition)

- **UNSW-NB15 test windows:** with 20% labels AV_dr alarmed at window 50, a degraded
  window. AV_ipw raised no alarm there. With alert-first labels both still raised none
  (B_ipw detected at window 46). With 50-100% labels the alarms were the same as AV_ipw's.
- **CIC-IDS-2017 Friday, random forest:** both events detected in every draw of every
  condition. In 1 of 50 alert-first draws (2%) AV_dr also raised a false alarm.
- **CIC-IDS-2017 Friday, gradient boosting (no event):** one false alarm in 1 of 50 draws
  (2%) with 50% labels; that draw is shared by delays 0, 5 and 10.
- **LUFlow, 164 days:** no alarm in any of the 1,000 runs.

AV_ipw had no false alarm on CIC. AV_dr's 2% is within the proved 5% bound.

## What we learn

1. **The doubly robust correction helps, but only a little.** On new streams it detects
   significantly more rare hard-attack changes than AV_ipw (+8 points under alert-first
   labels, +6 with 20% labels) without false alarms on controlled streams. It also catches
   the real UNSW dip with 20% labels.
2. **It does not close the gap to B_ipw_ess** (52.5% vs 98.5% under alert-first labels).
   What remains is the cost of a time-uniform guarantee when a change is carried by very
   few labelled missed attacks (about 2 per window here). Better predictions cannot remove
   it, because the validation calibrator is wrong exactly where the attack mix has
   changed; that is why larger caps did worse.
3. **For the paper:** AV_dr replaces AV_ipw as the proved monitor only if Kyoto confirms
   the gain. Otherwise the paper reports AV_ipw and this as a negative-leaning finding.
   The practical answer to "few labels, rare attacks" remains more audit labels (D30) or
   the fixed-evidence monitor B_ipw_ess, whose control is measured rather than proved.
