# Findings: published baselines against Strategy B (D24)

Runs 2026-12-05 in the project's pinned environment (Python 3.13, `requirements.txt`,
`river` 0.27.0): validation 93 min, test 103 min (one-time), CIC-IDS-2017 Friday 30 min per
detector. Settings frozen in `configs/baselines.toml` (commit 5bc49f7) before the test run.
Decision and its three notes (two amendments, CIC protocol): `RESEARCH_DECISIONS.md` D24.

**Reproduction.** Strategy B computed inside `scripts/run_baselines.py` equals the D14 code
path (`ex.run_stream`) exactly: 500 of 500 checked rows on validation and on test
(`*/reproduction.txt`). The retrained CIC detectors reproduce all 56 numeric fields of the
committed `results/runs/cic2_*/summary.json`.

Methods: label-based drift detectors on the stream of errors of the labelled records (DDM,
EDDM, ADWIN, HDDM_A, HDDM_W, Page-Hinkley), each at the library default and tuned on 100
stable validation streams per labelling policy (most sensitive value of a grid on both
sides of the default with at most 5% of stable streams alarming); label-free CBPE, ATC and
output drift (KS on attack probabilities). Same scenarios, streams and label draws as B.

## 1. Controlled streams, February test (validation: same pattern, `validation/comparison.md`)

Stable and harmless streams: S0, H1-H3 (800 streams per condition). Harmful: X1, X2 and
their rare and gradual variants (1,200). Random labels: nine conditions pooled. 95% Wilson
intervals in `test/comparison.md`.

| Labels | Method | False alarms, stable + harmless | False alarms, H1 (fewer attacks) | Harmful detected | Rare-attack streams detected |
|---|---|---:|---:|---:|---:|
| random | **B** | **0.0%** | **0.0%** | **100.0%** | **100.0%** |
| random | HDDM_A default | 0.0% | 0.0% | 83.3% | 50.0% |
| random | HDDM_A tuned | 1.3% | 1.0% | 83.4% | 50.2% |
| random | HDDM_W default / tuned | 0.0% / 0.0% | 0.0% / 0.0% | 0.0% / 25.2% | 0.0% / 33.3% |
| random | Page-Hinkley default / tuned | 9.4% / 12.2% | 35.5% / 45.8% | 83.3% / 83.4% | 50.0% / 50.1% |
| random | ADWIN default / tuned | 22.9% / 33.4% | 84.8% / 97.3% | 83.3% / 83.6% | 50.0% / 50.9% |
| random | DDM default / tuned | 88.0% / 74.2% | 87.0% / 74.0% | 83.5% / 40.0% | 50.6% / 31.1% |
| random | EDDM default / tuned | 97.9% / 2.5% | 96.8% / 2.2% | 95.3% / 36.0% | 85.8% / 31.2% |
| alert-first | B (uncorrected) | 98.5% | 99.0% | 59.8% | 57.5% |
| alert-first | **B_ipw_ess** | **0.0%** | **0.0%** | **99.9%** | **99.8%** |
| alert-first | HDDM_A default / tuned | 5.6% / 17.1% | 22.5% / 67.5% | 81.5% / 91.8% | 95.2% / 99.5% |
| alert-first | HDDM_W default / tuned | 0.0% / 0.0% | 0.0% / 0.0% | 37.8% / 50.3% | 50.0% / 50.5% |
| alert-first | ADWIN, Page-Hinkley (both settings) | 25.0-27.5% | 100% | 100% | 100% |
| alert-first | DDM, EDDM default | 86.1%, 99.0% | 99.5%, 100% | 97.6%, 100% | 99.0%, 100% |
| no labels | CBPE | 25.0% | 100.0% | 100.0% | 100.0% |
| no labels | ATC | 6.5% | 0.0% | 83.3% | 50.0% |
| no labels | Output drift (KS) | 100.0% | 100.0% | 9.0% | 0.0% |

**Findings.**

1. **No published detector matches B.** Each either raises false alarms on stable or
   harmless streams, or misses harmful changes. The closest, HDDM_A at its default, has no
   false alarms under random labels but detects 83% of harmful streams.
2. **The error-rate detectors miss the rare hard-attack change.** On X1_hard_attack_mix_rare
   (attacks fall to 2% and shift to Fuzzers), random labels, test: every label-based detector
   detects at most 3.5% of the streams in any condition (0-1.8% pooled), except EDDM at its
   default (72%), which alarms on 98% of the stable and harmless streams, so its "detections"
   are not informative; B detects 99.9%. With fewer attacks, the
   extra missed attacks are too few to raise the overall error rate: error-rate monitoring
   cannot separate "fewer attacks" from "worse at catching attacks". Calibrated F1 can.
3. **The same mechanism makes ADWIN and Page-Hinkley raise false alarms on H1.** When
   attacks become rare there are fewer errors to count, and the detectors (Page-Hinkley in
   its default two-sided mode, ADWIN on any mean change) flag the fall of the error rate:
   ADWIN 85-97% of H1 streams, Page-Hinkley 36-46%.
4. **DDM is unusable at this error rate.** It raises false alarms on 71-88% of the stable and
   harmless streams (validation and test, default and tuned); no grid value up to a drift
   threshold of 20 standard deviations meets the 5% target on stable streams (`configs/baselines.toml`:
   no value meets the target). A check with simulated errors at a constant 2.5% rate gave
   alarms on 9 of 20 streams at threshold 20: the minimum of error rate plus spread that DDM
   tracks collapses towards zero when the first records after the warm-up are correct.
5. **Alert-first labels break every label-based detector** in one direction or the other,
   and uncorrected B too (98.5% false alarms). Only B_ipw_ess (weights and the
   effective-sample-size rule, D18) keeps false alarms at 0.0% and detects 99.9%.
6. **Label-free estimators confuse the attack share with harm or go stale.** CBPE raises a
   false alarm on every H1 stream: its calibrated probabilities assume the validation
   attack share. Output drift flags every test stream, harmful or not (its validation
   reference is stale on test, as for Strategy A). ATC is the best label-free method (6.5%
   false alarms) but misses the rare-attack changes.

**Delay (honest cost).** On streams that both detect, B is typically one window later than
the detectors (random labels, test: median B minus other = +1 window against HDDM_A default,
HDDM_A tuned and Page-Hinkley, +2 against ADWIN; B later on 53%, 70%, 87% and 100% of these
streams). This is the price of B's rule of two consecutive degraded cohorts; it buys the
absence of false alarms and the detection of the rare-attack changes.

## 2. Real February test windows in time order (degradation in windows 44-57)

`test/natural.csv`, `test/natural_inside_outside.csv`. Random labels, nine conditions:

| Method | Conditions with an alarm outside windows 44-57 | Alarms inside / outside (all nine conditions) |
|---|---:|---|
| **B** (D14 test run) | **0 of 9** | 14 / 0 |
| HDDM_A default / tuned | 6 / 9 of 9 | 12 / 9, 15 / 15 |
| HDDM_W default / tuned | 0 / 6 of 9 | 0 / 0 (silent), 9 / 9 |
| Page-Hinkley default / tuned | 6 / 9 of 9 | 33 / 48, 36 / 54 |
| ADWIN default / tuned | 9 / 9 of 9 | 66 / 156, 78 / 219 |
| DDM default | 9 of 9 | 57 / 150 |
| EDDM default | 9 of 9 | 87 / 252 |

Label-free (one run each): CBPE raised one alarm, at window 45, inside the degraded period
(a good result on this event); ATC 2 inside, 4 outside; output drift one alarm at window 2.

## 3. CIC-IDS-2017 Friday (real attack events; 50 label draws per policy)

Ground truth as D20. cic2_rf: two harmful events (port-scan variant, windows 56-71; DDoS,
windows 84-106). cic2_hgb: no harmful event, so every alarm is false or borderline.

| Detector, random labels (mean over nine conditions) | B | B_ipw_ess | HDDM_A default | ADWIN default | Page-Hinkley default | other detectors |
|---|---:|---:|---:|---:|---:|---:|
| cic2_rf: events detected | 82% | 82% | 88% | 100% | 100% | 47-100% |
| cic2_rf: draws with a false alarm | **0%** | **0%** | 100% | 100% | 100% | 47-100% |
| cic2_hgb: draws with a false alarm | **0%** | **0%** | 100% | 100% | 100% | 100% |

B misses some events with 20% labels: the port-scan windows are almost all attacks, so they
hold too few labelled normal records for a judged cohort, and B reports insufficient evidence
(the result of the thesis, Chapter 6). Under alert-first labels B_ipw_ess detects 1% of the
cic2_rf events with no false alarm: the random forest misses most attacks, and with 10% of
unflagged traffic audited the labelled attacks never reach n_min = 341, so B_ipw_ess reports
insufficient evidence (as in D20, condition pa90_pn10: 0.5%). Label-free (cic2_rf): CBPE
detected both events with no false alarm, ATC both with 2 false alarms, output drift one
with 3; cic2_hgb: CBPE 1, ATC 2, output drift 5 false alarms.

## 4. What this means for the paper

The comparison the three editors asked for supports the claim: with the labels a security
team actually produces, the standard drift detectors and label-free estimators either raise
false alarms or miss harmful changes, while Strategy B (with the alert-first correction) has
no false alarms on controlled streams, real test traffic or CIC-IDS-2017 Friday. To report
honestly: B is about one window later when both detect; HDDM_A at its default is a strong
detector under random labels apart from the rare-attack changes; CBPE did well on the two
real events and fails on attack-share changes.
