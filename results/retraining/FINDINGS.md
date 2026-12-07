# Findings: monitoring a self-updating detector (D34)

Run 2026-12-07 (`scripts/run_retraining.py`), once, on the Kyoto 2006+ test period
(2011-2015, 60 monthly windows of 5,000 records). Gradient-boosting detector, first trained
on a fixed 200,000-record sample of 2006-2009; retrained before test windows 7, 13, ..., 55
on that sample plus every labelled test record released by then (except the 3 most recent
released windows, held out as the new model's reference). Rules: never retrain (none),
retrain unweighted, retrain weighted by 1/q. Random 20% labels (delay 0) and alert-first
labels (delay 5), 10 label draws each (D33 seeds). Monitors restart after each retrain;
AV_ipw at level 0.05/10 per 6-window segment. Truth: the in-force model's calibrated F1
with all labels against its own reference (all labels on the holdout). Events are counted
within segments, so a long degradation counts once per segment it spans.

## Does retraining remove the harm? (`truth.csv.gz`, `harm.csv`)

| Labels | Rule | Mean calibrated F1 | Harmful windows (all) | Harmful windows, 2014-2015 |
|---|---|---|---|---|
| random 20% | none | 0.806 | 52% | 100% |
| random 20% | unweighted | 0.838 | 31% | 49% |
| random 20% | weighted | 0.847 | 32% | 50% |
| alert-first | none | 0.806 | 52% | 100% |
| alert-first | unweighted | 0.836 | 50% | 100% |
| alert-first | weighted | 0.838 | 50% | 99% |

With random labels, retraining every six months halves the harmful months; with
alert-first labels it removes almost none, because the labels it learns from hold few of
the attacks the detector now misses (they are labelled with probability 0.1) and arrive
five months late. Weighting the retraining labels changed little. **Retraining on the
labels a security team produces does not make monitoring unnecessary.**

## Monitors under model updates (`table.csv`; 10 draws, all segments)

| Labels | Rule | AV_ipw: events detected / runs with a false alarm | B_ipw_ess | PR_per_class |
|---|---|---|---|---|
| random 20% | none | 83% / 0% | 17% / 0% | 83% / 0% |
| random 20% | unweighted | 76% / 0% | 18% / 0% | 55% / 0% |
| random 20% | weighted | 75% / 0% | 17% / 0% | 51% / 0% |
| alert-first | none | 83% / 0% | 50% / 0% | 100% / 100% (28 false alarms per run) |
| alert-first | unweighted | 94% / 0% | 38% / 0% | 96% / 100% (23 per run) |
| alert-first | weighted | 100% / 0% | 40% / 0% | 100% / 100% (23 per run) |

## What we learn

1. **The proved monitor survives model updates.** Restarted with a new reference after
   each of nine retrains, AV_ipw raised no false alarm in any of the 60 runs and detected
   75-100% of the harmful segments; under alert-first labels it was the only monitor with
   high detection and no false alarm.
2. **The fixed-evidence monitor is too slow for six-month model lifetimes.** B_ipw_ess
   raised no false alarm but detected 17-50% of the harmful segments: a segment of six
   windows with 20% or alert-first labels often ends before two eligible degraded cohorts
   are released.
3. **The unweighted sequential test false-alarmed in every alert-first run**, with or
   without retraining, as on the fixed detectors.
4. **Caveat.** The new references are estimated from three windows of partial labels and
   the thresholds carry no confidence bound for that estimate, so AV_ipw's bound here is
   conditional on the reference; no false alarm was observed.
