# Network Anomaly Detection Performance Monitoring

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25654250.svg)](https://doi.org/10.5281/zenodo.25654250)

Archived on Zenodo: all versions [10.5281/zenodo.25654250](https://doi.org/10.5281/zenodo.25654250); the version submitted with Paper 1 to the Journal of Network and Systems Management (commit `b14a71b`, tags `v1.0-jnsm` and `v1.0-jnsm-zenodo`) is [10.5281/zenodo.25654251](https://doi.org/10.5281/zenodo.25654251).

Research project investigating the detection of genuine performance degradation in network anomaly detection systems under changing traffic conditions and delayed ground-truth feedback.

## Research Overview

Network traffic distributions change over time. However, a change in traffic does not necessarily mean that an anomaly detection model has become less effective.

This project investigates how to distinguish harmless traffic changes from changes that genuinely reduce detection performance.

Three monitoring strategies are compared:

- **Strategy A — Input-Distribution Monitoring:** Detects changes in network traffic without requiring ground-truth labels.
- **Strategy B — Delayed Performance-Based Monitoring:** Detects performance degradation using ground-truth labels as they become available.
- **Strategy C — Combined Monitoring:** Uses input-distribution warnings and delayed performance confirmation.

The research also investigates how delayed and partially available labels affect monitoring reliability.

## Main Research Question

How do input-distribution monitoring, delayed performance-based monitoring, and combined monitoring compare in detecting genuine network anomaly-detection performance degradation under controlled traffic changes and delayed or partially available ground-truth labels?

## Dataset

The initial experimental dataset is **UNSW-NB15**.

The original dataset contains four CSV files with 2,540,047 records in total.

The February 18, 2015 capture session is used for the initial chronological baseline experiment.

### Dataset Partition

| Partition | Records |
|---|---:|
| Training | 726,426 |
| Validation | 290,575 |
| Testing | 435,843 |
| Total | 1,452,844 |

The original dataset is not included in this repository. Obtain it from its official source and set its location in `configs/paths.toml` (see Setup below).

**Important:** The original raw dataset must remain unchanged.

## Baseline Model

The initial baseline is a Random Forest classifier.

### Model Configuration

- Algorithm: Random Forest.
- Number of trees: 200.
- Class weights: Balanced.
- Random seed: 42.
- Classification threshold: 0.5.
- Numerical features: 23.
- Categorical features: 3.
- Total input features: 26.

### Validation Results

| Metric | Value |
|---|---:|
| Accuracy | 0.98929 |
| Precision | 0.977826 |
| Recall | 0.967868 |
| F1-score | 0.972821 |
| False Positive Rate | 0.00542 |

These results represent the initial validation baseline, not final test performance.

The model has not yet been evaluated through the complete monitoring framework.

## Setup (Windows, cmd)

Requires Python 3.11 or newer (tested on 3.13 and 3.14). From the repository folder:

```bat
py -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
pip install -e .
copy configs\paths.example.toml configs\paths.toml
```

Edit `configs\paths.toml` so `data_dir` points to the folder containing `UNSW-NB15_1.csv` to `UNSW-NB15_4.csv`. Then check the environment and run the tests:

```bat
python scripts\check_environment.py
pytest
```

Re-run the baseline with `python scripts\baseline.py`. The generated model and predictions are written to `models\` and `results\` and are not committed.

The exact package versions are pinned in `requirements.txt`. scikit-learn is pinned to 1.8.0 because the saved baseline model was trained with that version.

## Monitoring Service (API)

This branch (`service-dev`) holds version 1 of the service with the dashboard and the
acceptance test. The version described in the thesis (Chapter 10) is the tag `thesis-v1.0`.


A web service that monitors a deployed detector live with Strategy B of the thesis
(design and decisions in `API_DESIGN_SPEC.md`). Install its packages once, set an API
key, and start it (PowerShell):

```powershell
pip install -r requirements-service.txt
$env:NADMON_API_KEY = "choose-a-long-secret"
python -m nadmon_service
```

Open http://127.0.0.1:8000/docs to see and try every request. Register a detector from
its frozen config (in a second PowerShell window, with the same key):

```powershell
python scripts/register_detector.py configs/strategies.toml --detector feb_rf --label-delay 5
```

The dashboard is at http://127.0.0.1:8000/dashboard/ (read-only; no key needed). To see
it with the real February test stream, build the demo database and start the service on it:

```powershell
python scripts/demo_dashboard.py
python -m nadmon_service --db service_data/demo.db
```

The register script adds the service settings and the validation attack-category mix to the config: `configs/strategies.toml` plus a `[service]` section
(`detector_id`, `label_delay`, `labelling`, `p_alert`, `p_normal`). The database is kept
in `service_data/`, which git ignores.

## Repository Structure

```text
network-anomaly-performance-monitoring/
├── src/nadmon/                  # Reusable research code
│   ├── config.py                # Machine-specific paths (configs/paths.toml)
│   ├── dataset.py               # Column layout, February split, preprocessing
│   ├── metrics.py               # Overall and window-level metrics
│   ├── attack_share.py          # Attack-share effects, decomposition, resampling
│   ├── sessions.py              # January and February sessions and their splits
│   ├── models.py                # Random Forest and gradient boosting pipelines
│   ├── cicids2017.py            # Improved CIC-IDS-2017 loading and features
│   └── provenance.py            # Git commit and package versions for each run
├── scripts/
│   ├── baseline.py              # Train and validate the Random Forest baseline
│   ├── analyze_attack_share.py  # Window performance vs attack share (results/attack_share)
│   ├── export_validation_categories.py  # Export attack_cat for validation rows (run locally)
│   ├── train_model.py           # Train rf/hgb on the feb or jan session
│   ├── train_cicids2017.py      # Train on CIC-IDS-2017 Mon-Thu, monitor Friday
│   ├── profile_cicids2017.py    # Profile the CIC-IDS-2017 day files
│   ├── describe_session.py      # January attack timeline
│   ├── compare_runs.py          # Side-by-side table of all analysed runs
│   └── run_robustness.bat       # Runs feb_hgb, jan_rf, jan_hgb and the comparison (Windows)
│   ├── check_environment.py     # Check versions, dataset path and model loading
├── tests/                       # pytest suite
├── configs/
│   └── paths.example.toml       # Copy to paths.toml (not committed)
├── results/
│   ├── baseline_summary.json
│   ├── validation_window_metrics.csv
│   ├── attack_share/            # Findings, tables and figures (baseline)
│   ├── runs/                    # Robustness runs: <session>_<model>/
│   └── comparison.md            # All runs side by side
├── literature/                  # Scoping review, search log, references.bib
├── models/                      # Generated models; not committed
├── requirements.txt             # Pinned runtime packages
├── requirements-dev.txt         # Adds pytest and ruff
└── pyproject.toml               # Package, pytest and ruff configuration
```

## Project Documentation

| File | Description |
|---|---|
| PROJECT_CONTEXT.md | Overall research background, dataset, baseline, and progress |
| RESEARCH_OBJECTIVES.md | Research aim, questions, objectives, and scope |
| RESEARCH_DECISIONS.md | Approved methodology, decisions, and unresolved questions |
| TODO.md | Implementation and research task tracker |
| CHANGELOG.md | Record of significant project changes |
| literature/README.md | How literature notes and references are organised |

## Licence and Citation

The code is released under the MIT licence (`LICENSE`): it may be used, changed and
redistributed, also commercially, provided the copyright notice and the licence text are
kept. The datasets are not part of the repository and keep their own terms. To cite this
work, use the "Cite this repository" button on GitHub (from `CITATION.cff`) or:

> Raza, A. (2026). network-anomaly-performance-monitoring (version thesis-v1.0) [Computer
> software]. HSE University. https://github.com/alizero390/network-anomaly-performance-monitoring

