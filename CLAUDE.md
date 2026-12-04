# CLAUDE.md: instructions for Claude Code in this repository

Read this file fully before doing anything. It replaces the conversation history of earlier sessions.

## Who you work with

- **Ali Raza**, master's student (HSE University, MIEM, "Computer Systems and Networks"). This is his thesis project; he is the only author.
- **He wants to learn to work like a professional developer.** You write the code; he follows every step. So:
  - Before each task, explain in plain, simple English what you are going to do and why (a short plan). His English is good; avoid jargon or explain it.
  - Work in small steps. After each step, say what changed, which file, and how to run or check it.
  - When a command is run, say what it does in one line.
  - Ask him before anything that is hard to undo.
- He reads the diffs in VS Code. Keep changes focused and readable.

## Hard rules

1. **Git:** never commit or push unless Ali asks. He usually commits and pushes himself with GitHub Desktop, so when something is ready, say explicitly: "this needs committing" and suggest a commit message. If he asks you to commit, the author must be `Ali Raza <alirazanaimat12345@gmail.com>`.
2. **Never commit** raw data, trained models (`models/`), prediction CSVs, `configs/paths.toml`, service databases, or supplied PDFs.
3. **Never merge `service-dev` into `main`** without his explicit decision. Work on `service-dev` (it contains everything on `main`).
4. **Research protocol (do not break it):**
   - Every setting of a monitor is calibrated on **validation** data only.
   - Calibrated settings are written to a config file and committed **before** any code reads the test partition. Each test partition is used **once per design**.
   - Every new design is written into `RESEARCH_DECISIONS.md` (next free number after D23) with its reason, expected result and success criteria **before** it runs. Designs that fail are reported as findings, not repaired.
   - Fixed random seeds; every result folder gets a provenance record (code version, package versions), as the existing scripts do.
5. **Ask before downloading anything** or installing new packages; when a package is added, pin it in `requirements*.txt` and note it in `CHANGELOG.md`.
6. Papers, results and decisions also go to his Google Drive (folders "01 Paper 1 - When Is a Drop Real" and "03 Decisions and plans"); that is handled in his chat with Claude, not here. Just tell him when a result is ready to upload.

## The project in short

Monitoring deployed machine-learning network intrusion detectors when labels are **delayed, partial and biased (alert-first)**. Datasets: UNSW-NB15 (February session main; January replication) and the corrected CIC-IDS-2017 (Friday is the monitored stream). Data paths are in `configs/paths.toml` (local, not committed; see `configs/paths.example.toml`).

Three strategies already exist (see `STRATEGY_DESIGN_SPEC.md`, `src/nadmon/`, `scripts/run_strategy_*.py`):

- **A**: label-free, feature-wise KS / chi-square tests with Benjamini-Hochberg; fixed, rolling and minimum-effect-size references (D21, D22). Failed on real traffic.
- **B**: evidence-aware label-based monitor: calibrated F1 at pi0 = 0.198, reference 0.972821, margin delta = 0.05, n_min = 68 labelled attacks, m_min = 500 labelled normal records, pooling up to 5 windows, outcome "insufficient evidence", alarm after k = 2 degraded cohorts, re-arm after 2 healthy. Labels of window w released at window w+d+1.
- **C**: B that needs only one degraded cohort while an A warning is active.
- Biased labels (thesis Chapter 8): inverse-probability weighting, eligibility on the Kish effective sample size (B_ipw_ess), minimum audit rate about 2.5%. Code: `scripts/run_label_bias*.py`, `results/label_bias/`.

Controlled scenarios: 40-window streams of 5,000 records resampled from strata, change at window 21: S0, H1-H3 (harmless), X1, X2 (harmful), with rare and gradual variants; 200 streams per scenario and label condition; nine random-label conditions (delay 0/5/10 x labels 100/50/20%) plus alert-first conditions.

Key documents: `RESEARCH_DECISIONS.md` (decision log D1-D23), `STRATEGY_DESIGN_SPEC.md`, `TODO.md`, `results/*/FINDINGS.md`.

## Current status (5 December 2026)

- Thesis: full draft v1 complete (in Google Docs).
- Paper 1 was desk-rejected three times (Computers & Security, Computer Networks, JISA JISAS-D-26-09755), always for **novelty and missing comparison with published methods**.
- Ali chose **Option A**: one stronger paper that merges Paper 1 with the biased-label study and adds published baselines. Step 1 (novelty position) is done; the document is in his Drive ("Paper 1 rebuild - novelty position and claim").

**New claim:** monitoring an intrusion detector with the labels a security team actually produces (late, few, chosen from alerts): standard drift detectors and label-free estimators fail; the evidence-aware monitor with the alert-first correction raises no false alarms, states its delay in advance, and reports when labels cannot support a verdict.

## Next task: step 2, add the baselines

Start by explaining this plan to Ali and agreeing on it, then write decision **D24** in `RESEARCH_DECISIONS.md` before running anything.

1. **Label-based baselines** on the stream of errors, fed exactly the same delayed, partial and alert-first labels as Strategy B (same label draws, released at the same time): DDM, EDDM, ADWIN, HDDM_A / HDDM_W and Page-Hinkley, from the `river` library (ask before installing; pin the version). A detection of drift counts as an alarm. Calibrate their parameters on validation streams (target: at most 5% of stable validation streams with an alarm, as for Strategy A), freeze, then run test once.
2. **Label-free baselines** using the saved attack probabilities (`AttackProbability` column of the prediction files): CBPE (estimated F1; implement it directly from its definition, or via `nannyml` if Ali agrees to install it), ATC (Garg et al. 2022), and output-distribution drift (KS test on attack probabilities, Rabanser et al. 2019). Same calibration rule.
3. Run all methods on: the controlled scenarios (random-label grid and alert-first grid), the real UNSW-NB15 test windows (degradation in windows 43-57) and CIC-IDS-2017 Friday.
4. Measures as before: detection rate, false-alarm rate, median delay, with 95% Wilson intervals; paired comparison on the same streams.
5. Write `results/baselines/FINDINGS.md` with the numbers, and tell Ali the result is ready.

Reuse the existing stream and label-release code; do not duplicate it. Add tests for any new module (the repo uses `pytest`; run the full test suite before saying a step is done).
