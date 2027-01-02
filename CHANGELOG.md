# Changelog

All significant project changes are recorded here in reverse chronological order.

The format follows these categories:

- Added: New functionality or documentation.
- Changed: Changes to existing functionality or methodology.
- Fixed: Bug fixes.
- Removed: Removed functionality or files.
- Research: Research findings and methodological updates.

## [Unreleased]

### Added (Paper 2: D39, comparison with published methods; 2027-01-02)
- D39 in `RESEARCH_DECISIONS.md`, recorded before any D39 code.
- `nadmon.baselines_p2`: B1 asymptotic confidence sequences with estimated probabilities (Waudby-Smith et al. 2024), B2 Paper 1's B_ipw_ess with per-record weights 1/q-hat, B3 the envelope threshold of Bai, Fang and Chen (2026). AV_ipw accepts one threshold per record.
- `configs/paper2_d39.toml`; `run_paper2.py --design D39` and `run_paper2_real.py --design D39` (M0, M1, M5, M6, B1-B3; same label draws as D36/D37).

### Added (Paper 2: D38, follow-up after the D36/D37 test runs; 2026-12-31)
- D38 in `RESEARCH_DECISIONS.md`, recorded before any D38 code and labelled as chosen after seeing test results.
- `TimeWeightedPropensity` (M7): window-position feature and fit weights 0.5^(age / 10 windows); M8 = M7 with the measured margin. `configs/paper2_d38.toml`; `run_paper2.py --design D38` (M0, M1, M7, M8 only; M5 and M6 come from D36/D37 on the same draws) and `run_paper2_real.py --design D38` (results in `results/paper2_d38_real/`, same label draws as D37).

### Added (Paper 2: D37, real traffic; 2026-12-30)
- D37 in `RESEARCH_DECISIONS.md`, recorded before any D37 code.
- `scripts/run_paper2_real.py`: the D36 design on Paper 1's natural test streams (Kyoto 2006+, LUFlow, CIC-IDS-2017 Friday; rf and hgb), 50 label draws, alarms judged with the D20 rules; `--check` loads everything and runs one draw without writing. `tests/test_paper2_real.py`.

### Added (Paper 2: D36, the revised design; 2026-12-28)
- D36 in `RESEARCH_DECISIONS.md`, recorded before any D36 code; the flexible model's setting amended before any D36 run (reason in the entry).
- `nadmon.propensity_estimation`: `FlexiblePropensity` (monotone histogram gradient boosting with the window score rank, M5), cumulative out-of-sample `gamma_hat` per refit (`rolling_probabilities(..., cumulative=True)`), `GAMMA_CAP`.
- `HiddenFactorPolicy(normals_down=True)` (L5s); AV_ipw margins may differ per record (M6 uses each period's cumulative gamma_hat).
- `configs/paper2_d36.toml`; `scripts/run_paper2.py --design D36` (results in `results/paper2_d36/`), one thread per worker.

### Added (Paper 2: D35 recorded and validation runner; 2026-12-27)
- D35 in `RESEARCH_DECISIONS.md` (approved by Ali Raza before any D35 run on data). The test run waits for Prof. Kotenko's view or Ali's decision.
- `configs/paper2.toml` (the approved settings), `nadmon.paper2.run_stream` (every labelling process and monitor on one stream, with measured and true estimation error per refit period), `scripts/run_paper2.py` (the controlled UNSW-NB15 grid; labelling history from the reference half of validation only), `tests/test_paper2_runner.py`.

### Added (Paper 2, step 1: code, tests and proof; design approved 2026-12-27, no data run)
- Labelling processes L1-L5 in `nadmon.policies`: `ScorePolicy`, `WorkloadAlertFirstPolicy`, `HabitChangePolicy`, `HiddenFactorPolicy` (the only one reading true labels, on purpose).
- `nadmon.propensity_estimation`: counted rates (M2) and logistic regression (M3) applied in time order with `rolling_probabilities` (fits use only decisions released before each window, refit every 5 windows, floor 1%); `gamma_hat` (measured estimation error) and `true_gamma`.
- `nadmon.propensity.Unweighted` (M1).
- AV_ipw margin: `anytime_valid.increments(..., gamma)` and `threshold_with_margin`; per-record floors `q_min`. With gamma = 1 the increment is Paper 1's exactly. Proof in `docs/PAPER2_MARGIN.md`.
- `tests/test_paper2_step1.py`.

### Added (Stage 0, strengthening the base; 2026-12-26)
- Swappable parts for Paper 2 (refactor, no result changes): `nadmon.policies` (the true labelling process: `RandomPolicy`, `AlertFirstPolicy`, `TopKAuditPolicy`), `nadmon.propensity` (what a weighted monitor is told: `KnownProbabilities`, `AssumedRate`; Paper 2 adds estimated sources) and `nadmon.streams.Stream` (one stream type for every dataset and detector, built from the common predictions columns). `labels.label_mask`, `anytime_valid.labelling_probabilities` and `triage.triage_mask` now delegate to `nadmon.policies`; `tests/test_policies.py` checks against verbatim copies of the v1.0-jnsm functions that masks, probabilities and AV_ipw alarms are identical. Detectors were already swappable through `nadmon.models.MODELS`.
- Zenodo archive: release `v1.0-jnsm-zenodo` (same commit as `v1.0-jnsm`, b14a71b) archived with DOI 10.5281/zenodo.25654251 (all versions: 10.5281/zenodo.25654250); DOI badge in `README.md`, DOIs and ORCID in `CITATION.cff`.
- `scripts/data_checksums.py write` keeps the recorded rows of datasets that are not configured, so the table can be filled one dataset at a time; `verify` explains when no table exists yet. `REPRODUCE.md` gives the Kyoto 2006+ download location.
- `nadmon.checksums` and `scripts/data_checksums.py` (`write` / `verify`): SHA-256, size and relative path of every raw data file the studies read (UNSW-NB15, CIC-IDS-2017, LUFlow 2020-06-19 to 2021-02-28, Kyoto 2006+ 2006-2015), recorded in `docs/data_checksums.csv` once written on the machine that holds the data; tests in `tests/test_checksums.py`.
- `docs/PAPER1_CLAIMS.md`: the claims of the JNSM submission with their numbers, sections and result folders, and what Paper 1 does not claim, so that later papers do not overlap.
- `scripts/reproduce_all.sh` now also re-runs AV_dr (D32), Kyoto 2006+ (D33) and the self-updating detector (D34), keeps the hand-written `FINDINGS.md` files, and reports differences in `configs/` as well as `results/`.
- `.github/workflows/tests.yml`: the full test suite runs on GitHub on a clean installation at every push and pull request. No new package; it installs the pinned `requirements-dev.txt` and `requirements-service.txt`.
- `REPRODUCE.md`: Kyoto 2006+ data source and setting, service requirements and editable install in the environment step, D32-D34 in the results table.

### Added (Kyoto 2006+, D33; 2026-12-07)
- `pyarrow==26.0.1` pinned in `requirements.txt` (approved by Ali Raza) to read the Kyoto 2006+ AnoShift parquet files.
- `RESEARCH_DECISIONS.md`: D32 (doubly robust anytime-valid monitor) and D33 (Kyoto 2006+), recorded before any code or run.

### Added (strengthening layers, D29-D31; 2026-12-07)
- D29 `nadmon.anytime_valid` and `scripts/run_av_monitor.py`: weighted anytime-valid monitor AV_ipw (inverse-probability-weighted betting e-detector on miss and false-positive rates; false-alarm bound by Ville's inequality). `scripts/run_pr_baseline.py` now accepts another monitor function (D28 outputs unchanged).
- D30 `nadmon.triage` and `scripts/run_triage.py`: capacity-limited top-K triage with a random audit; `labels.pool_cohorts` accepts per-record weight sums (Kish ESS).
- D31 `scripts/run_d31.py` (ablation, window size 2,500 / 10,000, MLP), `nadmon.significance` and `scripts/run_significance.py` (exact McNemar, Holm); `nadmon.models.mlp` (scikit-learn MLPClassifier, no new package).
- Reproducibility: `REPRODUCE.md`, `scripts/reproduce_all.sh` (one-command re-run in a fresh clone), `Dockerfile` and `.dockerignore` (same pins; not build-tested in the cloud workspace, which has no Docker daemon), `.zenodo.json` (metadata for a Zenodo DOI of a GitHub release).

### Added (baselines, D24)
- `river==0.27.0` pinned in `requirements.txt` for the published drift detectors (DDM, EDDM, ADWIN, HDDM_A, HDDM_W, Page-Hinkley) used as baselines (D24).
- `RESEARCH_DECISIONS.md`: D24, comparison with published baselines, approved 2026-12-05 before any baseline run.

### Added (monitoring service)
- `API_DESIGN_SPEC.md`: design of the monitoring service, decisions S1-S9, approved 2026-11-30.
- Build step M1: `src/nadmon_service/` with `config.py` (frozen service config in the format of `configs/strategies.toml` plus a `[service]` section) and `engine.py` (`Monitor`: windows of predictions, labels with their source, release after the label delay, cohorts and alarms through the unchanged thesis functions). `tests/test_service_engine.py`: the engine gives the same cohorts and alarms as the offline pipeline for random, partial, immediate and alert-first (weighted) labels.
- Build step M2: `nadmon_service.store` (SQLite through the built-in `sqlite3`: detectors, windows, records, labels with source and late flag, frozen window counts; schema version 1) and `nadmon_service.service.MonitorService` (every request checked by the engine and saved in one transaction; memory rebuilt from disk if saving fails). The engine now validates a whole window or label request before storing any of it. `tests/test_service_store.py`: a service restarted twice ends in the same state as one that never stopped; rejected and failed requests save nothing. 87 windows of 5,000 labelled records: about 4 s to feed, 1 s to reload. `service_data/` is git-ignored.
- Build step M3: `nadmon_service.app` (FastAPI: register a detector, send windows and labels, release, read status, cohorts and alarms; `X-API-Key` on every write; errors 401/404/409/422; OpenAPI docs at `/docs`) and `python -m nadmon_service` to start it. Service packages pinned in `requirements-service.txt` (FastAPI 0.165.0, uvicorn 0.54.0, httpx 0.29.0) and the `service` extra; the research environment is unchanged. `tests/test_service_api.py` (skipped where FastAPI is not installed): a full stream sent over HTTP gives the same alarms as the offline pipeline; key, validation and error cases; state survives an app restart.
- Build step M4: `nadmon_service.explain`. Every alarm is explained: recall and FPR of the alarming cohorts against validation (reference FPR derived from the frozen recall and calibrated F1: 0.00542 for feb_rf), the cause with the unchanged thesis rules (`window_attribution.cause`), the attack categories with their share and recall against the validation mix (weighted under alert-first labels), and a one-line summary. `status` reports observed labelling rates on the last 20 released windows with warnings: labels look alert-first under a random config; audit rate above the declared p_normal (false-alarm risk); below the declared rate (info); below the minimum audit rate m_min / (unflagged per window x max_span). Optional `[reference.categories]` in the config. `scripts/register_detector.py` registers a detector from `configs/strategies.toml` without hand-escaping (adds `[service]` and the validation category mix from `results/attack_share/category_recall.csv`; `--dry-run`). `tests/test_service_explain.py`.
- Build step M5 (branch `service-m5-replay`): `nadmon_service.replay` sends a recorded stream through the HTTP API window by window with its labels; `scripts/replay_service_test.py` is the acceptance test S9: the February test stream under the ten label conditions of the thesis, with the same label draws as the offline test run, must give the B alarms of `results/strategies/test/natural_test.csv`, and the weighted rule (B_ipw_ess) the offline result on the same alert-first labels. Runs in process (FastAPI TestClient, temporary database), about a minute. `tests/test_service_replay.py`.
- M5 fix after Ali's first run on Windows (all 11 replays matched, then a crash): the app closes its database when it stops (lifespan; WAL checkpoint first), so the temporary database can be deleted on Windows; the replay script ignores clean-up errors of the temporary folder. `httpx2` replaces `httpx` for the TestClient (Starlette deprecation).
- M5 result (Ali, 2026-11-30, commit cf0dd25): acceptance test PASSED, 11 of 11 replays identical to the thesis results (`results/service_acceptance/`).
- Build step M6 (dashboard, `DASHBOARD_DESIGN_SPEC.md` DS1-DS8, approved 2026-11-30): `src/nadmon_service/dashboard/` (index.html, app.js, style.css, chartdata.js) served at `/dashboard/`, `/` redirects there. Read-only, no frameworks, no internet; light and dark mode; status badge, key numbers, labelling warnings, SVG chart of calibrated F1 per cohort (threshold, degraded points, alarm markers, grey bands for insufficient evidence), alarms with explanations and validation category mix, cohort table; refreshes every 10 s. `status` now reports `insufficient_evidence_since_window`, so a run of unjudged cohorts is shown as "no verdict", never as the last healthy verdict (found in the visual check). `scripts/demo_dashboard.py` fills `service_data/demo.db` from the February test stream (three detectors). Tests: `tests/test_service_dashboard.py`, `tests/js/chartdata.test.cjs` (Node).

### Fixed
- Resampled streams depended on Python's string-hash seed: `scenarios._blend` and `shift_mix` built stratum mixes from sets, so the same seed gave different streams in every process. Keys are now sorted; `tests/test_scenarios.py::test_streams_do_not_depend_on_python_hash_seed`. Explains the B differences in the D21/D22 reproduction checks; earlier conclusions unchanged (comparisons are within runs).

### Research
- D23 runs (Ali, 2026-11-26). Attribution: all 11 degraded test windows are missed Fuzzers; the dip of windows 43-57 is about 80% a change of attack mix (Generic 74% -> 8% of attacks, Fuzzers 4% -> 28%), every B alarm on real test windows falls inside the degraded period. Sensitivity: under random labels 0.03 = 0.05 (no false alerts, 1-2 windows earlier on gradual changes); 0.10 misses changes near the harm boundary (X1 rare 85% on test); with alert-first labels only 0.05 keeps B_ipw clean. Threshold stays 0.05.

### Added
- D23 (approved 2026-11-26): attribution of the real test-window alarms (`nadmon.window_attribution`, `scripts/attribute_test_alarms.py`) and the B alarm-threshold sensitivity analysis with drops 0.03 and 0.10 (`scripts/run_threshold_sensitivity.py`); `tests/test_window_attribution.py`.

### Research
- D22 validation and test runs (Ali, 2026-11-26); `results/strategy_a_floor/FINDINGS.md`. No epsilon kept real validation windows at 5% flagged (0.3: 27%); at epsilon 0.3, 21% of real test windows flagged and no harmful change detected: pre-registered criteria not met. On real test windows, an input shift at windows 43-49 preceded B's alarms and moved C_active_floor's alarms about 5 windows earlier (one event).

### Added
- D22 (approved 2026-11-23): Strategy A with a minimum effect size. `strategies.window_feature_tests` (p-value and effect size: Kolmogorov-Smirnov statistic, total variation distance), `nadmon.effect_floor` (A_floor, C_active_floor; epsilon calibrated on real validation windows, q on stable streams), `scripts/run_strategy_a_floor.py` and `tests/test_effect_floor.py`.

### Research
- D21 validation and test runs (Ali, 2026-11-23); `results/strategy_a_rolling/FINDINGS.md`. Both success criteria met on test: A_rolling 0% false warnings on stable streams (fixed reference 100%), C_active_rolling faster than B in 54% of harmful streams (fixed-reference C_active 26%), never slower. On real time-ordered windows A (fixed or rolling) still flags every window: statistical tests detect differences too small to matter (practical-significance floor needed).

### Added
- D21 (approved 2026-11-23): Strategy A with a moving reference. `nadmon.rolling_a` (A_rolling, A_anchored, C_active_rolling; calibration, grid and time-ordered runs on the streams and label draws of the earlier strategy runs), `scripts/run_strategy_a_rolling.py` (validation calibration to `configs/strategy_a_rolling.toml`, then a one-time test run with the same guards as `scripts/run_strategy_test.py`), and `tests/test_rolling_a.py`.

### Added
- `LICENSE` (MIT) and `CITATION.cff`, before making the repository public for the Paper 1 submission.

### Added
- `scripts/plot_label_bias.py`: Paper 2 Figures 2 (false alarms and detection over p_alert x p_normal, per rule) and 3 (against p_normal at p_alert 0.9, 95% Wilson intervals, audit bound 2.5%) for feb_rf and feb_hgb, validation and test, in `results/label_bias/figures/` (PNG, PDF and the plotted values as CSV).

### Research
- CIC-IDS-2017 Friday label-bias runs (Ali, 2026-11-16); section 6 of `results/label_bias/FINDINGS.md`. cic2_rf has two harmful events (missed Portscan variant, DDoS); alert-first labels leave the attack-heavy cohorts without enough labelled normal records, so B, B_ipw and B_ipw_ess go silent while B_ipw_eff detects both events at every policy; no false alarms with correct weights. cic2_hgb has no harmful event; with a halved assumed rate only B_ipw_ess stays free of false alarms.

### Added
- `scripts/run_label_bias_cic.py` and `nadmon.natural_bias` (D20): label-bias study on CIC-IDS-2017 Friday in time order with real events as ground truth; outputs in `results/label_bias/cic2_<model>/`.

### Added
- `scripts/train_cicids2017.py --split cic2` (D2): train Monday-Wednesday plus the first 50% of Thursday, validate on the last 50% of Thursday, monitor Friday (`nadmon.cicids2017.split_day_boundary`). Outputs in `results/runs/cic2_<model>/`; prediction files keep destination port and protocol for the scenario strata. The Paper 1 split is unchanged.

### Research
- Label-bias study for feb_hgb on validation and test (Ali, 2026-11-16); section 5 of `results/label_bias/FINDINGS.md`. The messages for feb_rf hold for feb_hgb (B_ipw_ess 0% false alarms everywhere); only X2 is harmful for feb_hgb on validation and no harmful scenario exists on test.

### Added
- `scripts/run_label_bias.py --model feb_hgb` (D19): the label-bias study for the second detector. Its reference values come from its validation predictions (`nadmon.label_bias.model_reference`) and are written to `configs/reference_feb_hgb.toml`; outputs in `results/label_bias/feb_hgb/<partition>/`, now including `scenarios.csv`.

### Research
- Label-bias study re-run on validation and confirmed on test (Ali, 2026-11-15); `results/label_bias/FINDINGS.md` replaces the validation-only file. B_ipw_ess (Kish effective sample size) keeps false alarms at 0-1% under every policy and under wrongly assumed rates, and stays silent below ~2.5% labelling of normal traffic, matching the bound m_min / (normals per window x max_span).

### Added
- Variant B_ipw_ess (RESEARCH_DECISIONS.md D18): eligibility on the Kish effective sample size of the weighted labels (`labels.kish_ess`, `pool_cohorts(..., weights=...)`). 2 new tests (117 total).

### Fixed
- `pool_cohorts` cast weighted (float) counts to integers, truncating at most one count per cohort for B_ipw_eff. The validation label-bias run must be repeated before the test run.

### Research
- Label-bias study on validation (Ali, 9.2 min) summarised in `results/label_bias/validation/FINDINGS.md`: uncorrected monitoring fails once normal traffic is labelled at 10% or less; B_ipw repairs it down to 5% with 0-1.5% false alerts; at 1-2% the eligibility rule decides the outcome (B_ipw_eff recovers detection, adds false alarms); underestimating the labelling rate of normal traffic is the costly error.

### Added
- Label-bias study for Paper 2 (RESEARCH_DECISIONS.md D17): `nadmon.label_bias` (fixed policy grid with audit sampling and wrong weights) and `scripts/run_label_bias.py` (`--partition validation|test`, no calibration). Label conditions now carry true and assumed labelling probabilities; new variant B_ipw_eff pools and checks eligibility on weighted counts. 1 new test (115 total).

### Research
- One-time test run (Ali, 2026-11-15) summarised in `results/strategies/test/FINDINGS.md`: B with calibrated F1 and B_ipw hold out of sample (B_ipw: false alerts 0-0.5%, detection 99.5-100% under alert-first labels; B: 93.5-100% false alerts); Strategy A warns on every test stream before any change; C-active's speed-up shrinks from 58% to 26% of streams.

### Added
- `scripts/run_strategy_test.py`: the one-time February test run (design spec D1). Reads the frozen `configs/strategies.toml` and recalibrates nothing; refuses to run if the config comes from a quick run, differs from the validation run's `calibration.json`, is uncommitted (checked with git, or confirmed with `--confirm-committed` when git is not on PATH), or a test run already exists (`--resume-identical` only for an interrupted run with a byte-identical config). `--check-only` runs the guards alone.
- `dataset.load_test` (February records after the validation cutoff, count-checked against 435,843); `nadmon.february` (validation/test partitions shared by both scripts); `nadmon.frozen` (config reading, checks, hash).
- 5 tests for the guards (114 in total).

### Research
- Second full validation run (Ali, 2026-11-14) in `results/strategies/validation/FINDINGS.md` sections 7-8: B_ipw removes the alert-first bias (false alerts 100% -> 0%, harmful detection 6-13% -> 100%); A_natural's threshold becomes q = 1.0, so A is either always warning or never warning on real traffic. `configs/strategies.toml` is final for the test run.

### Added
- Variant **B_ipw** (`nadmon.labels.ipw_cohorts`): Strategy B on inverse-probability-weighted counts; removes the alert-first bias on synthetic data (RESEARCH_DECISIONS.md D15).
- Variant **A_natural** and **C_active_natural** (`nadmon.strategies.calibrate_q_windows`): Strategy A's threshold set on the real time-ordered validation windows (D16).
- `configs/strategies.toml` gains `q_natural` and the IPW probabilities; the full validation run must be repeated to fill them before the test run. 4 new tests (109 total).

### Research
- Full validation run (Ali, 200 streams, 127 min) summarised in `results/strategies/validation/FINDINGS.md`: B with calibrated F1 detects every harmful stream with no false alerts under random labels; label delay sets detection delay (delay + 1 window) and scarce labels add up to 6 windows when attacks are rare; A is fastest but warns on all harmless streams and flags 100% of real time-ordered windows; C-active is one window faster than B; alert-first labelling makes B false-alarm on every stable stream and miss most harmful changes.

### Added
- Harder scenario variants `_rare` and `_gradual` for each harmful scenario (`nadmon.scenarios.harder_variants`), and `nadmon.experiment.run_natural` for the real validation windows in time order; both in `run_strategy_experiment.py` (approved 2026-11-12).

### Research
- Quick validation run (Ali, 20 streams): all six scenarios usable; q = 0.038 (one feature in 26); B with calibrated F1 detected every harmful stream with no false alerts, plain F1 alarmed on every H1 stream, A warned on every input shift, C-active one window faster. Near-ceiling results motivated the harder variants.

### Added
- `nadmon.evaluation`: event scoring per stream (D12), Wilson intervals, bootstrap median delay, McNemar and Wilcoxon paired comparisons (D13).
- `nadmon.experiment`: partitions, label conditions, per-stream runs of A, B-F1, B, C-passive and C-active, calibration of Strategy A's q and Strategy C's association period, full grid (D14).
- `scripts/run_strategy_experiment.py`: loads February validation features, calibrates, writes `configs/strategies.toml`, runs the validation grid, writes `results/strategies/validation/`. `--quick` for a short first run.
- 8 end-to-end tests on a synthetic partition (103 tests in total).

### Research
- Synthetic end-to-end check: B detects harmful shifts; A warns on every input shift including harmless ones; plain F1 alarms on fewer attacks while calibrated F1 does not. Alert-first labelling inflates the estimated FPR and makes calibrated F1 alarm on a healthy model (design spec D7 note).

### Changed
- **Decision change (RESEARCH_DECISIONS.md sections 3 and 16):** Strategy B's primary metric is calibrated F1 instead of F1; plain F1 stays as variant B-F1. Approved by Ali on 2026-11-12 with all design-spec decisions D1-D14.

### Added
- `nadmon.strategies`: Strategy A (KS and chi-square tests with sparse categories merged, Benjamini-Hochberg, changed-feature proportion, warnings, calibration of q), Strategy B (cohort metric, alarm rule with alarm state and re-arm, label release times), Strategy C (passive warning classification, active single-cohort confirmation, association period). 14 tests.

### Research
- With benign strata by service, protocol and state, all six scenarios have clean ground truth on February validation; X2 reaches FPR 6.4% via `none|udp|INT` (FPR 24.8%) and `none|udp|REQ`. This strata level is now the standard (design spec D3).
- Scenario check on February validation (Ali's run, 2026-11-12): S0, H1, H2, H3 and X1 have clean ground truth; X2 cannot be built from services alone, because the noisiest benign service has FPR 1.1% (ftp) and moving all benign traffic there lowers calibrated F1 by only about 0.01.

### Changed
- Benign strata can be finer (service, protocol and connection state) to look for concentrated false positives for X2; `export_validation_categories.py` exports Proto and State, and `check_scenarios.py` reports both levels.

### Added
- `nadmon.labels`: label availability (random and alert-first), release delay, labelled cohort counts, cohort pooling and `n_min` (design spec D7, D8).
- `nadmon.scenarios`: strata, compositions, expected calibrated F1, ground-truth classification (D4) and the stream builder with onset and ramp; standard scenarios S0, H1-H3, X1-X2 (D3).
- `scripts/check_scenarios.py`: which scenarios can be built from February validation, plus label-cohort pooling per availability. Writes `results/scenarios/`.
- 17 tests (`tests/test_labels.py`, `tests/test_scenarios.py`).

### Changed
- `scripts/export_validation_categories.py` also exports each record's `Service` (benign strata for H2 and X2). Re-run it before `check_scenarios.py`.

### Added
- `STRATEGY_DESIGN_SPEC.md`: proposed design for Strategies A, B and C under delayed and partial labels (decisions D1-D14, answering the open questions in RESEARCH_DECISIONS.md section 12). Awaiting approval; RESEARCH_DECISIONS.md stays authoritative until then.

### Added
- Calibrated F1 (Siblini et al.) as a monitored metric: `nadmon.attack_share.calibrated_f1`, column `f1_calibrated` in window tables and the resampling simulation, with the run's pooled validation attack share as the reference share. Included in alarm attribution and `results/comparison.md`. Three new tests.

### Changed
- Figure 3 (resampled metrics) uses a legend instead of line-end labels, which overlapped.

### Research
- Calibrated F1 across all six runs (`results/robustness_summary.md`): removes every attack-share and attack-free-window alarm (feb_hgb 9 -> 3, cic_hgb 34 -> 13 alarms), keeps both January false-positive bursts, and has 0-0.5% simulated false alarms at 1% attacks except cic_rf (FPR 0, identical to F1; residual alarms are small-sample recall noise). Added as claim 6 in `paper1_status_and_claims.xlsx`.
- February RF baseline: calibrated F1 gives 0-0.5% simulated false alarms at every attack share (F1 and MCC: 100% at 0.5-2%) and the same real alarms as recall (4 all-window, 1 first-10), all from missed Fuzzers. Existing metrics and alarm counts unchanged.

### Research
- Structured literature search for Paper 1 (`literature/structured_search.md`, 12 new logged queries, 12 new studies including 3 in Russian). No study found combining windowed monitoring of NIDS models, changing attack prevalence and alarm-level evaluation. Prevalence dependence of F1/MCC is known (Guesné et al. 2024; Siblini et al.), so Paper 1 is framed as an empirical study of monitoring-metric behaviour and should add calibrated F1 as a comparison.

### Added
- `scripts/attribute_alarms.py`: labels every confirmed alarm window by cause (missed attacks with category and whether it was seen in training, false-positive burst, too few attacks to judge, attack-share effect), checked against each run's alarm table. Results in `results/alarm_attribution/`.
- `results/cicids2017_findings.xlsx`: spreadsheet of the CIC-IDS-2017 findings.
- CIC-IDS-2017 section and alarm attribution in `results/robustness_summary.md`.

### Fixed
- CIC-IDS-2017 epoch seconds were computed from microseconds as if nanoseconds, so window start times showed 1970. Window order and metrics were unaffected. Re-run the two CIC runs to correct the committed times.

### Added
- CIC-IDS-2017 pipeline: `nadmon.cicids2017` (loading, cleaning, time sorting, features) and `scripts/train_cicids2017.py` (train Monday-Thursday, monitor Friday), analysable with `analyze_attack_share.py --run cic_<model>`. Decisions in RESEARCH_DECISIONS.md, section 14.
- End-to-end CIC-IDS-2017 tests on synthetic day files built on the real header.

### Changed
- Window metrics that are undefined (e.g. recall in a window without attacks) are NaN instead of 0, and the Strategy B rule skips such windows. UNSW-NB15 results are unchanged (verified). Alarm tables gain an `eligible_windows` column.
- Model pipelines accept any feature columns; analysis no longer assumes UNSW-NB15's Generic and Fuzzers categories exist.

### Research
- Four-run robustness summary (`results/robustness_summary.md`). Replicates in all runs: Fuzzers cause 89-98% of missed attacks; under pure attack-share change F1/MCC alarm falsely while recall and balanced accuracy do not. Reference-period sensitivity is February-specific. January shows false positive bursts (windows 12-14) that F1 flags but balanced accuracy hides, so Strategy B should monitor recall and FPR separately.

### Added
- `scripts/profile_cicids2017.py`: profiles the improved CIC-IDS-2017 day files (rows, time ranges, ordering, labels, `Attempted Category`, invalid values) before the experiment is designed. Folder set by `cicids2017_dir` in `configs/paths.toml`.
- Reference for the improved CIC-IDS-2017 / CSE-CIC-IDS-2018 datasets (Liu et al., IEEE CNS 2022).

### Added
- `nadmon.sessions`: January and February capture sessions with the same chronological 50/20/30 split rule (February keeps its frozen counts).
- `nadmon.models`: Random Forest (baseline) and histogram gradient boosting pipelines.
- `scripts/train_model.py`, `scripts/compare_runs.py`, `scripts/run_robustness.bat` for robustness runs on a second model and the January session.
- `analyze_attack_share.py --run <name>` analyses any run; category data come from the run's predictions file.
- End-to-end tests on synthetic raw files for both models.
- Scoping literature review (`literature/scoping_review.md`), search log and 13 new references.
- Robustness-run decisions in RESEARCH_DECISIONS.md, section 13.

### Fixed
- Port conversion extended for the January session: hexadecimal `sport` values are converted like `dsport`, and `-` (no port, 9 January records) is encoded as -1. Preprocessing errors now list failing columns and values. February is unaffected.
- Dataset total in `nadmon.sessions` corrected to the audited 2,540,047 records (was 2,540,044 from the dataset's published description); a test now ties it to PROJECT_CONTEXT.md.

### Research
- January's default validation partition contains no attacks (training: 4.09%). January becomes a replication-only session; its split will be chosen from its full attack timeline (`scripts/describe_session.py`). `train_model.py` now stops when a partition has fewer than 100 attacks.
- January timeline: all 22,215 attacks fall in a two-hour burst (11:49-13:49 UTC, windows 1-38 of 218). January now uses the approved `attack_period_50_50` rule: the attack period is split 50/50 into training and validation; later attack-free traffic is not used.
- `feb_hgb` (gradient boosting, February): recall 0.991, FPR 1.75%, F1 0.961; the reference-period effect and the pure attack-share false alarms replicate.
- Scoping review: Generic dominance (about 65% of UNSW-NB15 attacks) and Fuzzers overlapping normal traffic are already reported at the dataset level (Zoghi and Serpen; Flood et al.). The candidate contribution is their temporal consequence for window-level monitoring and degradation alarms.

### Added
- `nadmon.attack_share`: closed-form F1/MCC from rates, vectorised window metrics (recall, FPR, MCC, balanced accuracy, ROC AUC, average precision), F1 decomposition, controlled attack-share resampling and the Strategy B alarm rule.
- `scripts/analyze_attack_share.py` and results in `results/attack_share/` (tables, figures, README with findings).
- `scripts/export_validation_categories.py` to export validation attack categories on the machine holding the raw data.

### Changed
- Provenance `git_uncommitted_changes` now ignores generated files in `results/`, so it reports only uncommitted code or documentation changes.

### Research
- Window F1 variation is mostly real detection change, not attack-share arithmetic: pooled recall/FPR at each window's attack share explains R² = 0.17 of window F1; each window's own recall/FPR explains R² = 0.88.
- Low-attack windows (two contiguous periods at the start and end of validation) have lower recall (0.868 vs 0.978) and higher FPR (0.79% vs 0.37%).
- Under pure attack-share change, the F1-drop rule raises false alarms in all simulated streams at shares of 2% or less; balanced accuracy and recall do not.
- The candidate reference period (windows 1-10) is itself a low-performance regime; the reference choice changes which windows count as degraded.
- Category audit: Generic attacks are 69% of validation attacks (recall 1.000) and cause the attack-share swings; Fuzzers (recall 0.581) cause 89% of misses. The category mix explains R² = 0.67 of window recall. Recall excluding Generic is 0.895.
- Within-category analysis: of the 0.121 pooled recall gap between low- and high-attack windows, 0.088 (73%) comes from the category mix and 0.032 (27%) from lower recall within categories, all of it Fuzzers (recall 0.386 in windows 1-10, 0.644 in windows 11-49).
- Category analysis split into a local export step and a summary step that runs from the committed category tables; added figures 5 and 6.

### Fixed
- Run provenance now records the git commit even when the git command line is not installed (for example with GitHub Desktop only), by reading it from the `.git` folder.
- Baseline outputs are written with LF line endings on every OS, so re-runs on Windows no longer show unchanged result files as modified.

### Research
- Baseline re-run in the pinned environment (Python 3.14.3, scikit-learn 1.8.0, Windows 11) reproduced all validation metrics exactly.

## 2026-11-07 — Reproducible repository setup

### Added
- Python package `nadmon` under `src/` holding the dataset, metrics, configuration and provenance code previously inside `scripts/baseline.py`.
- Pinned environment (`requirements.txt`, `requirements-dev.txt`, `pyproject.toml`). scikit-learn is pinned to 1.8.0, the version used to train the saved baseline model.
- Machine-specific dataset path in `configs/paths.toml` (template: `configs/paths.example.toml`) or the `NADMON_DATA_DIR` environment variable.
- `scripts/check_environment.py` to confirm package versions, dataset location and model loading.
- pytest suite, including a test that recomputes the validation window metrics from the saved predictions.
- Run provenance (git commit, package versions, platform) recorded in `baseline_summary.json` on the next baseline run.
- Shared VS Code settings with Ruff formatting; `.gitattributes` for consistent line endings.
- `literature/` folder for review notes and references.

### Changed
- `scripts/baseline.py` now uses the `nadmon` package and the configured paths. The training procedure, features, split and model settings are unchanged.
- `.gitignore` now commits shared VS Code settings and ignores the local path configuration.

### Fixed
- Removed byte-order marks from the documentation files.
- Repaired the repository structure section of README.md and updated stale TODO items.


## 2026-11-05 — Initial baseline and documentation

### Added
- Initial project documentation.
- Research context and project background.
- Research aims, questions, and objectives.
- Methodological decision record.
- Project task and progress tracker.
- Git ignore rules for generated models, predictions, datasets, temporary files, and secrets.

### Research
- Established the initial UNSW-NB15 chronological experimental dataset split.
- Completed initial feature-selection and data-conversion audits.
- Trained and evaluated the initial Random Forest baseline.
- Generated validation predictions and window-level metrics.
- Established the initial comparison framework for Strategies A, B, and C.

### Current Baseline
- Random Forest with 200 trees.
- Validation F1-score: 0.972821.
- Validation precision: 0.977826.
- Validation recall: 0.967868.
- Validation false positive rate: 0.00542.

### Pending
- Validation-window attack-category composition audit.
- Investigation of window-level F1 variation.
- Justification of the stable reference period.
- Minimum labelled sample-size determination.
- Implementation of monitoring Strategies A, B, and C.
- Automated software tests.
