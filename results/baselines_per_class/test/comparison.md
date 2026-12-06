# Baselines against Strategy B: February test (D25: detectors on per-class error streams)

Stable and harmless streams: S0, H1-H3. Harmful: X1, X2 with rare and gradual variants. Random labels: nine conditions pooled. 95% Wilson intervals.

| Labels | Method | False alarms (stable + harmless) | H1 (fewer attacks) | Harmful detected | Rare attacks detected | Median delay |
|---|---|---|---:|---|---:|---:|
| alert-first | B | 98.5% (97.4%-99.1%) | 99.0% | 59.8% (56.9%-62.5%) | 57.5% | 7 |
| alert-first | B_ipw_ess | 0.0% (0.0%-0.5%) | 0.0% | 99.9% (99.5%-100.0%) | 99.8% | 8 |
| alert-first | DDM_default | 99.0% (98.0%-99.5%) | 99.0% | 99.8% (99.3%-99.9%) | 99.5% | 5 |
| alert-first | DDM_tuned | 93.6% (91.7%-95.1%) | 97.0% | 58.4% (55.6%-61.2%) | 43.2% | 13 |
| alert-first | EDDM_default | 100.0% (99.5%-100.0%) | 100.0% | 100.0% (99.7%-100.0%) | 100.0% | 5 |
| alert-first | EDDM_tuned | 9.5% (7.7%-11.7%) | 8.5% | 80.5% (78.2%-82.6%) | 53.8% | 11 |
| alert-first | ADWIN_default | 0.1% (0.0%-0.7%) | 0.0% | 100.0% (99.7%-100.0%) | 100.0% | 5 |
| alert-first | ADWIN_tuned | 2.6% (1.7%-4.0%) | 1.5% | 100.0% (99.7%-100.0%) | 100.0% | 5 |
| alert-first | HDDM_A_default | 0.0% (0.0%-0.5%) | 0.0% | 77.4% (75.0%-79.7%) | 50.0% | 6 |
| alert-first | HDDM_A_tuned | 0.5% (0.2%-1.3%) | 0.5% | 82.8% (80.6%-84.9%) | 50.2% | 6 |
| alert-first | HDDM_W_default | 0.0% (0.0%-0.5%) | 0.0% | 50.0% (47.2%-52.8%) | 50.0% | 5 |
| alert-first | HDDM_W_tuned | 0.2% (0.1%-0.9%) | 0.5% | 50.1% (47.3%-52.9%) | 50.0% | 5 |
| alert-first | PageHinkley_default | 0.4% (0.1%-1.1%) | 0.5% | 83.5% (81.3%-85.5%) | 50.5% | 6 |
| alert-first | PageHinkley_tuned | 0.4% (0.1%-1.1%) | 0.5% | 83.5% (81.3%-85.5%) | 50.5% | 6 |
| no labels | CBPE | 25.0% (22.1%-28.1%) | 100.0% | 100.0% (99.7%-100.0%) | 100.0% | 1 |
| no labels | ATC | 6.5% (5.0%-8.4%) | 0.0% | 83.3% (81.1%-85.3%) | 50.0% | 1 |
| no labels | OutputKS | 100.0% (99.5%-100.0%) | 100.0% | 9.0% (7.5%-10.8%) | 0.0% | 3 |
| random | B | 0.0% (0.0%-0.1%) | 0.0% | 100.0% (99.9%-100.0%) | 100.0% | 8 |
| random | B_ipw_ess | 0.0% (0.0%-0.1%) | 0.0% | 100.0% (99.9%-100.0%) | 100.0% | 8 |
| random | DDM_default | 98.2% (97.9%-98.5%) | 96.8% | 99.6% (99.4%-99.7%) | 98.7% | 6 |
| random | DDM_tuned | 91.7% (91.0%-92.3%) | 90.7% | 63.8% (62.9%-64.7%) | 48.7% | 12 |
| random | EDDM_default | 99.9% (99.8%-100.0%) | 100.0% | 100.0% (100.0%-100.0%) | 100.0% | 5 |
| random | EDDM_tuned | 2.5% (2.2%-2.9%) | 3.2% | 62.2% (61.2%-63.1%) | 50.7% | 15 |
| random | ADWIN_default | 4.3% (3.8%-4.8%) | 0.3% | 100.0% (100.0%-100.0%) | 100.0% | 5 |
| random | ADWIN_tuned | 10.3% (9.7%-11.1%) | 1.0% | 100.0% (99.9%-100.0%) | 99.9% | 5 |
| random | HDDM_A_default | 0.1% (0.0%-0.2%) | 0.2% | 100.0% (100.0%-100.0%) | 100.0% | 7 |
| random | HDDM_A_tuned | 2.3% (2.0%-2.7%) | 1.3% | 100.0% (100.0%-100.0%) | 100.0% | 6 |
| random | HDDM_W_default | 0.0% (0.0%-0.1%) | 0.0% | 39.1% (38.2%-40.1%) | 23.1% | 12 |
| random | HDDM_W_tuned | 2.0% (1.7%-2.4%) | 2.3% | 79.4% (78.6%-80.1%) | 84.6% | 10 |
| random | PageHinkley_default | 6.7% (6.2%-7.3%) | 0.0% | 100.0% (100.0%-100.0%) | 100.0% | 6 |
| random | PageHinkley_tuned | 7.0% (6.5%-7.7%) | 0.0% | 100.0% (100.0%-100.0%) | 100.0% | 6 |
