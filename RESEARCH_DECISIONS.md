# Research Decisions and Methodological Record

This document records approved methodological decisions, provisional choices, and unresolved questions.

Decisions should only be changed when supported by research evidence or an explicitly documented methodological revision.

## 1. Research Design

The research compares three monitoring strategies:

- Strategy A: Input-distribution monitoring.
- Strategy B: Delayed performance-based monitoring.
- Strategy C: Combined input warning and performance confirmation.

The central distinction is:

Input-distribution change does not necessarily imply anomaly detector performance degradation.

Genuine degradation must be established using measured classifier performance against ground-truth labels.

## 2. Baseline Classifier

Initial baseline:

- Algorithm: Random Forest.
- Number of trees: 200.
- Class weighting: balanced.
- Random seed: 42.
- Parallel processing: n_jobs = -1.
- Classification threshold: 0.5.

The classifier is initially frozen during monitoring experiments.

Any future adaptation experiment must be separately designed and documented.

## 3. Performance Degradation Definition

Primary metric: F1-score.

Initial operational rule:

A window indicates degradation when:

F1_current <= F1_reference - 0.05

Confirmation requires the condition to hold for two consecutive eligible evaluation windows.

Additional rules:

- Reference F1 must be established from a justified stable validation period.
- Only labels released by the current monitoring time may be used.
- Insufficiently labelled windows are ineligible.
- Ineligible windows must not be interpreted as evidence of stable performance.
- The 0.05 threshold is an operational threshold, not a statistical significance claim.

Planned sensitivity analysis:

- Absolute F1 reduction of 0.03.
- Absolute F1 reduction of 0.05.
- Absolute F1 reduction of 0.10.

**Status:** The operational rule is approved provisionally. The reference period and minimum labelled sample requirement remain unresolved.

**Changed 2026-11-12 (see section 16, D5):** the primary monitored metric for Strategy B
is now calibrated F1; plain F1 remains as a comparison variant. The 0.05 threshold and
the two-window rule are unchanged; the reference period (D6) and the minimum labelled
sample (D8) are now resolved.

## 4. Strategy A — Input-Distribution Monitoring

### Numerical Features

Use the Kolmogorov-Smirnov test for numerical feature distribution comparisons.

### Categorical Features

Use the chi-square test or another justified categorical distribution test.

Do not apply the Kolmogorov-Smirnov test to categorical features.

### Multiple Testing

Apply Benjamini-Hochberg correction to account for multiple feature-level statistical tests.

Initial candidate significance threshold:

0.01

### Combined-Feature Warning

**Selected primary approach: Combined-feature warning.**

Raise a distribution warning when a validation-calibrated minimum proportion of monitored features demonstrate statistically significant changes after multiple-testing correction.

Individual-feature warnings should also be retained for later analysis and ablation.

The combined-feature threshold must be selected using validation data, not test data.

A Strategy A warning means that the observed input distribution has changed. It does not establish that detection performance has degraded.

Additional concerns:

- High-cardinality categorical features.
- Sparse categories.
- Multiple-testing effects.
- Sensitivity to window size.
- Statistical significance versus practical significance.

**Status:** Primary design selected. Calibration and implementation remain pending.

## 5. Strategy B — Delayed Performance-Based Monitoring

Use stored classifier predictions matched to their original flow or evaluation-window identifiers.

Ground-truth labels must be used only after their simulated release.

Primary monitoring signal:

F1-score calculated from available labelled prediction cohorts.

Rules:

- Maintain a fixed reference F1.
- Apply the provisional 0.05 absolute reduction threshold.
- Require two consecutive eligible windows.
- Mark insufficiently labelled windows as ineligible.
- Do not treat missing labels as evidence of stable performance.

### Label Delay and Availability

Initial experiment grid:

| Label Delay | Label Availability |
|---|---|
| 0 windows | 100%, 50%, 20% |
| 5 windows | 100%, 50%, 20% |
| 10 windows | 100%, 50%, 20% |

This produces nine initial combinations.

Partial availability will initially be simulated through reproducible random selection independent of class and prediction.

This is a simplifying assumption. Biased or class-dependent label availability must be discussed as a limitation and potential future experiment.

### ADWIN

ADWIN is retained as a possible later comparison.

A change in error rate detected by ADWIN is not equivalent to a confirmed F1 degradation event.

It must not replace the primary F1-based operational definition.

### Important Implementation Requirement

Predictions must retain identifiers and timestamps so that delayed labels can be matched to the correct original observations or evaluation cohorts.

Labels must not be assigned to whichever window happens to receive them.

### Minimum Labelled Sample Size

A minimum sample requirement must be established before a window is eligible for F1 evaluation.

The requirement should consider:

- Number of labelled observations.
- Presence of both classes.
- Reliability and stability of the F1 estimate.

**Status:** Monitoring concept and initial experiment grid approved. Minimum sample size and detailed label-release mechanics remain pending.

## 6. Strategy C — Combined Monitoring

The combined strategy uses input-distribution warnings and delayed performance confirmation.

Initial states:

1. Normal.
2. Provisional warning.
3. Confirmed degradation.
4. Unconfirmed warning.

### Warning Path

Strategy A can raise a provisional warning when its combined-feature threshold is crossed.

### Confirmation Path

Strategy B confirms genuine performance degradation using the approved F1-based rule.

### Independent Confirmation

A direct performance-confirmation path must remain available even when Strategy A has not raised a warning.

This prevents the combined strategy from missing degradation simply because the input monitor did not issue a warning.

### Warning Association

A later performance-confirmed degradation may be associated with an earlier input warning only within a predefined warning association period.

The association period must be calibrated using validation data.

### Required Event Categories

Record separately:

1. Degradation preceded by an input warning.
2. Degradation detected by performance monitoring without an earlier input warning.
3. Input-distribution warning never confirmed as performance degradation.

Report warning lead time and unconfirmed warnings.

The combined strategy must be evaluated experimentally rather than assumed to be superior.

**Status:** Architecture approved. Warning association period and implementation remain pending.

## 7. Dataset Decisions

Dataset: UNSW-NB15.

Data location: set per machine in `configs/paths.toml` (development machine: `E:\UNSW-Dataset Original`).

Working repository: `network-anomaly-performance-monitoring` on GitHub.

Rules:

- Never modify original raw CSV files.
- Preserve the original 49-column mapping.
- Treat January and February capture sessions separately.
- Use chronological ordering for the February experimental split.
- Preserve the frozen training, validation, and test boundaries.
- Fit preprocessing only on training data.
- Do not use test labels during monitoring calibration.

February split:

| Partition | Records |
|---|---:|
| Training | 726,426 |
| Validation | 290,575 |
| Testing | 435,843 |

## 8. Feature Selection Decisions

Initial baseline feature set:

23 numerical features:

sport, dsport, dur, sbytes, dbytes, sttl, dttl, sloss, dloss, Sload, Dload, Spkts, Dpkts, swin, dwin, trans_depth, res_bdy_len, Sjit, Djit, Sintpkt, Dintpkt, synack, ackdat.

3 categorical features:

proto, state, service.

Target:

Label.

The attack_cat column is excluded.

### Excluded Features

The following features are excluded from the initial baseline for the stated reasons:

- srcip and dstip: identity memorization risk.
- stcpb and dtcpb: high cardinality and connection-specific information.
- smeansz and dmeansz: deterministic relationships with byte and packet counts where defined.
- Stime and Ltime: chronology information rather than initial model inputs.
- tcprtt: exactly equal to synack + ackdat in the audited records.
- is_sm_ips_ports: deterministic transformation of IP and port information.
- ct_state_ttl: strong label association and unresolved construction provenance.
- ct_flw_http_mthd, is_ftp_login, ct_ftp_cmd: missingness, file-dependent behaviour, or unexpected values.
- ct_* features from indices 40 to 46: construction semantics and temporal information concerns.
- attack_cat: target-related information.

These are initial conservative decisions. Appropriate feature ablation experiments may revisit them.

### Destination Port Conversion

The dsport feature contains 241 hexadecimal values represented as:

0xcc09

These values represent decimal port 52233.

The model pipeline must convert hexadecimal and decimal representations correctly.

**Extension (2026-11-08, January session).** The January session contains values the
February session does not: `sport` has 6 hexadecimal values (`0x000c` x4, `0x000b` x2),
and 9 port values are `-` (2 in `sport`, 7 in `dsport`), meaning no port (e.g. ICMP or
ARP traffic). Decisions:

- `sport` uses the same decimal/hexadecimal conversion as `dsport`.
- `-` is encoded as -1, which cannot be a real port. This keeps every record, so the
  January split and windows are unchanged. Dropping the records or keeping them as
  missing values were the alternatives considered.
- Any other non-numeric port value still stops preprocessing.

February contains no `-` ports and no hexadecimal `sport` values, so February features,
the baseline and `feb_hgb` are unaffected.

Original raw CSV files must remain unchanged.

## 9. Validation and Test Separation

Training data is used to fit the baseline classifier and preprocessing.

Validation data is used to:

- Calibrate monitoring thresholds.
- Investigate the stable reference period.
- Select minimum labelled sample requirements.
- Calibrate warning association periods.
- Select other monitoring parameters.

Test data is reserved for final evaluation.

Test results must not be used to tune thresholds or modify the monitoring methodology.

## 10. Evaluation Decisions

The six primary metrics are:

1. Event recall.
2. Alert precision.
3. False alerts.
4. Detection delay.
5. Missed degradation events.
6. Warning lead time.

Additional reporting:

- Unconfirmed warnings.
- Input-distribution detection results.
- Performance-confirmation delay.
- Computational overhead.

Report detection delay in windows and elapsed time.

Event matching, repeated-alert counting, and warning association rules must be formally specified before final evaluation.

Experiments should use reproducible seeds and repeated runs where appropriate.

Confidence intervals or other suitable uncertainty estimates should accompany important comparisons.

## 11. Controlled Scenario Requirements

The research must include:

### Stable Scenario

Traffic distribution and detector performance remain stable.

Purpose: Measure false alarms.

### Harmless Shift Scenario

Input distribution changes without genuine performance degradation.

Purpose: Test whether distribution warnings are incorrectly interpreted as harmful degradation.

### Harmful Shift Scenario

A controlled traffic change causes measurable detector performance degradation.

Purpose: Evaluate genuine degradation detection.

### Delayed and Partial Label Scenarios

Repeat relevant experiments using the planned delay and label-availability combinations.

Natural traffic variation must not automatically be treated as a verified harmless or harmful event.

Controlled experiments must establish known event conditions.

## 12. Unresolved Methodological Questions

The following questions remain open:

1. Which validation windows provide a defensible stable reference period?
2. What minimum number of labelled observations is required for eligible F1 evaluation?
3. How should high-cardinality and sparse categorical features be monitored?
4. What minimum proportion of changed features should raise a Strategy A warning?
5. What warning association period should Strategy C use?
6. How should repeated alerts be counted?
7. How should overlapping or adjacent degradation events be matched?
8. How should biased or class-dependent label availability be investigated?
9. What statistical method is most appropriate for comparing repeated experimental results?
10. How can controlled harmless and harmful traffic changes be constructed without introducing unintended confounding factors?

## 13. Robustness Runs (added 2026-11-08)

To test whether the attack-share findings generalise beyond one model and one capture
day, the same analysis is repeated on additional runs. These do not replace the
February Random Forest baseline or its frozen split.

**January split.** The January 22-23 session is split on its own with the February
rule: chronological, first 50% training, next 20% validation, last 30% test, each
boundary moved forward to the end of its timestamp group. Records outside both
sessions stop the run. The January test partition is never loaded. Implemented in
`src/nadmon/sessions.py`.

**January has no attacks in its default validation partition (2026-11-08).** With the
50/20/30 rule, January's training partition has 4.09% attacks and its validation
partition (217,442 records) has none, so detection performance cannot be measured there.
Decision (approved 2026-11-08): January becomes a **replication-only session with no
held-out test**. Its whole attack timeline, including the last 30%, may be inspected
(`scripts/describe_session.py`) to choose a split with attacks in both training and
validation; that split will be recorded here before use. February's test partition stays
unseen. `train_model.py` now stops if any partition has fewer than 100 attacks.

**January split (approved 2026-11-08).** The January timeline
(`results/sessions/jan/`) shows all 22,215 January attacks (2.04% of the session) in a
two-hour burst, 11:49-13:49 UTC, covering the first 38 of 218 windows; the remaining
traffic contains no attacks. Rule `attack_period_50_50`:

- Attack period: from the session start to the end of the timestamp group of the last
  attack.
- Training: the first 50% of the attack period's records; validation: the rest. Both
  boundaries at timestamp-group ends.
- Attack-free traffic after the attack period is not used. There is no January test set.

Alternatives considered: a 40/60 split (more validation windows, weaker model) and
extending validation into the attack-free traffic (mixes a second question into the
run). Expected size: about 95,000 training records and about 19 validation windows, so
the first-10-window reference leaves about 9 monitored windows and the per-period
Fuzzers analysis is skipped. January results are therefore a smaller, supporting
replication, not a second primary experiment.

**Second model.** Histogram gradient boosting (`src/nadmon/models.py`): 200 iterations,
learning rate 0.1, early stopping off, balanced class weights, native categorical
handling, random state 42. Settings are fixed in advance and not tuned on validation
data, matching the Random Forest's treatment.

**Runs.** `feb_hgb`, `jan_rf`, `jan_hgb` (`scripts/train_model.py`), each analysed with
`scripts/analyze_attack_share.py --run <name>` and compared with
`scripts/compare_runs.py`. The analysis settings (window size 5,000, low-share split
12%, Strategy B rule, first-10-window reference, resampling seed) are identical across
runs.

## 14. Second Dataset: Improved CIC-IDS-2017 (added 2026-11-09)

**Data.** The improved CIC-IDS-2017 of Engelen et al. (2021), in the IEEE CNS 2022
version by Liu et al. (five day files, Monday-Friday, 2,099,976 flows, 91 columns),
profiled in `results/cicids2017_profile/`. Each attack type runs in its own 1-2 hour
block and each day introduces new attack types, so the within-window category-mix
analysis of UNSW-NB15 does not carry over directly. CIC-IDS-2017 instead tests whether
monitoring separates real degradation (unseen attack types) from harmless change
(attacks stopping).

**Decisions (approved 2026-11-09).**

- **Split:** train on Monday-Thursday (time-sorted), monitor Friday (time-sorted).
  Friday contains Portscan (similar to Thursday's Infiltration-Portscan), DDoS (related
  to Wednesday's DoS), Botnet (unseen) and long attack-free stretches. No test set is
  held out. Alternative considered: train Monday-Wednesday, monitor Thursday-Friday.
- **Attempted flows** (failed attack connections, 12,926 flows) are labelled BENIGN,
  as in the dataset authors' own benchmark (Engelen et al. 2021). Alternatives
  considered: excluding them, or labelling them as attacks.
- **Invalid values:** the 8 rows with infinite `Flow Bytes/s` or `Flow Packets/s` are
  dropped; negative header lengths (about 790 rows) are kept as recorded.
- **Features** (consistent with the UNSW-NB15 decisions): identifiers (`id`, `Flow ID`,
  `Src IP`, `Dst IP`, `Timestamp`) are excluded; ports are kept; `Protocol` is
  categorical; all other columns are numeric features. The port ablation in TODO
  applies to both datasets.
- **Timestamps** carry no time zone; they are used as given.
- **Models:** the same Random Forest and gradient boosting settings as for UNSW-NB15.

**Undefined window metrics.** Windows without attacks make recall, balanced accuracy
and MCC undefined. They are recorded as NaN and treated as ineligible: the Strategy B
rule skips them (they neither count towards nor break a run of drops). F1 is 0 in a
window with no attacks but at least one false positive, and NaN only when it is 0/0.
UNSW-NB15 results are unchanged by this rule because every UNSW-NB15 window contains
attacks.

## 15. Decision Change Policy

When a methodological decision changes:

1. Record the original decision.
2. Explain why the change is necessary.
3. Record supporting experimental or literature evidence.
4. Update the relevant implementation and tests.
5. Record the change in CHANGELOG.md.
6. Preserve the ability to reproduce earlier experiments where possible.

Do not silently change research thresholds, dataset splits, feature definitions, or event-matching rules.

## 16. Strategy Design Decisions (approved 2026-11-12)

All decisions D1-D14 of `STRATEGY_DESIGN_SPEC.md` were approved by Ali on 2026-11-12. The
spec holds the full text and evidence; the essentials:

| # | Decision |
|---|---|
| D1 | Calibrate every threshold on February validation; evaluate once on February test, after all calibrated values are frozen in `configs/strategies.toml` |
| D2 | New CIC-IDS-2017 runs `cic2_rf`, `cic2_hgb`: train Monday-Wednesday plus the first 50% of Thursday, validate on the last 50% of Thursday, monitor Friday; Paper 1 runs unchanged |
| D3 | Scenarios S0, H1-H3, X1-X2 built by resampling real records from strata (attack category; benign `service|proto|state`); 40 windows, onset at window 21 |
| D4 | Ground truth from expected calibrated F1: harmful if it falls by at least 0.10; harmless if it changes by less than 0.02 and the stratum mix moves by at least 0.10 (total variation) |
| D5 | Strategy B monitors calibrated F1 (reference share = pooled validation share); plain F1 kept as variant B-F1 |
| D6 | B reference = pooled calibrated F1 over all validation windows, fixed before monitoring |
| D7 | Labels released at the end of window w + d (d = 0, 5, 10); availability 100/50/20% independent of class; plus one alert-first condition (0.9 / 0.1) |
| D8 | Eligible cohort: at least n_min labelled attacks (n_min = ceil(2.326^2 r(1-r)/0.05^2); 68 for feb_rf) and 500 labelled normal records; short cohorts pooled with later windows up to 5 windows |
| D9 | B alarm: drop of at least 0.05 below the reference in 2 consecutive eligible cohorts |
| D10 | Strategy A: KS (numeric), chi-square with sparse categories merged (categorical), Benjamini-Hochberg at 0.01; warn when a proportion q of features changed in 2 consecutive windows; q calibrated for at most 5% false warnings on S0 validation streams |
| D11 | Strategy C in two variants: passive (labels A warnings as confirmed or not) and active (during a warning, B confirms on one flagged cohort); association period L = d + 5, then calibrated on validation harmful scenarios (95% of warning-to-confirmation gaps) |
| D12 | One event per controlled stream; alarm state with re-arm after 2 unflagged eligible cohorts; true alert = alarm after onset on a harmful scenario |
| D13 | 200 streams per scenario and condition, paired across strategies; Wilson intervals, bootstrap intervals for delays, McNemar and Wilcoxon tests |
| D14 | Grid: 6 UNSW-NB15 scenarios plus natural CIC Friday; 9 + 1 label conditions; strategies A, B-F1, B, C-passive, C-active; models feb_rf (primary), feb_hgb, cic2_rf, cic2_hgb |

**Change record for D5 (section 15 policy).**
1. Original decision (section 3): primary metric F1.
2. Reason: window F1 depends on the attack share, so an F1-based rule raises alarms when
   only the share changes; under D4, scenario H1 would be "degraded" by F1 although the
   model is unchanged.
3. Evidence: Paper 1 simulation (`results/robustness_summary.md`, calibrated F1 section):
   at 1% attacks, plain F1 false-alarms in 100% of UNSW-NB15 streams, calibrated F1 in
   0-0.5%; calibrated F1 still flags both January false-positive bursts.
4. Implementation and tests: `nadmon.attack_share.calibrated_f1`, `nadmon.strategies`.
5. Recorded in CHANGELOG.md.
6. Reproducibility: plain F1 remains available as variant B-F1.

**Additions approved 2026-11-12 after the full validation run** (`results/strategies/validation/FINDINGS.md`):

| # | Addition |
|---|---|
| D15 | Variant B_ipw: Strategy B on inverse-probability-weighted cohort counts, using the known labelling probabilities of each condition (alert-first: 0.9 for predicted attacks, 0.1 for predicted normal). Motivation: under alert-first labels, B false-alarmed on every stable stream and missed most harmful changes |
| D16 | Variant A_natural (and C_active_natural): Strategy A's threshold set on the real time-ordered validation windows (at most 5% of windows flagged) instead of resampled stable streams. Motivation: as calibrated (q = 0.038), A flagged 100% of real validation windows |
| D17 | Label-bias study for Paper 2 (approved 2026-11-15; grid fixed in `src/nadmon/label_bias.py` before any run): labelling policies p_alert in {1.0, 0.9, 0.7, 0.5} x p_normal in {0.5, 0.2, 0.1, 0.05, 0.02, 0.01} (the two smallest = audit sampling of unflagged traffic); wrong weights (p_normal halved or doubled, p_alert 0.7 instead of 0.9) for (0.9, 0.1) and (0.9, 0.02); random 100% and 20% as references; delay 5; strategies B_F1, B, B_ipw and B_ipw_eff (pooling and eligibility on weighted counts); scenarios S0, H1, X1, X2 and the `_rare` variants. Nothing is calibrated, so the study runs on validation and, as confirmation, on the test partition |
| D18 | Variant B_ipw_ess (approved 2026-11-15, after the validation label-bias run and **before** the test run): a cohort is eligible when the Kish effective sample size of its weighted labelled attacks is at least n_min and that of its weighted labelled normal records at least m_min (`nadmon.labels.kish_ess`). Motivation: at 1-2% labelling of normal traffic the raw-count rule lets a false-positive burst create eligibility (an artefact), and the weighted-count rule (B_ipw_eff) admits noisy cohorts. Also fixed: pooling kept weighted counts as integers (at most one count per cohort); the validation label-bias run is repeated |
| D19 | Second detector for the label-bias study (approved 2026-11-15, before any feb_hgb label-bias run; planned in D14): feb_hgb (histogram gradient boosting, same February split). Grid, scenarios rule, alarm rule, pooling and stream settings stay frozen; only the detector's own recall, n_min and reference F1 values are taken from its validation predictions, written to `configs/reference_feb_hgb.toml` and committed before the test run. Scenarios are rebuilt with the same rule from feb_hgb's stratum rates, so a scenario may be harmful for one detector and not the other (recorded in `scenarios.csv`). The test run checks that the saved model reproduces its validation predictions |
| D20 | CIC-IDS-2017 in the label-bias study (approved 2026-11-16, after the cic2 training runs and before any CIC label-bias run): the cic2 detectors raise almost no false positives (0 of 110,191 validation and 0-2 of 292,611 Friday normal flows) and the validation half of Thursday holds one attack type, so resampled scenarios cannot be built. Friday is monitored in time order instead (`nadmon.natural_bias`, `scripts/run_label_bias_cic.py`): reference from the validation half of Thursday (pi0 = its attack share); all other settings frozen; window ground truth = calibrated F1 with all labels, defined with at least n_min attacks, harmful at a drop of at least 0.10; events = runs of harmful windows; alarms judged on their cohort (true at a drop of at least 0.10, false below 0.05, else borderline); the 32 label conditions of D17 with 200 label draws each. Expected new effect: without false positives, alert-first labels inflate recall, so the bias hides degradation instead of causing false alarms |
| D21 | Strategy A with a moving reference (approved 2026-11-23, after the one-time test run of D1-D14 and before any D21 run). Reason: on test, A with its fixed validation reference warned on 100% of streams before any change, because test traffic already differed from the reference. Variant **A_rolling** (no labels): window w is compared with a reference sample (20,000 records) from windows w-14..w-5 (lookback 10, gap 5); windows without a full reference are not judged. Ablation **A_anchored** (uses labels): the reference is the 10 most recent windows that B judged healthy (eligible, unflagged cohorts whose labels were released by window w); run under d5_p100 and d5_p20 only, q calibrated under d5_p100. **C_active_rolling**: C active with A_rolling's warnings. Everything else frozen (D10, D11): KS/chi-square, Benjamini-Hochberg at 0.01, q = smallest value with at most 5% of 100 stable validation streams warned, 2 consecutive windows, L per delay calibrated on harmful validation streams; frozen in `configs/strategy_a_rolling.toml`, then one test run (`scripts/run_strategy_a_rolling.py`). Streams and label draws are those of the earlier runs, so B is reproduced and the variants are paired. Expected: A_rolling stops warning before the change and warns on abrupt changes; it may miss gradual changes (the reference drifts with them). Success on test: at most 10% of stable (S0) streams with a warning for A_rolling (harmless input changes H1-H3 are expected to be warned, as in D10), and C_active_rolling faster than B in clearly more harmful streams than C_active's 26%. A failure is reported as a finding. |
| D22 | Strategy A with a minimum effect size (approved 2026-11-23, after the D21 test run and before any D22 run). Reason: on real windows in time order, A with a rolling reference flags every window (median 92% of features changed): with 5,000 records per window the tests detect differences too small to matter. A feature counts as changed only if its Benjamini-Hochberg adjusted p-value is at most 0.01 **and** its effect size is at least epsilon: the Kolmogorov-Smirnov statistic (numeric) or the total variation distance of the category mix (categorical). Calibration on validation only: epsilon = smallest value of {0.02, 0.03, 0.05, 0.075, 0.10, 0.15, 0.20, 0.30} for which at most 5% of the judged real validation windows (time order, rolling reference, D21's q) are flagged (the largest value if none qualifies); then q recalibrated on the 100 stable validation streams (at most 5% with a warning). Everything else from D21 unchanged (reference w-14..w-5, 20,000-record sample, two consecutive windows, L). Variants **A_floor** and **C_active_floor**; frozen in `configs/strategy_a_floor.toml`, then one test run (`scripts/run_strategy_a_floor.py`). Expected: few warnings on real traffic; detection of harmful changes may fall where they move features only a little. Success on test: at most 10% of judged real test windows flagged, at most 10% of stable streams with a warning, at least 80% of harmful streams detected by A_floor, C_active_floor never slower than B. A failure is reported as a finding. |
| D23 | Two analyses for Chapter 6 (approved 2026-11-26, before either was run). **(1) Attribution of the real test alarms** (`scripts/attribute_test_alarms.py`, `nadmon.window_attribution`): descriptive only. Each of the 87 time-ordered test windows is described with all labels (attacks, recall, FPR, calibrated F1, attack-category mix); a window is flagged at a calibrated-F1 drop of at least 0.05 below the frozen reference and given one cause with the Paper 1 rules (too few attacks < n_min; missed attacks: recall at least 0.05 below the validation recall; false-positive burst: FPR above max(2 x validation FPR, 0.5%); otherwise attack-share effect); the most-missed category and the flagged windows' category mix against the other windows are reported. Nothing is tuned or changed. **(2) Sensitivity of B's alarm drop** (planned in section 3, D9; `scripts/run_threshold_sensitivity.py`): drops 0.03 and 0.10 instead of 0.05, everything else from `configs/strategies.toml`; only B, B_F1 and B_ipw (A does not depend on the drop); same scenarios, streams and label draws as D14; drop 0.05 rerun as a reproduction check. Validation first (full run, committed), then one test run. The thesis threshold stays 0.05 whatever the result: this is a sensitivity analysis, not a recalibration. Expected: 0.03 detects earlier but raises false alerts on stable and harmless streams, most with 20% labels; 0.10 equals the harm boundary of D4, so detection falls and delays grow. |
| D24 | Published baselines (approved by Ali Raza 2026-12-05, before any baseline code was run on validation or test). Reason: three journals rejected Paper 1 for missing comparison with published methods. **Label-based**, fed exactly the label draws of Strategy B in each condition (same seeds, records labelled in the same order, a window's labels released at window w + d): DDM, EDDM, ADWIN, HDDM_A, HDDM_W and Page-Hinkley from `river` 0.27.0, on the stream of errors of the labelled records (1 = wrong prediction). A drift signal while processing window w's labels is an alarm on data window w, raised at w + d; the detector continues (river resets it). Each detector in two settings: **default** (library defaults, as other papers use them) and **tuned** (one sensitivity parameter per detector set, per label condition, to the most sensitive value of a fixed grid for which at most 5% of 100 stable validation streams raise any alarm, the rule of D10). **Label-free**, from the frozen model's attack probabilities: **CBPE** (Kivimaki et al. 2025, NannyML): probabilities calibrated by isotonic regression on the Strategy A reference half of validation; expected confusion counts per window give an estimated calibrated F1 at pi0; alarm with B's rule (drop of at least 0.05 from the CBPE estimate on the reference half in two consecutive windows, re-arm after two). **ATC** (Garg et al. 2022): threshold on the maximum class probability chosen on the reference half so the share above it equals validation accuracy; estimated accuracy per window; alarm when it falls below the reference by a margin set on 100 stable validation streams with the D10 rule, two consecutive windows. **Output drift** (Rabanser et al. 2019): KS test of each window's attack probabilities against the reference half; alarm after two consecutive windows whose KS statistic exceeds a threshold set by the D10 rule. Label-free methods have no label condition. Same scenarios, streams and conditions as D14 (random grid and alert-first), B recomputed on every stream as a reproduction check against D23's 0.05 rerun; then the real February test windows and CIC-IDS-2017 Friday (cic2 detectors, retrained with the committed script and checked against the committed metrics). Settings frozen in `configs/baselines.toml` and committed before the test run; test used once. Expected: default detectors (EDDM above all) false-alarm on stable streams; tuned detectors false-alarm on H1, because the error rate also falls when attacks become rare, or detect late or not at all with 20% labels and alert-first labels; CBPE and ATC miss X1 (the detector is confidently wrong on Fuzzers) and drift with the attack share; output drift flags every real test window, as Strategy A did. Success criterion for the paper: whatever the result, it is reported; if a baseline matches B's detection with no false alarms, the paper says so. |
| D25 | Label-based drift detectors on per-class error streams (approved by Ali Raza 2026-12-06, before any D25 code was written or run). Reason: in D24 the error-rate detectors read one stream of errors, whose rate mixes recall and false-positive rate with the attack share (error rate = s(1 - R) + (1 - s) FPR), so a fall in attack share lowers the error rate even when recall falls; a reviewer can say a fairer baseline separates the classes. Design: each D24 detector runs on two streams of the same labelled records, in the same order and with the same release times: a **miss stream** of labelled attacks (1 = attack predicted normal) and a **false-positive stream** of labelled normal records (1 = normal predicted attack); one detector instance per stream, same parameter for both; an alarm on either stream is an alarm on its window. Settings: library default, and tuned per labelling policy with the D10 rule (most sensitive value of the D24 grid for which at most 5% of 100 stable validation streams raise any alarm), the per-policy run and delay shift of the D24 amendment; frozen in `configs/baselines_per_class.toml` and committed before the test run. Same scenarios, streams, label draws and test use as D24 (random grid and alert-first), then the real February test windows, CIC-IDS-2017 Friday and LUFlow (D27). Expected: fewer false alarms than D24 on harmless share changes (H1) and better detection of X1, because the miss stream sees the recall drop directly; but with 20% labels the miss stream is short, so detection is slow, and under alert-first labels the labelled attacks are mostly detected ones, so the miss stream understates misses and the detectors miss harmful changes. Success criterion for the paper: reported whatever the result; if per-class detectors match B's detection under alert-first labels with no false alarms, the paper says so and narrows its claim. |
| D26 | Robustness of the label-based monitors to imperfect labelling (approved by Ali Raza 2026-12-06, before any D26 code was written or run). Reason: B and B_ipw_ess assume the released labels are correct and the labelling probabilities are known; real security teams make labelling mistakes and change how much they audit. Two stress tests, applied after the existing label draws (same seeds), with every setting frozen (nothing recalibrated: the monitor is not told). **(a) Label noise:** each released label is flipped with probability e in {0.01, 0.05, 0.10}, independently and in both directions (attack to normal and normal to attack), with its own fixed seed. **(b) Audit-rate drift:** from window 11 onward (before the change at window 21, so stable streams show its effect alone) the labelling probability halves: under random labels the share of records labelled halves; under alert-first labels the audit rate of non-alerted records halves while alerts stay labelled as before; B_ipw and B_ipw_ess keep using the original probabilities for their weights. Methods: B, B_ipw_ess, the D24 detectors and the D25 per-class detectors at their frozen settings. Runs: the controlled scenarios of D14 (random grid and alert-first), validation first, then test once. Expected: (a) 1% noise changes little; at 5-10% the normal-to-attack flips, applied to the many normal records, create false missed attacks and false positives, calibrated F1 falls on stable streams and B raises false alarms, so this sets the noise level at which B's guarantee stops; (b) under random labels halving only cuts evidence (more insufficient-evidence outcomes, longer delays, no new false alarms); under alert-first labels the stale weights under-weight non-alerted normal records, the estimated false-positive rate rises and B_ipw_ess may false-alarm on stable streams. Success criterion: reported as the boundary of validity whatever the result; failures are findings, not repaired. |
| D27 | LUFlow as the third, real-traffic dataset (approved by Ali Raza 2026-12-06, before any LUFlow model was trained or monitor run; only label counts and timestamps were audited, see the LUFlow audit sheet). Reason: the newest real traffic with timestamps and natural change, collected over months from a live university network (Lancaster University honeypots, labels from threat-intelligence correlation); UNSW-NB15 (2015) and CIC-IDS-2017 are older and short. Source: github.com/ruzzzzz/LUFlow at commit db7847140f3ca4d6468ce3045b5b62abc92df980, kept outside the repo (path in `configs/paths.toml`). **Data used:** 2020-06-19 to 2021-02 (241 day files with 2022; about 205 million flows in 2020-21); the three June 2022 days are not used for results (12 June has 3 hours, 14 June no attacks) and are reported descriptively only. **Cleaning, fixed now:** flows labelled `outlier` are excluded and their count per month reported; timestamps written with too few digits are rescaled by a power of 10 into their file's day; exact duplicate rows are dropped and counted; missing ports (ICMP, GRE) set to -1. Features: the numeric flow features without IP addresses and timestamps. **Split:** train June-July 2020, validation August 2020, test September 2020 to February 2021 (used once). **Detectors:** random forest and histogram gradient boosting, the model families and threshold rule of the cic2 detectors, trained on a stratified sample of at most 1,000,000 training flows (fixed seed); models are not committed. **Monitoring:** one window per calendar day (UTC) in time order, so every window covers the full daily rhythm; pi0 = attack share of August; B's reference = calibrated F1 at pi0 on August; n_min, m_min, delta, k, re-arm and pooling as frozen; delays in days (0, 5, 10); label conditions of D14 (random grid and alert-first) with 50 draws per labelling policy as D24 for CIC. Ground truth, events and the judging of alarms as in D20 (calibrated F1 of each test day with all labels; harmful at a drop of at least 0.10). Baselines (D24, D25) with default and UNSW-tuned settings; label-free thresholds set on the August days in time order so that at most 5% are flagged. Settings frozen in `configs/luflow.toml` and committed before the test run. Expected: the attack share falls from about 43% (Aug-Nov 2020) to about 27% (Dec 2020-Jan 2021); calibrated F1 does not depend on the share, so B should not alarm on the share change alone, while output drift and error-rate detectors may; days without attacks give insufficient evidence; whether the detector truly degrades over six months is not known in advance. Success criterion: B raises no false alarm on test and every harmful event it misses is reported; whatever the result, it is reported. |
| D28 | Sequential harmful-shift test of Podkopaev and Ramdas (ICLR 2022) as a baseline (approved by Ali Raza 2026-12-07, before any D28 code was written or run). Reason: it is the closest published method, a label-based monitor that alarms only on a significant *increase* of a chosen risk and controls false alarms with time-uniform confidence sequences; reviewers can ask why the evidence-aware monitor is needed beside it. Method as published: a level-delta_S upper confidence bound U_S on the reference risk from the labelled reference partition (February validation for UNSW-NB15, the Thursday half for CIC-IDS-2017, August 2020 for LUFlow), a time-uniform lower confidence sequence L_T(t) on the running risk of the labelled monitored records (predictably-mixed empirical-Bernstein, Waudby-Smith and Ramdas), alarm when L_T(t) > U_S + eps_tol; delta = 0.05 split equally between source and target (their default); evidence updated per window; to detect a change rather than test once, a new test starts at every window (Lorden's construction, as the paper suggests), and an alarm of any running test is an alarm. Two forms, nothing tuned: **PR-error**, the 0-1 loss on every labelled record (the misclassification risk of the paper); **PR-per-class**, one test on the miss rate of labelled attacks and one on the false-positive rate of labelled normal records, each at delta/2, an alarm on either is an alarm. Tolerances are derived from each frozen reference so that they match the monitor's margin (calibrated F1 0.05 below its reference): eps_miss = R0 - R(0.05) with the false-positive rate fixed, eps_fp = F(0.05) - F0 with recall fixed, eps_err = pi0 * eps_miss; for the UNSW-NB15 reference eps_err = 0.0183, eps_miss = 0.0924, eps_fp = 0.0266 (code: nadmon.theory). Labels exactly as for B (same draws, same release times, delays as time shifts; alert-first labels used unweighted, as the method has no selection model). Runs: the controlled grid (random grid and alert-first, 10 scenarios x 200 streams) on validation, then once on test; the real UNSW-NB15 test windows, CIC-IDS-2017 Friday (50 draws per policy) and the LUFlow test period (50 draws per policy). Expected: PR-error misses the rare-attack harmful changes, as Proposition 2 requires, and raises no alarm on H1; PR-per-class detects X1 and X2 under random labels with few false alarms but later than B (time-uniform bounds are conservative), does not flag H3 (one-sided), and under alert-first labels misses most X1 changes because the unweighted miss rate is compressed (Proposition 3). Success criterion: reported whatever the result; if PR-per-class matches B_ipw_ess in detection and false alarms in every label condition and on real traffic, the paper says so and its claim narrows to the alert-first correction and the evidence rules. |
| D29 | Weighted anytime-valid monitor (AV_ipw; approved by Ali Raza 2026-12-07, before any D29 code was written or run). Reason: B_ipw_ess is the only monitor without false alarms under alert-first labels (D24-D28), but its false-alarm control is measured, not proved, and its fixed evidence rule detected the CIC-IDS-2017 Friday degradation in 1% of alert-first draws where the Podkopaev-Ramdas test (D28) detected it in 100%; that test, in turn, raises false alarms in 92.5% of alert-first streams because it reads alert-first labels unweighted. D29 joins the two: a test martingale (betting) on inverse-probability-weighted class-conditional errors, so the false-alarm bound is a theorem that holds under alert-first labelling. Design: for each labelled record i with known labelling probability q_i > 0 (random policy: the availability; alert-first: p_alert for predicted attacks, p_normal otherwise), two weighted increments, **miss**: Y_i = (1/q_i) 1[y_i = 1] (1[pred_i = 0] - theta_miss); **false positive**: Y_i = (1/q_i) 1[y_i = 0] (1[pred_i = 1] - theta_fp). Under the null "class-conditional miss rate <= theta_miss" the weighted increments have conditional mean <= 0 whatever the labelling policy, because E[L_i / q_i | record] = 1. Each increment is scaled by q_min / theta (q_min the smallest labelling probability of the policy) so that it is >= -1, and the wealth of a bettor is the average over a fixed grid of 12 bets lambda (geometric, 0.005 to 0.8) of prod(1 + lambda Y_i): an average of non-negative supermartingales, so Ville's inequality bounds the chance that it ever reaches 1/alpha by alpha, for any stream length. Records enter in release order (labels of window w at the end of window w + d; delay is a shift of alarm times, as in D24 and D28). Change detection: a wealth process starts at every window k of the monitoring horizon of H windows (H fixed in advance: the stream length, 40 in the controlled grid, the number of test windows on real traffic); the e-detector is E_t = (1/H) sum over k <= t of wealth_k,t, itself a non-negative supermartingale under the null, and the monitor alarms at the first window where (E_miss,t + E_fp,t)/2 >= 2/delta. After an alarm all wealth processes restart from the next window. Thresholds theta_miss and theta_fp are exactly the D28 values (upper confidence bounds on the reference rates at delta/4 each plus the tolerances that match a 0.05 drop of calibrated F1; `configs/pr_baseline.toml`), so nothing is tuned and delta = 0.05 in total. **Guarantee (to be stated and proved in the paper):** if every record's labelling probability is known and positive, labelling depends only on the prediction (not on the true label), and the class-conditional error rates stay within the tolerances throughout the horizon, the chance of any alarm within the horizon is at most delta. Runs: the controlled grid on February validation (check only: nothing to calibrate), then the test partition once (random grid and alert-first, 200 streams, same streams and label draws as D24 and D28), then the real UNSW-NB15 test windows, CIC-IDS-2017 Friday (cic2_rf, cic2_hgb) and LUFlow (rf, hgb) with the 50 label draws of D24 and D28. Expected: under random labels close to PR_per_class (no false alarms, detection near 99%, a little slower because of the horizon average); under alert-first labels at most 5% of stable and harmless streams with an alarm (the theorem) while keeping detection of X1 and X2; on CIC Friday detection in most alert-first draws; on LUFlow few false alarms, but real traffic may break the null (rates drift without harming calibrated F1), which is reported. Success criterion: (1) at most 5% of streams with any alarm on S0 and every harmless scenario in every label condition (Wilson interval reported); (2) detection of the non-rare harmful scenarios under alert-first labels at least that of B_ipw_ess. If (1) fails, the guarantee's conditions were broken and the paper says which; if (2) fails, the paper reports the trade-off. Results in `results/av_monitor/`. |
| D30 | Capacity-limited triage (approved by Ali Raza 2026-12-07, before any D30 code was written or run). Reason: alert-first labels in D14-D29 are random draws with fixed probabilities (0.9 for alerts, 0.1 otherwise); real security teams investigate the highest-scored alerts first within a fixed daily capacity. Under pure top-k triage some records have zero chance of a label, so no weighting can recover the miss rate (a positivity failure), and the guarantees of B_ipw_ess and D29 do not apply. Design: in every window the team labels the K = 1,000 records (20% of a 5,000-record window, about the alert volume at pi0 = 0.198) with the highest attack probability; in addition each other record of the window is audited at random with probability epsilon in {0, 0.01, 0.025, 0.05}. Labelling probabilities: q_i = 1 for top-K records, epsilon for the rest; labels released with delay 5 (the alert-first delay). Monitors on the same streams and label draws: B (unweighted), B_ipw_ess with per-record weights 1/q_i and Kish effective sample sizes from the same weights (records with q_i = 0 are never labelled, so at epsilon = 0 it reduces to unweighted B on the top-K records), PR_per_class (D28, unweighted) and AV_ipw (D29, weights 1/q_i; at epsilon = 0 it cannot be formed and is reported as not applicable). Controlled grid only (February validation as a check, then test once, 200 streams per scenario), because the triage rule needs the attack probabilities of the resampled records. Expected: at epsilon = 0 every monitor misses harmful changes that add missed attacks (X1), since missed attacks score low and are never labelled, and B may false-alarm or stay silent depending on the scenario; from epsilon = 0.025 (the minimum audit rate of thesis Chapter 8) B_ipw_ess and AV_ipw recover detection with false alarms within 5%. Success criterion: reported whatever the result; the paper turns it into a design rule (the smallest random audit share that restores the guarantee). Results in `results/triage/`. |
| D31 | Ablation, paired significance, window size and a third model family (approved by Ali Raza 2026-12-07, before any D31 code was written or run). Reason: reviewers ask which parts of the monitor matter, whether differences are significant, and whether results depend on the window size or on tree models. Design: **(a) ablation** of B_ipw_ess on the controlled test grid (random and alert-first conditions, 200 streams, same streams and label draws as before), one component removed at a time: calibrated F1 replaced by plain F1 (B_F1 with weights), no evidence rule (n_min = 1, m_min = 1, no pooling), no Kish ESS (B_ipw, existing), alarm after one degraded cohort (k = 1), and no insufficient-evidence outcome (an ineligible cohort is judged on whatever labels it has). Variants that already exist (B_F1, B_ipw) reuse their recorded test results; the others are run once. **(b) paired significance:** for every pair of methods on the same streams and label draws, exact McNemar tests on detected / not detected (harmful scenarios) and any false alarm / none (stable and harmless scenarios), Holm-corrected within each table; an analysis of recorded results only, no new use of test data. **(c) window size:** B, B_ipw_ess, PR_per_class and AV_ipw on the controlled test grid with windows of 2,500 and 10,000 records (40 windows, change at window 21, n_min and m_min unchanged, pooling as before). **(d) third model family:** a multilayer perceptron (scikit-learn MLPClassifier, two hidden layers of 64 units, standardised one-hot features, early stopping, seed 42, trained on the February training partition as the random forest) with its own validation reference, then the controlled grid (random and alert-first) and the real February test windows, for B, B_ipw_ess, PR_per_class and AV_ipw. Expected: removing calibrated F1 brings false alarms on H1; removing the evidence rule or the insufficient-evidence outcome brings false alarms with 20% labels; removing ESS changes little except under alert-first with rare attacks; k = 1 doubles false alarms; smaller windows slow every label-based monitor; the MLP changes the reference rates but not the ranking of methods. Success criterion: reported whatever the result; a component whose removal changes nothing is reported as unnecessary. Results in `results/ablation/`, `results/significance/`, `results/window_size/`, `results/mlp/`. |
| D32 | Doubly robust anytime-valid monitor (AV_dr; approved by Ali Raza 2026-12-07, after the D29-D31 results and before any D32 code was written or run). Reason: AV_ipw (D29) has a proved false-alarm bound and never false-alarmed, but detects slowly when harm is carried by few heavily weighted labels (rare hard-attack changes under alert-first labels: 42% vs 99% for B_ipw_ess; the real UNSW dip with 20% or alert-first labels; MLP alert-first 76%). The off-policy literature (Waudby-Smith et al., anytime-valid off-policy inference, 2024) reduces the variance of weighted increments with doubly robust pseudo-outcomes, without losing validity. Design: a predictor m(s) of the chance that a record is an attack given the detector's attack probability s, fitted once by isotonic regression on the validation partition (the D24 CBPE calibrator, `nadmon.baselines.fit_calibrator`), capped at c. For the miss stream the predicted increment of record i is f_i = min(m(s_i), c) (1[pred_i = 0] - theta_miss), for the false-positive stream f_i = min(1 - m(s_i), c) (1[pred_i = 1] - theta_fp) (wording corrected the same day before any code ran: capping 1 - m, not m, in the second stream makes c = 0 equal to AV_ipw in both streams); the doubly robust increment is f_i + (L_i / q_i)(g_i - f_i), where g_i is the AV_ipw increment before weighting. Every record, labelled or not, contributes once its window's labels are released. Its conditional mean equals that of g_i whatever m is (E[L_i / q_i | record] = 1), so Proposition 4 holds unchanged (m is fixed before monitoring); only the scaling bound changes, to the smallest possible increment over the policy's labelling probabilities and the cap. c = 0 is AV_ipw. Everything else (bets, horizon e-detector, thresholds, delta = 0.05) as D29. **Calibration on validation only:** c from {0.05, 0.1, 0.2, 0.5}, chosen on the February validation grid as the value with the highest detection of harmful scenarios under alert-first labels, ties to the smaller c; every value must keep 0 alarms on stable and harmless validation streams (if none does, D32 stops and is reported). The chosen c is written to `configs/av_dr.toml` and committed before any test run. **Test (once):** (1) Kyoto 2006+ (design D33, recorded before that data is modelled), the only dataset not yet seen in any monitor run, as the clean test; (2) the February controlled grid with **new stream seeds** (salt 5) and the real February test windows, CIC Friday and LUFlow, reported as indicative only, because the design was made after seeing D29's results on those data. Expected: same false-alarm behaviour as AV_ipw (none), higher detection of the rare hard-attack and alert-first cases, unless the attack-score calibrator is wrong under the shift (then no gain; validity is unaffected). Success criterion: on Kyoto, no more false alarms than AV_ipw and at least its detection; otherwise reported as a finding. Results in `results/av_dr/`. |
| D33 | Kyoto 2006+ as the fourth, long real-traffic dataset and the clean test of D32 (approved by Ali Raza 2026-12-07, before any Kyoto model was trained or monitor run; only file sizes, label counts per year, timestamps and column cardinalities were audited). Reason: ten years of real traffic to the Kyoto University honeypots, with known degradation of detectors trained on early years (AnoShift, NeurIPS 2022 Datasets and Benchmarks), so real harmful events on real traffic; the only dataset not yet seen by any monitor, hence the clean test of AV_dr (D32). Source: the AnoShift preprocessed **subset** files (`{year}_subset.parquet`, 2006-2015; inliers subsampled to 300,000 per year, all outliers kept), downloaded by Ali Raza from storage.googleapis.com/bitdefender_ml_artifacts/anoshift and kept outside the repository (`NADMON_KYOTO_DIR`). Labels: column 18, 1 = normal, -1 (known) and -2 (unknown) = attack. Because the inliers are subsampled, the attack share per year is set by AnoShift (14-89%), not by nature; calibrated F1 at the reference share removes it from the verdict. **Features, fixed now:** columns 0-13 and 19 (binned duration and byte counts, service, connection statistics, flag, protocol); excluded: the start time (14), the label (18) and the outputs of the honeypot's other detectors, IDS, malware and Ashula (15-17), because Kyoto's labels are derived from them (leakage). Categorical: 0, 1, 2, 3, 13, 19; numeric: 4-12. **Windows:** one window per calendar month, a uniform random sample of 5,000 records of that month (fixed seed per month, without replacement, kept in time order); weeks are too thin before 2011 (18 weeks of 2007 below 5,000 records). **Split:** train 2006-2009 (stratified sample of at most 1,000,000 records, fixed seed), validation/reference 2010 (12 monthly windows: pi0, recall, n_min, calibrated F1 reference, the label-free thresholds as for LUFlow, the D28 thresholds and the D32 calibrator), test 2011-2015 (60 monthly windows), used once. **Detectors:** random forest and histogram gradient boosting with the settings of the cic2 and LUFlow detectors. **Monitors (test, once):** everything run on LUFlow (D24 drift detectors default and UNSW-tuned, label-free CBPE, ATC and output KS, B, B_ipw_ess; D25 per-class detectors) plus PR_error and PR_per_class (D28), AV_ipw (D29) and AV_dr (D32, cap 0.05 from `configs/av_dr.toml`, calibrator fitted on the 2010 predictions); ten label conditions, 50 label draws, delays in windows (months); ground truth, events and alarm judging by the D20 rules. Nothing is tuned on Kyoto. Expected: detectors trained on 2006-2009 lose calibrated F1 over 2011-2015, giving harmful events; unweighted monitors false-alarm under alert-first labels; B_ipw_ess, AV_ipw and AV_dr do not; AV_dr detects at least as many events as AV_ipw. Success criteria: for D32, AV_dr has no more draws with a false alarm than AV_ipw and at least its detection, in every condition; for the paper, reported whatever the result. Results in `results/kyoto/`. |
| D34 | Monitoring a self-updating detector (approved by Ali Raza 2026-12-07, before any D34 code was written or run). Reason: a reviewer can ask why a team would monitor at all instead of retraining on the labels it receives, and whether the monitors still work when the detector itself changes; retraining on alert-first labels may also feed the labelling bias back into the detector. Design: Kyoto 2006+ (D33 data and windows), gradient-boosting detector only (the fastest to retrain). The detector in force during test windows 1-6 is trained as in D33 but on a fixed stratified 200,000-record sample of 2006-2009 (seed 42), so retrains take seconds; it is retrained before test windows 7, 13, ..., 55 (every 6 months, 9 retrains) on that sample plus every labelled test record released by then, except the reference holdout. Two retraining rules: **unweighted** (every labelled record weight 1, as teams usually do) and **weighted** (released labels weight 1/q, the inverse labelling probability; the original sample weight 1). Reference holdout of each new model: the labelled records of the 3 most recently released windows, not used for its training; its weighted miss and false-positive rates and calibrated F1 (pi0 = 0.4837, the 2010 share) are the new reference. Monitors restart at each retrain: AV_ipw with thresholds theta = holdout rate + the D28 tolerances recomputed for the new reference, horizon = the 6 windows of the segment and level alpha/10 per segment (10 segments, union bound, total alpha = 0.05); B_ipw_ess with the new reference and n_min; PR_per_class (unweighted) for contrast. Truth: for each window, the calibrated F1 with all labels of the model in force, against that model's reference computed with all labels on the same holdout windows (oracle); a window is harmful if it is at least 0.10 below; events and alarm judging by the D20 rules within segments. Label conditions: random 20% with delay 0 and alert-first (p_a 0.9, p_n 0.1, delay 5); 10 label draws each (the D33 seeds); the same draw drives labels, retraining and monitoring. Expected: retraining removes most of the 2013-2015 harm (weighted more than unweighted under alert-first labels, because unweighted training sees alerts nine times as often as audited normal records); monitors raise few alarms because little harm remains; AV_ipw's per-segment bound holds; the reference estimated from three windows of partial labels is noisy, so false alarms of B_ipw_ess may rise. Success criterion: reported whatever the result; the paper reports whether retraining makes monitoring unnecessary, and whether the proved bound survives model updates. Results in `results/retraining/`. |
| D35 | Paper 2: monitoring with estimated labelling probabilities (approved by Ali Raza 2026-12-27, before any D35 run on data; code, tests and proof merged in PR #9, `docs/PAPER2_MARGIN.md`). Reason: AV_ipw's bound (D29) assumes the labelling probabilities are known; no security team states them, and "what if they are unknown?" is the most likely reviewer question on Paper 1. **Labelling processes (truth, hidden from the monitor):** L1 score-based (logit-linear from 2% at score 0 to 95% at score 1); L2 alert-first with workload (alerts 0.9, other records 0.1 scaled by min(1, 1,000 / alerts in the window)); L3 top-1,000 triage with a 2.5% audit (D30); L4 = L2 with the audit rate of predicted-normal records halved from window 11 (0-based 10); L5 = L2 with predicted-normal true attacks labelled Gamma_true times as often, Gamma_true in {1.25, 1.5, 2} (the only process reading true labels). **Monitors (AV_ipw's alarm rule, thresholds of `configs/pr_baseline.toml`, delta = 0.05):** M0 true probabilities; M1 unweighted; M2 counted rates (alerts / other records); M3 logistic regression of labelled-or-not on score, alert flag and the window's alert share, fitted in time order on the validation windows plus stream windows whose decisions were released before the period (window j released at the end of j + d), refitted every 5 windows, clipped at max(1%, the fit's smallest estimate on its history); M4 = M3 with margin Gamma in {1.05, 1.1, 1.25, 1.5} (alarm threshold raised to Gamma^2 theta / (1 - theta + Gamma^2 theta)). **Measured error:** gamma_hat (10 equal-count groups of estimated probability, Clopper-Pearson at 95% with Bonferroni) after each refit, compared with the true ratio in simulations. **Runs:** controlled UNSW-NB15 grid (feb_rf primary, feb_hgb; S0, H1-H3, X1, X2 and rare variants; 40 windows, change at window 21, delay 5; 200 streams per scenario and process, the streams of D24-D29); Kyoto 2006+ (D33), LUFlow (D27) and CIC-IDS-2017 Friday (D20) with 50 label draws per process. Nothing is tuned: validation first (committed), then settings frozen in `configs/paper2.toml`, then each test partition once. The test partitions were each used by Paper 1's designs; one use per design is allowed and the paper states it. The test run waits for Prof. Kotenko's view on the methods or Ali's decision. **Expected:** M1 and M2 false-alarm under L1, L2 and L4 (they miss the score dependence); M3 keeps at most 5% under L1-L4 and detects X1, X2 close to M0; gamma_hat is conservative on short histories (step-1 test: true 1.11, measured 1.49 on 30 windows of 1,000), so M4 with the measured Gamma may detect late; under L5 M3 may false-alarm and M4 stays within 5% when its Gamma >= Gamma_true. **Success criteria:** (Q1) M3 at most 5% of S0 and harmless streams with any alarm under each of L1-L4 (Wilson interval) and at least 90% of M0's detection of X1 and X2; (Q2) true Gamma <= gamma_hat in at least 95% of refits; (Q3) detection and median delay of M4 per Gamma reported as a curve; (Q4) M4 at most 5% whenever its Gamma >= Gamma_true. Failures are reported as findings, not repaired. Results in `results/paper2/`. |
| D36 | Paper 2, revised design after the D35 validation run (approved by Ali Raza 2026-12-28, after the D35 validation findings `results/paper2/FINDINGS.md` and before any D36 code was written or run; the test partition is untouched). Reason: on validation, D35's logistic estimator (M3) detected neither false-positive burst under triage with audit (L3: true Gamma 17.7, the logistic curve cannot follow the step from the top 1,000 to the 2.5% audit); gamma_hat, computed on one 5-window period at a time, covered the truth but was far too wide (median 2.02 against a true 1.06 under L1), so a margin set from it would remove most detection; and the hidden factor L5 (Gamma_true up to 2) caused no false alarm for any monitor, so Q4 was not tested. D35's design and results stay as recorded and are reported. **Changes. (a) Flexible estimator M5:** histogram gradient boosting (scikit-learn, 100 trees, learning rate 0.05, depth at most 3, at least 2,000 records per leaf, no early stopping, random_state 0; monotone: the labelling chance never falls as the score, the alert flag or the rank rises, and never rises with the window's alert share. Amended 2026-12-28 before any D36 run: the first setting, 100 trees, learning rate 0.1, 200 records per leaf, unconstrained, gave noisy estimates on synthetic streams (no UNSW data used): median true/estimated ratio 1.19 and 99th percentile 2.61 under L1, against 1.05 and 1.26 for the amended setting, which also gives 1.02 and 1.47 under L3) of labelled-or-not on M3's three features plus the record's score rank within its window (share of the window's records with a lower score; known before any label), fitted on at most 50,000 records sampled (fixed seed) from the records M3 would use; same time order, refits every 5 windows, delay and floor (1%) as M3. **(b) Cumulative gamma_hat:** each record released so far keeps the probability it was given out of sample (stream records: the estimate of the period that weighted it; history records: 2-fold cross-fitting by window halves), and at every refit gamma_hat is computed on all such records released before the period (10 equal-count groups, Clopper-Pearson at 95% with Bonferroni, as D35), for M3 and M5. **M6 = M5 with margin Gamma = that period's cumulative gamma_hat** (capped at 10), the full Paper 2 method: nothing is chosen by hand. M4 (fixed margins with M3) is kept for the cost curve. **(c) Stronger hidden factor L5s:** analysts' hunches act on all records predicted normal: true attacks are labelled Gamma_true times as often and true normal records 1/Gamma_true times as often as L2 says (capped at 1), Gamma_true in {1.5, 2, 3}; at the reference recall 0.968 the unweighted-by-hunch miss rate rises from 3.2% to about 11.7% (Gamma_true 2) and 22.9% (3) against theta_miss 12.88%. L1-L4 unchanged; L5 replaced by L5s. **Runs:** as D35 (controlled UNSW-NB15 grid, feb_rf, 10 scenarios x 200 streams, same streams and seeds), validation first; settings in `configs/paper2_d36.toml`; outputs in `results/paper2_d36/`. M0-M4 are recomputed on the same draws as a reproduction check of D35 for L1-L4. The test run waits for Prof. Kotenko's view on the methods or Ali's decision. **Expected:** M5 detects the L3 false-positive bursts like M0; the L4 lag remains (it comes from the refit interval and label delay, not the model); cumulative gamma_hat narrows towards 1.1-1.2 under L1 and L2 by the last refits but may fail to cover the true value after the L4 habit change, because pre-change history dominates the pool; M3 and M5 without a margin false-alarm under L5s at Gamma_true 3; M6 keeps few false alarms where gamma_hat covers the truth and loses detection where gamma_hat is wide. **Success criteria:** (1) M5 at most 5% of S0 and harmless streams with any alarm under each of L1-L4 and at least 90% of M0's detection under each of L1-L4; (2) cumulative gamma_hat covers the true Gamma in at least 95% of refits under L1-L4, and its median at the last refit is at most 1.25 under L1 and L2; (3) M6 at most 5% false alarms under L1-L4 and detection at least 80% of M0's under L1 and L2; (4) under L5s, the false alarms of M3, M5 and M6 per Gamma_true are reported (no pass mark: a hidden factor cannot be measured from labelling data). Failures are reported as findings, not repaired. |
| D37 | Paper 2 on real traffic: the D36 design on the natural test streams of Paper 1 (approved by Ali Raza 2026-12-30, after the D36 test run and before any D37 code was written or run). Reason: D35 and D36 ran only on the controlled UNSW-NB15 grid; a journal will expect the method on real traffic, as Paper 1 (D20, D27, D33). **Streams (time order, windows of 5,000 records):** Kyoto 2006+ test 2011-2015 (60 monthly windows; history = the 12 windows of 2010, D33); LUFlow test September 2020 to February 2021 (daily windows; history = the August 2020 windows, D27); CIC-IDS-2017 Friday (history = the validation half of Thursday, D20); detectors rf and hgb of each, as trained for Paper 1. **Labelling processes and monitors:** exactly D36 (`configs/paper2_d36.toml`, unchanged): L1-L4 and L5s at Gamma_true 1.5, 2, 3; M0-M6 with AV_ipw's alarm rule, each detector's thresholds from Paper 1 (`configs/pr_baseline.toml` for CIC and LUFlow, `configs/kyoto.toml` for Kyoto); label delay 5 windows. Nothing is tuned and no validation run is needed: every setting is already frozen. **Draws:** 50 label draws per stream (seeds fixed). **Ground truth, events and alarm judging:** the D20 rules (calibrated F1 with all labels at the reference share of the history period; harmful at a drop of at least 0.10; an alarm is true at a drop of at least 0.10 on its window, false below 0.05). Known from Paper 1 before this run, because events do not depend on labels: Kyoto rf 1 event, Kyoto hgb 1, CIC rf 2, CIC hgb 0, LUFlow rf 0, LUFlow hgb 0. **Test use:** each stream was used by Paper 1's designs; this is its one use for D37. Script `scripts/run_paper2_real.py`, results in `results/paper2_d37/`. Amended 2026-12-30 before any D37 run: the Kyoto and LUFlow models and prediction files of Paper 1 were not kept, so those four detectors are retrained with Paper 1's own scripts and seeds (`run_kyoto.py prepare/train` on Ali's computer, `prepare_luflow.py`/`train_luflow.py` in the workspace that holds the LUFlow clone at commit db78471); a retrained detector is used only if it reproduces Paper 1's committed reference exactly (`configs/kyoto.toml` or `configs/luflow.toml` rewritten by the validation step with no difference, and the same `validation_window_metrics.csv`), otherwise its stream is dropped and reported. Streams may run separately (`--streams`); each stream is still used once. **Expected:** M1 false-alarms where unweighted labels are biased; on CIC the detectors raise almost no false positives (D20), so biased labels hide degradation rather than cause false alarms; M5 raises few false alarms; detection rests on 4 events, so it is reported per event with all 50 draws. **Success criteria:** (1) under each of L1-L4, M5 has a false alarm in at most 5% of draws on every stream (Wilson interval reported); (2) under each of L1-L3, M5 detects at least 90% of the event-draws M0 detects, pooled over the three streams with events; (3) L4, L5s, M6 and gamma_hat are reported without a pass mark. Failures are reported as findings, not repaired. |
| D38 | Paper 2 follow-up: window position and time weighting (approved by Ali Raza 2026-12-31, after the D36 and D37 test runs and before any D38 code was written or run). **This design is chosen after seeing test results:** the arrival-order failure appeared only in the D37 test run (LUFlow rf under L3) and the habit-change failures in the D36 and D37 test runs. Paper 2 reports D36 and D37 as its main results and D38 openly as a follow-up fix chosen after them; D38 never replaces a D36 or D37 number. **Changes. M7** = M5 (D36) with two additions, fixed in advance and not tuned: (a) a fifth feature, the record's position in its window (index within the window / window size; no monotone constraint, since the direction depends on the team); (b) time weighting: each record used in a fit has weight 0.5^(age / 10), age = windows between the record's window and the period being estimated (history windows count back from the stream's first window), so a decision 10 windows old counts half; the 50,000-record subsample is drawn uniformly and the weights are passed to the model. Amended 2026-12-31 before any D38 run: scikit-learn's boosting fits about 6 times slower with record weights (0.93 s against 0.15 s per fit on 50,000 records), which would make the grid run take over a day; instead the 50,000 records are drawn with replacement with probability proportional to the weight (fixed seed) and fitted without weights, which gives the same weighting on average. Everything else as M5 (features, monotone constraints on the other four, time order, refits every 5 windows, 1% floor, cumulative gamma_hat). **M8** = M7 with the margin set to its cumulative gamma_hat (as M6, capped at 10). To save running time, D38 runs only M0, M1, M7 and M8 (amended 2026-12-31 before any D38 run; first recorded as M0, M1, M5-M8). M5 and M6 are taken from the D36 and D37 results, which used the same label draws (identical seeds); `tests/test_paper2_runner.py` checks that D38's code reproduces D36's M5 and M6 on the same draws. **Runs:** (1) controlled UNSW-NB15 grid, validation partition, as D36 (`configs/paper2_d38.toml` = D36's settings with design D38), outputs `results/paper2_d38/validation/`; (2) only if Ali decides after (1): the grid test partition once and the six D37 real streams once (same 50 label draws as D37), outputs `results/paper2_d38/test/` and `results/paper2_d38_real/`. **Expected:** M7 removes the arrival-order false alarms on LUFlow rf under L3 and adapts faster after the L4 habit change (fewer false alarms on real traffic, more detection on the grid); time weighting uses fewer effective records, so M7's estimates are noisier than M5's and its detection under L1 and L2 may fall slightly. **Success criteria:** (1) grid validation and grid test: M7 at most 5% of S0 and harmless streams with any alarm and at least 90% of M0's detection, under each of L1-L4; (2) real traffic: M7 a false alarm in at most 5% of draws on every stream under each of L1-L4, and at least 90% of M0's event-draws detected under L1-L3; (3) M8 and L5s reported without a pass mark. Failures are reported as findings, not repaired. |
| D39 | Paper 2: comparison with published methods for unknown labelling probabilities (methods approved by Ali Raza 2027-01-02, before any D39 code was written or run). Reason: Prof. Kotenko asked that results be compared with analogs, and Paper 1 was desk-rejected three times for missing comparisons with published methods; D35-D38 compare M5 only with its own variants. D39 adds published methods and changes nothing in M5 or M6, so no setting of the Paper 2 method is chosen from these results. **Methods, all fed M5's estimated probabilities q-hat (D36: flexible estimator, time order, refits every 5 windows, floor 1%):** **B1** asymptotic confidence sequence with estimated probabilities (Waudby-Smith, Arbour, Sinha, Kennedy and Ramdas, Annals of Statistics 2024, Gaussian-mixture boundary): for each class stream (miss, false positive) the per-record values phi_i = (L_i / q-hat_i) 1[y_i = c] (e_i - theta) over all records since a start window; a confidence sequence is started at every window, as AV_ipw's bettors are, each at level delta / (4H) (H = windows in the stream; delta / 4 per stream, matching AV_ipw's share and the e-detector's 1/H weight); the boundary is mean +- sqrt(2 (t s^2 rho^2 + 1) / (t^2 rho^2) log(sqrt(t s^2 rho^2 + 1) / alpha)) with s^2 the running variance and rho^2 = (-2 log alpha + log(-2 log alpha + 1)) / t*, t* = 5 windows of records, as the authors recommend; alarm when any active lower bound exceeds 0; reset after an alarm as AV_ipw. Its guarantee is asymptotic. **B2** self-normalised weighting with an effective-sample-size rule: Paper 1's B_ipw_ess with per-record weights 1/q-hat (weighted confusion counts and Kish effective sample sizes per class, `nadmon.triage.weighted_window_counts`), otherwise Paper 1's rule unchanged (calibrated F1 at pi0, margin 0.05, n_min and m_min, pooling up to 5 windows, alarm after 2 degraded cohorts, re-arm after 2 healthy). No guarantee. **B3** the multiplicative envelope of Bai, Fang and Chen (Axioms 2026, SOWRC), 1 - eps <= q / q-hat <= 1 + eps, with eps = that period's cumulative gamma-hat - 1 (as M6, capped at 0.99). Their envelope enters a risk bound as an additive bias allowance; in a test of an error rate the same allowance amounts to testing against the raised threshold theta_eps = theta (1 + eps) / (theta (1 + eps) + (1 - theta)(1 - eps)), the smallest threshold whose weighted increment has non-positive mean for every ratio in the envelope. B3 is AV_ipw with q-hat and theta_eps. Compared with M6 (ratio band [1/Gamma, Gamma], in-step margin), B3's band is wider on the low side, so B3 is expected to detect slightly less; the comparison shows the two published ways of handling a wrong estimate side by side. **Left out, with reasons:** Feng et al. (AISTATS 2024) score-based CUSUM monitors performance among untreated patients and needs a treated/untreated split that security labels do not have; label-free methods were compared in Paper 1 (D21-D27). **Monitors run:** M0, M1, M5, M6, B1, B2, B3 on the same streams and label draws as D36 (grid) and D37 (real); M5 and M6 must reproduce D36/D37 exactly (check). **Runs:** a 20-stream validation check only (nothing is tuned: B1's and B3's settings are fixed formulas, B2's are Paper 1's calibrated values), then the grid test partition once and the six real streams once, outputs `results/paper2_d39/` and `results/paper2_d39_real/`. **Expected:** B1 false-alarms in more than 5% of stable streams under some labelling, because its guarantee is asymptotic and the labelled counts per class are small; B2 false-alarms where the weights are wrong or extreme (no guarantee); B3 keeps few false alarms and detects slightly less than M6. **Success criteria (what Paper 2 may claim):** M5 and M6 reproduce D36 and D37 exactly; for each baseline, false alarms and detection per labelling process with Wilson intervals, and paired McNemar tests against M5 on the same streams and draws; Paper 2 claims an advantage over a baseline only where the test data show it with p < 0.05, and reports every case where a baseline does better. |

**D24 amendment (2026-12-05, before any baseline result existed; the first quick run was stopped at the 10-minute limit without output).** A label-based detector reads the labelled records in the same order whatever the label delay; the delay only postpones reading. Under one label draw its alarms at delay d are therefore exactly its delay-0 alarms with times shifted by d. To keep the runtime feasible (HDDM_A from river needs about 1 s per stream), each detector is run once per labelling policy (random 100%, 50%, 20%: the label draw of the d0 condition; alert-first: its own draw), and the d5 and d10 rows reuse the d0 run with times shifted. Tuned settings are calibrated per labelling policy (the stable-stream alarm rate does not depend on the delay). Consequence: against B, the comparison is exactly paired at d0 and alert-first; at d5 and d10 B uses its own draws of the same distribution. Calibration evaluates the grid from the most sensitive value and stops a value as soon as more than 5% of the stable streams have alarmed (it cannot meet the target any more). **Second amendment (same day, after a quick calibration on 20 stable streams and before any run on changed streams):** the grids started at the library default and moved only towards less sensitive values, so where the default already met the target (ADWIN, HDDM_A, HDDM_W, Page-Hinkley) tuning could not make a detector more sensitive. Each grid now extends on both sides of the default (DDM drift_threshold 2.0-20; EDDM beta 0.94-0.2; ADWIN delta 0.1-1e-12; HDDM drift_confidence 0.1-1e-15; Page-Hinkley threshold 5-6400), with the warning levels moved with the drift level where river requires warning < drift. The quick calibration also showed DDM alarming on 65-90% of stable streams at every grid value (its minimum of error rate plus spread collapses towards zero at error rates of 2-3%); this is reported as a finding, not repaired.

**D24 protocol for CIC-IDS-2017 Friday (written 2026-12-05 before any CIC baseline run).** Detectors cic2_rf and cic2_hgb, retrained with `scripts/train_cicids2017.py --split cic2` and checked against the committed `results/runs/cic2_*/summary.json`. Ground truth, events and the judging of alarms as true, false or borderline exactly as in D20 (`nadmon.natural_bias`; reference from the Thursday validation half). Label conditions: the D14 grid (nine random conditions and alert-first), 50 label draws per labelling policy (seeds as D20); B and B_ipw_ess recomputed on the same draws. Label-based detectors: library defaults and the values tuned on UNSW-NB15 validation (`configs/baselines.toml`); nothing is tuned on CIC. A detector alarm on window w is a cohort of one window, released at w + d. Label-free methods from the Thursday validation half only: isotonic calibrator, CBPE reference, ATC threshold and reference, KS reference sample of 20,000; ATC margin and KS threshold set on the Thursday validation windows in time order so that at most 5% of them are flagged (as A_natural). Each label-free method runs once on Friday.

**D26 amendment (approved by Ali Raza 2026-12-06, before the full D26 validation run; a quick validation trial with 20 streams per scenario was run only to check the pipeline and its speed).** At full size D26 needs about 4 hours per partition, mostly for the label-based detectors. B and B_ipw_ess, the core of D26 (the noise level and audit drift at which B's guarantee stops), run on all 200 streams per scenario as planned; the tuned D24 and D25 detectors run on the **first 50 streams** of each scenario only (streams 0-49, the same streams and label draws as for B), so their rates have wider Wilson intervals and are compared with B on those 50 streams.

**D27 amendment (approved by Ali Raza 2026-12-06, before any LUFlow model was trained or monitor run).** A LUFlow day holds about 650,000 cleaned flows, so the test period holds about 100 million; running the label-based detectors on every flow with 50 label draws per labelling policy would take weeks. Each daily window is therefore a uniform random sample of **5,000 cleaned flows of that day** (fixed seed per day, drawn without replacement, kept in time order), the window size of UNSW-NB15 and CIC-IDS-2017, so n_min, m_min and the label shares carry over unchanged and every window still covers the whole day. Days missing from LUFlow (for example 2020-12-25) have no window; delays count windows. Ground truth (calibrated F1 of each day, D20 rules) is computed on the same 5,000 flows, so monitor and truth see the same records. Detector training is unchanged (stratified sample of at most 1,000,000 June-July flows); B's reference and pi0 come from the August windows built the same way. The loader, cleaning rules and their counts (`nadmon.luflow`) apply to every flow before sampling, and the per-day counts are reported.

**D23 outcome (2026-11-26).** Both parts run (`results/test_alarm_attribution/FINDINGS.md`, `results/threshold_sensitivity/FINDINGS.md`). The threshold stays 0.05. **Reproducibility fix:** resampled streams depended on Python's string-hash seed (stratum mixes built from sets in `scenarios._blend`, `shift_mix`); keys are now sorted and a test checks three hash seeds. Earlier runs remain valid random samples with paired within-run comparisons; from this fix on, resampled runs reproduce exactly.
