# Findings: Kyoto 2006+ (D33) and the clean test of AV_dr (D32)

Run 2026-12-07 (`scripts/run_kyoto.py`), once. AnoShift subset files; detectors (random
forest and gradient boosting) trained on 2006-2009 without the time and the honeypot's
own detector outputs; reference 2010 (12 monthly windows; recall 0.980 / 0.987, false-
positive rate 4.6% / 4.7%); test 2011-2015, 60 monthly windows of 5,000 records; ten
label conditions, 50 label draws, delays in months; D20 rules for truth and alarms.
Nothing was tuned on Kyoto. Detailed tables: `<model>/test/table.csv` (D24 detectors, B,
B_ipw_ess), `<model>/test_per_class/` (D25), `<model>/test_sequential/` (PR_error,
PR_per_class, AV_ipw, AV_dr), `<model>/test/label_free.csv`.

## Ground truth

For both detectors, calibrated F1 stays within 0.05 of the 2010 reference until May 2013
and is degraded **from June 2013 to the end of 2015** (windows 30-60): one long harmful
event after 29 healthy months, real degradation over time as AnoShift reports.

## Results (both detectors, 10 conditions x 50 draws each)

| Method | Detected | Draws with any false alarm, random labels | ... alert-first | Median delay (months), random / alert-first |
|---|---|---|---|---|
| **AV_ipw (D29)** | 100% | **0%** | **0%** | 6-7 / 7-8 |
| **AV_dr (D32)** | 100% | **0%** | **0%** | 7-8 / 7-8 |
| B_ipw_ess | 100% | rf 4.7% (up to 16% with 20% labels), hgb 0% | rf 4%, hgb 0% | 18-20 / 20 |
| B (unweighted) | 100% random; 0% alert-first (all alarms before the event) | rf 4.7%, hgb 0% | 100% | 18-20 / – |
| PR_per_class (D28) | 100% | 0% | **100%** (24-29 false alarms per run) | 6-7 / 5-6 |
| PR_error (D28) | 100% | rf 4.7%, hgb 1.3% | 100% | 14 / 19-20 |
| Drift detectors, D24 and per-class D25, default and UNSW-tuned | 100% (most) | 90-100% (most), 7-22 false alarms per run | 100% | 5-9 |
| EDDM tuned (D24, D25) | 0-34% (one error stream); 80-100% (per class) | 0-1% | 0-12% | 7-32 |
| Label-free CBPE, ATC, output KS (once per detector) | 1 of 2 runs (CBPE, ATC), 2 of 2 (KS) | 1-2 false alarms in every run | – | – |

Delays are counted from the first degraded month and include the label delay (0, 5 or 10
months). With complete labels and no delay, AV_ipw and AV_dr alarm one month after the
degradation starts (median), B_ipw_ess 4 (rf) and 14 (hgb) months after.

## What we learn

1. **The proved monitors are the only ones without a false alarm and with full detection,
   on both detectors, in every condition.** AV_ipw and AV_dr raised no false alarm in any
   of their 1,000 Kyoto runs each, detected the 2013-2015 degradation in every run, and
   were the fastest methods without false alarms (median 6-8 months including the label
   delay, against 18-20 for B_ipw_ess).
2. **B_ipw_ess, false-alarm-free on every earlier dataset, false-alarmed on Kyoto**: with
   the random forest, in 4.7% of random-label draws (16% with 20% labels and no delay) and
   4% of alert-first draws. Its control is empirical, and this is where it ends; the paper
   reports it.
3. **Weighting remains necessary**: the same sequential test without weights
   (PR_per_class) false-alarmed in every alert-first draw (24-29 times per run), as did
   unweighted B. Published drift detectors false-alarmed in nearly every draw, as on LUFlow.
4. **D32 on clean data:** AV_dr met its success criterion (no more false alarms than AV_ipw
   and at least its detection) but brought no gain here: the Kyoto degradation is large
   and long, so AV_ipw already detects it in every draw. The doubly robust correction is
   therefore reported as a small, safe improvement for rare changes with few labels
   (D32 February results), not as a new main result.
