# Reproducing the paper's results

Everything in the paper comes from committed code, committed frozen configurations
(`configs/`) and committed results (`results/`). Each design and its success criteria
were recorded in `RESEARCH_DECISIONS.md` before it ran; each test partition was used
once per design.

## 1. Environment

Python 3.13, packages pinned in `requirements.txt` (research) and `requirements-dev.txt`
(adds pytest and ruff). Either

    python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
    pip install -r requirements-dev.txt -r requirements-service.txt
    pip install -e .
    pytest -q                                          # all tests must pass

The same tests run automatically on GitHub at every push (`.github/workflows/tests.yml`),
on a clean installation; tests that need raw data or generated predictions skip there.

or the Docker image (same pins): `docker build -t nadmon .` then `docker run --rm nadmon`.

## 2. Data (not in the repository)

| Dataset | Source | Setting |
|---|---|---|
| UNSW-NB15 (four CSV files) | UNSW Canberra Cyber, official site | `NADMON_DATA_DIR` or `configs/paths.toml` |
| CIC-IDS-2017, corrected version | Engelen et al. (2021), "Troubleshooting an intrusion detection dataset" | `NADMON_CICIDS2017_DIR` |
| LUFlow | github.com/ruzzzzz/LUFlow, commit db7847140f3ca4d6468ce3045b5b62abc92df980 | `NADMON_LUFLOW_DIR` |
| Kyoto 2006+, AnoShift subset (`2006_subset.parquet` ... `2015_subset.parquet`) | Dragoi et al. (2022), AnoShift benchmark; files at storage.googleapis.com/bitdefender_ml_artifacts/anoshift | `NADMON_KYOTO_DIR` |

To confirm you hold exactly the same files, run `python scripts/data_checksums.py verify`:
it compares the SHA-256 of every raw file the studies read with `docs/data_checksums.csv`.

## 3. Re-run everything (one command)

In a **fresh clone** (the script deletes and recomputes the committed outputs of the
studies it re-runs):

    bash scripts/reproduce_all.sh --fresh

It trains the detectors with fixed seeds, re-runs every study of the paper (D24-D34) with
the committed configurations, and lists every result file that differs from the
committed one. `run.json` files always differ (they record time, machine and package
versions). Expect many hours on a two-core machine; each step can also be run alone (the
commands are in the script, one per line).

## 4. Where each result is

| Study | Decision | Results |
|---|---|---|
| Published drift detectors and label-free estimators | D24 | `results/baselines/` |
| Per-class drift detectors | D25 | `results/baselines_per_class/` |
| Label noise and audit drift | D26 | `results/label_stress/` |
| LUFlow (real traffic, 164 days) | D27 | `results/luflow/` |
| Podkopaev-Ramdas sequential test | D28 | `results/pr_baseline/` |
| Weighted anytime-valid monitor AV_ipw | D29 | `results/av_monitor/` |
| Capacity-limited triage | D30 | `results/triage/` |
| Ablation, window size, MLP, paired significance | D31 | `results/ablation/`, `results/window_size/`, `results/mlp/`, `results/significance/` |
| Doubly robust anytime-valid monitor AV_dr | D32 | `results/av_dr/` |
| Kyoto 2006+ (real traffic, five years) | D33 | `results/kyoto/` |
| Self-updating detector on Kyoto 2006+ | D34 | `results/retraining/` |

Each folder has a `FINDINGS.md` with the numbers and what they mean.
