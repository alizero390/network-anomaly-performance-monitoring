# D27: LUFlow, six months of real university traffic

Design: `RESEARCH_DECISIONS.md` D27 and its amendment (approved 2026-12-06 before any LUFlow model or monitor run).

**Data.** The data is LUFlow (Lancaster University honeypots, labels from threat-intelligence correlation), github.com/ruzzzzz/LUFlow at commit db78471. It covers 238 day files from 19 June 2020 to 17 February 2021.

**Cleaning.** The fixed rules are recorded in `cleaning.csv` and `prepare.json`:

| Step | Flows |
|---|---:|
| Raw | 205.5 million |
| Outliers excluded | 25.3 million |
| Timestamps repaired | 18.0 million |
| Unrepairable, dropped | 0.57 million |
| Duplicates dropped | 0.31 million |
| Kept | 179.3 million |

The unrepairable timestamps are in 5 files. They are benign flows from 2–7 days earlier that LUFlow exported late; the largest case is 23% of the 2020-09-02 file.

**Windows.** Each day is one window of 5,000 flows sampled uniformly from that day (`days.csv`):

| Period | Use | Days |
|---|---|---:|
| June–July 2020 | Training | 43 |
| August 2020 | Validation | 31 |
| September 2020 – February 2021 | Test, used once | 164 |

17 days have no file and so no window. The test attack share falls from 42–45% (September–November) to 26–28% (December–January), and 11 test days have no attacks.

**Detectors.** Random forest and histogram gradient boosting, with the cic2 settings, trained on 999,999 June–July flows (`rf/summary.json`, `hgb/summary.json`). On August validation:

| Detector | Recall | False-positive rate | F1 |
|---|---:|---:|---:|
| Random forest | 0.9994 | 1.25% | 0.9917 |
| Gradient boosting | 0.9988 | 1.11% | 0.9923 |

**Reference.** The reference and the label-free thresholds come from August only and were frozen in `configs/luflow.toml` (commit 4fa3993) before the test windows were predicted:

| Detector | π0 | n_min |
|---|---:|---:|
| Random forest | 0.437 | 2 |
| Gradient boosting | 0.437 | 3 |

n_min is the frozen rule applied to recalls near 1. With these recalls, the chance that a single miss among n_min attacks fakes a recall drop is 0.13% (random forest) and 0.36% (gradient boosting), within the rule's 1%.

**Test run.** One test run per detector, with the D20 rules, the D14 label conditions and 50 label draws per condition. It used:

- B and B_ipw_ess;
- the six drift detectors at their library defaults and at the UNSW-tuned values, on one error stream (D24) and on per-class streams (D25);
- CBPE, ATC and output drift.

Outputs: `<model>/test/` and `<model>/test_per_class/`.

## Result: no harmful change, so every alarm is a false alarm

Ground truth uses all labels. For both detectors, 153 of the 164 test days are defined, and **none is harmful**: calibrated F1 never fell 0.10 below the August reference, although the attack share fell by a third. The test period therefore measures false alarms only.

**Mean number of false alarms per 164-day run** (and the share of label draws with at least one):

| Method | rf, random labels | rf, alert-first | hgb, random labels | hgb, alert-first |
|---|---:|---:|---:|---:|
| **B_ipw_ess** | **0 (0%)** | **0 (0%)** | **0 (0%)** | **0 (0%)** |
| B (no alert-first correction) | 0 (0%) | 6.6 (100%) | 0 (0%) | 4.6 (100%) |
| ADWIN, default, one stream | 45.1 (100%) | 44.2 (100%) | 33.6 (100%) | 34.9 (100%) |
| ADWIN, default, per-class | 55.4 (100%) | 63.5 (100%) | 39.9 (100%) | 43.2 (100%) |
| HDDM_A, default, per-class | 10.6 (100%) | 30.5 (100%) | 12.6 (100%) | 24.0 (100%) |
| Page-Hinkley, default, per-class | 37.5 (100%) | 53.6 (100%) | 22.4 (100%) | 34.3 (100%) |
| HDDM_W, default, per-class | 0 (0%) | 38.6 (100%) | 2.0 (99%) | 24.2 (100%) |
| EDDM, tuned, per-class | 0.3 (21%) | 1.5 (100%) | 0.6 (49%) | 2.2 (100%) |

Label-free methods (one run each):

| Detector | CBPE | ATC | Output drift (KS) |
|---|---:|---:|---:|
| Random forest | 3 false alarms + 1 borderline | 3 | 2 |
| Gradient boosting | 0 | 0 | 2 |

## What we learn

1. **On six months of real traffic, the evidence-aware monitor with the alert-first correction raised no false alarm**, for both detectors, in all ten label conditions and all 500 label draws.
2. **Every drift detector false-alarmed repeatedly**, on one error stream and on per-class streams alike. Per-class ADWIN, which nearly matched B_ipw_ess in the controlled scenarios (D25), raised 40–64 false alarms per run: on average, one every 3–4 days. Real traffic changes constantly, including its attack mix and, as here, its attack share. A change detector reports those changes; the monitor reports only changes that make the detector worse.
3. **Uncorrected B false-alarms under alert-first labels** (4.6–6.6 per run), as in the controlled scenarios. The inverse-probability correction removes all of them.
4. Output drift raised 2 false alarms for each detector; CBPE and ATC raised 3 for the random forest and none for gradient boosting.
5. LUFlow has no harmful event in the test period, so this dataset says nothing about detection. Detection evidence remains the controlled scenarios (D24–D26) and the CIC-IDS-2017 Friday events.
