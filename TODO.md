# Project TODO

This document tracks implementation, research, testing, and documentation progress.

Status definitions:

- [x] Completed.
- [ ] Pending.
- [~] In progress.

## 1. Dataset and Data Integrity

- [x] Inspect original UNSW-NB15 dataset files.
- [x] Establish the 49-column feature mapping.
- [x] Audit raw dataset chronology.
- [x] Identify January and February capture sessions.
- [x] Establish chronological February training, validation, and test partitions.
- [x] Audit initial feature selection.
- [x] Verify numerical and categorical feature conversions.
- [x] Investigate hexadecimal destination-port values.
- [ ] Create automated dataset integrity tests.
- [ ] Document reproducible dataset preparation.
- [ ] Verify that original raw files remain unchanged.

## 2. Baseline Classifier

- [x] Implement initial Random Forest baseline.
- [x] Fit preprocessing using training data.
- [x] Train baseline classifier.
- [x] Generate validation predictions.
- [x] Calculate overall validation metrics.
- [x] Calculate validation-window metrics.
- [x] Save baseline summary.
- [ ] Add automated baseline tests.
- [x] Audit attack-category composition across validation windows (Generic is 69% of attacks and drives attack-share swings; Fuzzers cause 89% of misses).
- [x] Within-category recall by period (73% of the low/high recall gap is category mix, 27% is Fuzzers recall; Fuzzers recall 0.386 in windows 1-10).
- [ ] Compare features of Fuzzers in windows 1-10 with later Fuzzers traffic.
- [x] Scoping literature search (literature/scoping_review.md).
- [x] Run robustness runs locally (feb_hgb, jan_rf, jan_hgb); see results/robustness_summary.md.
- [x] Structured web search for Paper 1 (literature/structured_search.md): novelty assessed per claim.
- [ ] Run the database queries in literature/database_queries.md (Scopus, IEEE Xplore, eLibrary) and export results (Zoghi 2024: read).
- [ ] Add calibrated F1 (Siblini et al.) as a comparison metric in the attack-share simulation.
- [x] Download and profile improved CIC-IDS-2017 (results/cicids2017_profile).
- [x] Run CIC-IDS-2017 (cic_rf, cic_hgb) and attribute alarms (results/alarm_attribution).
- [x] Re-run CIC-IDS-2017 runs after the timestamp fix (times corrected, metrics identical).
- [ ] Strategy B design: minimum labelled attacks per window, persistence rule for zero recall, reference from pre-deployment labelled data.
- [x] Investigate variation in window-level F1 (see results/attack_share/README.md: 88% of F1 variance is real recall/FPR change, 17% attack share alone).
- [ ] Establish a defensible stable reference period (windows 1-10 are a low-attack, low-performance regime; see results/attack_share/README.md, finding 4).
- [ ] Determine minimum labelled sample requirements.

## 3. Strategy A — Input-Distribution Monitoring

- [x] Numerical (Kolmogorov-Smirnov) and categorical (chi-square) tests, Benjamini-Hochberg correction, proportion threshold q (`nadmon.strategies`, D10).
- [x] Calibrate q on stable validation streams; variant A_natural (D16).
- [x] Validation and one-time test run (`results/strategies/`): on test, the fixed validation reference made A warn on 100% of streams before any change.
- [x] D21: moving reference (A_rolling) and B-anchored reference (A_anchored): validation and test runs done (`results/strategy_a_rolling/FINDINGS.md`). On test: 0% false warnings on stable streams (fixed reference: 100%); on real time-ordered windows A still flags every window.
- [x] D22: minimum effect size (A_floor, C_active_floor): validation and test runs done; criteria not met (`results/strategy_a_floor/FINDINGS.md`). RQ1 answered: label-free monitoring cannot replace label-based monitoring on real traffic.
- [ ] Single-feature ablation (D10).
- [ ] Measure computational overhead.

## 4. Strategy B — Delayed Performance Monitoring

- [x] Label delays, partial availability, minimum labelled sample (n_min, m_min) and cohort pooling (D7, D8).
- [x] Calibrated-F1 rule, two consecutive eligible cohorts, re-arm (D5, D9).
- [x] Validation and one-time test run: every harmful stream detected, no false alerts under random labels.
- [x] Alert-first (biased) labels and inverse-probability weighting, B_ipw_eff, B_ipw_ess (D17-D20, Paper 2).
- [x] D23: real test-window alarms attributed: all missed Fuzzers, dip 43-57 mostly attack-mix change (`results/test_alarm_attribution/FINDINGS.md`).
- [x] D23: alarm-drop sensitivity 0.03 / 0.10 on validation and test: 0.05 kept (`results/threshold_sensitivity/FINDINGS.md`).
- [ ] ADWIN as a secondary comparison (optional).

## 5. Strategy C — Combined Monitoring

- [x] C passive and C active, association period L calibrated per delay (D11).
- [x] Validation and test: C active faster than B in 58% of harmful streams on validation, 26% on test (never slower).
- [x] C_active_rolling (D21): faster than B in 54% of harmful test streams, never slower.

## 6. Controlled Research Experiments

- [x] Scenarios S0, H1-H3, X1-X2 plus rare and gradual variants; ground truth by expected calibrated F1 (D3, D4).
- [x] Delays 0/5/10, availability 100/50/20%, alert-first condition; 200 streams each; Wilson intervals and paired tests (D13, D14).
- [x] Real windows in time order (validation and test).
- [ ] Attribute the real test alarms (windows 45-49 and 54) to attack categories.
- [x] D21 runs: validation (calibration), then one test run.
- [ ] Find the cause of the small B differences from the earlier runs (FINDINGS D21, section 4).

## 7. Software Testing

- [x] Establish a pytest test structure.
- [ ] Test dataset integrity.
- [~] Test chronological ordering and partition boundaries (cutoff logic tested; full-data check pending).
- [x] Test preprocessing and feature conversion.
- [ ] Test baseline prediction behaviour.
- [ ] Test F1 degradation rules.
- [ ] Test label-release simulation.
- [ ] Test Strategy A.
- [ ] Test Strategy B.
- [ ] Test Strategy C.
- [ ] Test event matching and repeated-alert counting.
- [ ] Run the complete test suite before final experiments.

## 8. Research Documentation

- [x] Create PROJECT_CONTEXT.md.
- [x] Create RESEARCH_OBJECTIVES.md.
- [x] Create RESEARCH_DECISIONS.md.
- [x] Create README.md.
- [x] Create CHANGELOG.md.
- [x] Document software requirements (pinned requirements.txt).
- [ ] Document experiment configurations.
- [ ] Document dataset preparation and access requirements.
- [~] Maintain literature review notes (literature/ folder created).
- [ ] Document supervisor feedback and responses.
- [ ] Document final experimental results.

## 9. Git and Reproducibility

- [x] Initialize local Git repository.
- [x] Create private GitHub repository.
- [x] Establish main branch.
- [x] Create .gitignore.
- [x] Exclude generated model and prediction files.
- [x] Review files before staging.
- [x] Create initial Git commit.
- [ ] Connect local repository to GitHub.
- [x] Push main branch.
- [ ] Verify remote repository contents.
- [ ] Commit future research and implementation changes regularly.

- [ ] Re-run the baseline in the pinned environment and confirm identical results.

## 10. Final Thesis and Publication Preparation

- [x] Complete targeted literature review.
- [x] Establish research gap using supporting literature.
- [x] Finalize experimental methodology.
- [x] Complete primary experiments.
- [ ] Complete sensitivity and ablation experiments.
- [x] Analyze and interpret results.
- [ ] Prepare research tables and figures.
- [x] Write methodology chapter.
- [x] Write experimental results chapter.
- [x] Write discussion and limitations.
- [x] Thesis chapters 1-9 drafted as Google Docs (Drive folder "05 Thesis"); chapter 11 next; chapter 10 after the API and dashboard.
- [ ] **Reminder:** once Paper 1 is accepted and published, update Chapter 1.6 (Publications) with its final title, journal details and DOI or preprint link.
- [ ] Prepare final thesis.
- [ ] Prepare conference presentation or research article.

## 10a. Monitoring Service (API_DESIGN_SPEC.md)

- [x] M1 core engine (`nadmon_service.engine`), equivalence tests against the offline pipeline.
- [x] M2 SQLite storage (`nadmon_service.store`, `.service`); state survives a restart.
- [x] M3 FastAPI layer (`nadmon_service.app`), API key, OpenAPI docs; `python -m nadmon_service`.
- [x] M4 alarm explanation and labelling-rate checks (`nadmon_service.explain`); `scripts/register_detector.py`.
- [x] M5 replay of the February test stream: acceptance test PASSED, 11 of 11 (`results/service_acceptance/`).
- [x] M6 dashboard (`DASHBOARD_DESIGN_SPEC.md`), demo database script.
- [x] Demo database from the real test stream and screenshots (`docs/figures/`, 2026-11-30).
- [ ] Chapter 10 and Appendix D; merge `service-dev` into `main` as v1.0.0.

## 11. Immediate Next Actions

Status on 2026-12-03:

- [x] Thesis complete as full draft v1 (Drive folder "05 Thesis"), fact-checked; awaiting supervisor review and HSE formatting rules.
- [x] Paper 1 rebuilt for the Journal of Information Security and Applications (JISA, Elsevier) and **submitted on 2026-12-03** (full-length article; subject area "Network and mobile security"; subscription, no fee; no funding; data link to this repository). Manuscript number: JISAS-D-26-09755.
- [x] Earlier Paper 1 submissions closed: Computers & Security (rejected 2026-11-23) and Computer Networks (rejected 2026-12-01). No preprint was posted.
- [x] Tag `jisa-v1` (commit ae2b206 on `service-dev`, released on GitHub 2026-12-03): code, results, monitoring service and benchmark script as cited in the JISA manuscript.
- [x] Confirmation received; manuscript number JISAS-D-26-09755.
- [x] JISA decision 2026-12-04: desk reject by the Editor-in-Chief ("lack of sufficient novelty"; "lacked in-depth technical details and comparative analysis"; "somewhat superficial in its presentation"). Within scope. Not sent to reviewers.
- [ ] Decide the next step for Paper 1 (strengthen with literature baselines, merge with the biased-label study, or retarget).
- [ ] At revision: change the manuscript's data statement from tag `thesis-v1.0` to `jisa-v1` (the benchmark script for Section 6 is only in `jisa-v1`).
- [ ] Paper 2: labels chosen by alert triage (thesis Chapter 8), as a separate article.
- [ ] Thesis: supervisor review; HSE formatting when the rules arrive; update Chapter 1.6 when Paper 1 is accepted.
