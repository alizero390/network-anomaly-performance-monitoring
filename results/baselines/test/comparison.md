# Baselines against Strategy B: February test (D24)

Stable and harmless streams: S0, H1-H3. Harmful: X1, X2 with rare and gradual variants. Random labels: nine conditions pooled. 95% Wilson intervals.

| Labels | Method | False alarms (stable + harmless) | H1 (fewer attacks) | Harmful detected | Rare attacks detected | Median delay |
|---|---|---|---:|---|---:|---:|
| alert-first | B | 98.5% (97.4%-99.1%) | 99.0% | 59.8% (56.9%-62.5%) | 57.5% | 7 |
| alert-first | B_ipw_ess | 0.0% (0.0%-0.5%) | 0.0% | 99.9% (99.5%-100.0%) | 99.8% | 8 |
| alert-first | DDM_default | 86.1% (83.6%-88.3%) | 99.5% | 97.6% (96.6%-98.3%) | 99.0% | 6 |
| alert-first | DDM_tuned | 63.0% (59.6%-66.3%) | 62.0% | 42.9% (40.1%-45.7%) | 49.8% | 10 |
| alert-first | EDDM_default | 99.0% (98.0%-99.5%) | 100.0% | 100.0% (99.7%-100.0%) | 100.0% | 5 |
| alert-first | EDDM_tuned | 8.1% (6.4%-10.2%) | 11.5% | 54.2% (51.3%-57.0%) | 53.0% | 11 |
| alert-first | ADWIN_default | 25.2% (22.4%-28.4%) | 100.0% | 100.0% (99.7%-100.0%) | 100.0% | 6 |
| alert-first | ADWIN_tuned | 27.5% (24.5%-30.7%) | 100.0% | 100.0% (99.7%-100.0%) | 100.0% | 5 |
| alert-first | HDDM_A_default | 5.6% (4.2%-7.4%) | 22.5% | 81.5% (79.2%-83.6%) | 95.2% | 7 |
| alert-first | HDDM_A_tuned | 17.1% (14.7%-19.9%) | 67.5% | 91.8% (90.1%-93.3%) | 99.5% | 7 |
| alert-first | HDDM_W_default | 0.0% (0.0%-0.5%) | 0.0% | 37.8% (35.1%-40.5%) | 50.0% | 7 |
| alert-first | HDDM_W_tuned | 0.0% (0.0%-0.5%) | 0.0% | 50.3% (47.5%-53.2%) | 50.5% | 5 |
| alert-first | PageHinkley_default | 25.0% (22.1%-28.1%) | 100.0% | 100.0% (99.7%-100.0%) | 100.0% | 6 |
| alert-first | PageHinkley_tuned | 25.0% (22.1%-28.1%) | 100.0% | 100.0% (99.7%-100.0%) | 100.0% | 6 |
| no labels | CBPE | 25.0% (22.1%-28.1%) | 100.0% | 100.0% (99.7%-100.0%) | 100.0% | 1 |
| no labels | ATC | 6.5% (5.0%-8.4%) | 0.0% | 83.3% (81.1%-85.3%) | 50.0% | 1 |
| no labels | OutputKS | 100.0% (99.5%-100.0%) | 100.0% | 9.0% (7.5%-10.8%) | 0.0% | 3 |
| random | B | 0.0% (0.0%-0.1%) | 0.0% | 100.0% (99.9%-100.0%) | 100.0% | 8 |
| random | B_ipw_ess | 0.0% (0.0%-0.1%) | 0.0% | 100.0% (99.9%-100.0%) | 100.0% | 8 |
| random | DDM_default | 88.0% (87.2%-88.7%) | 87.0% | 83.5% (82.8%-84.2%) | 50.6% | 6 |
| random | DDM_tuned | 74.2% (73.1%-75.2%) | 74.0% | 40.0% (39.1%-41.0%) | 31.1% | 14 |
| random | EDDM_default | 97.9% (97.6%-98.2%) | 96.8% | 95.3% (94.9%-95.7%) | 85.8% | 5 |
| random | EDDM_tuned | 2.5% (2.1%-2.8%) | 2.2% | 36.0% (35.1%-36.9%) | 31.2% | 16 |
| random | ADWIN_default | 22.9% (21.9%-23.9%) | 84.8% | 83.3% (82.6%-84.0%) | 50.0% | 5 |
| random | ADWIN_tuned | 33.4% (32.3%-34.5%) | 97.3% | 83.6% (82.9%-84.3%) | 50.9% | 5 |
| random | HDDM_A_default | 0.0% (0.0%-0.1%) | 0.0% | 83.3% (82.6%-84.0%) | 50.0% | 8 |
| random | HDDM_A_tuned | 1.3% (1.1%-1.6%) | 1.0% | 83.4% (82.7%-84.1%) | 50.2% | 7 |
| random | HDDM_W_default | 0.0% (0.0%-0.1%) | 0.0% | 0.0% (0.0%-0.0%) | 0.0% | – |
| random | HDDM_W_tuned | 0.0% (0.0%-0.1%) | 0.0% | 25.2% (24.4%-26.1%) | 33.3% | 13 |
| random | PageHinkley_default | 9.4% (8.8%-10.1%) | 35.5% | 83.3% (82.6%-84.0%) | 50.0% | 6 |
| random | PageHinkley_tuned | 12.2% (11.5%-13.0%) | 45.8% | 83.4% (82.6%-84.1%) | 50.1% | 5 |
