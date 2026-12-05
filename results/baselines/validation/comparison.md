# Baselines against Strategy B: February validation (D24)

Stable and harmless streams: S0, H1-H3. Harmful: X1, X2 with rare and gradual variants. Random labels: nine conditions pooled. 95% Wilson intervals.

| Labels | Method | False alarms (stable + harmless) | H1 (fewer attacks) | Harmful detected | Rare attacks detected | Median delay |
|---|---|---|---:|---|---:|---:|
| alert-first | B | 100.0% (99.5%-100.0%) | 100.0% | 7.6% (6.2%-9.2%) | 5.5% | 6 |
| alert-first | B_ipw_ess | 0.1% (0.0%-0.7%) | 0.5% | 99.9% (99.5%-100.0%) | 99.8% | 8 |
| alert-first | DDM_default | 84.8% (82.1%-87.1%) | 99.0% | 96.8% (95.7%-97.7%) | 98.5% | 6 |
| alert-first | DDM_tuned | 54.9% (51.4%-58.3%) | 54.0% | 43.2% (40.4%-46.0%) | 49.8% | 11 |
| alert-first | EDDM_default | 98.5% (97.4%-99.1%) | 100.0% | 100.0% (99.7%-100.0%) | 100.0% | 5 |
| alert-first | EDDM_tuned | 6.6% (5.1%-8.6%) | 7.5% | 54.0% (51.2%-56.8%) | 52.5% | 11 |
| alert-first | ADWIN_default | 25.0% (22.1%-28.1%) | 100.0% | 100.0% (99.7%-100.0%) | 100.0% | 5 |
| alert-first | ADWIN_tuned | 26.5% (23.6%-29.7%) | 100.0% | 100.0% (99.7%-100.0%) | 100.0% | 5 |
| alert-first | HDDM_A_default | 19.1% (16.5%-22.0%) | 74.5% | 87.9% (86.0%-89.6%) | 100.0% | 7 |
| alert-first | HDDM_A_tuned | 25.4% (22.5%-28.5%) | 98.5% | 97.1% (96.0%-97.9%) | 100.0% | 7 |
| alert-first | HDDM_W_default | 0.0% (0.0%-0.5%) | 0.0% | 49.6% (46.8%-52.4%) | 50.0% | 7 |
| alert-first | HDDM_W_tuned | 0.8% (0.3%-1.6%) | 1.0% | 50.2% (47.3%-53.0%) | 50.0% | 5 |
| alert-first | PageHinkley_default | 25.1% (22.2%-28.2%) | 100.0% | 100.0% (99.7%-100.0%) | 100.0% | 6 |
| alert-first | PageHinkley_tuned | 25.1% (22.2%-28.2%) | 100.0% | 100.0% (99.7%-100.0%) | 100.0% | 6 |
| no labels | CBPE | 25.0% (22.1%-28.1%) | 100.0% | 100.0% (99.7%-100.0%) | 100.0% | 1 |
| no labels | ATC | 36.2% (33.0%-39.6%) | 2.0% | 83.2% (81.0%-85.3%) | 50.2% | 1 |
| no labels | OutputKS | 55.5% (52.0%-58.9%) | 100.0% | 99.8% (99.4%-100.0%) | 99.8% | 1 |
| random | B | 0.0% (0.0%-0.1%) | 0.0% | 100.0% (100.0%-100.0%) | 100.0% | 8 |
| random | B_ipw_ess | 0.0% (0.0%-0.1%) | 0.0% | 100.0% (100.0%-100.0%) | 100.0% | 8 |
| random | DDM_default | 87.2% (86.4%-87.9%) | 85.8% | 83.4% (82.7%-84.1%) | 50.2% | 6 |
| random | DDM_tuned | 70.8% (69.7%-71.8%) | 68.8% | 42.1% (41.1%-43.0%) | 32.1% | 13.5 |
| random | EDDM_default | 97.6% (97.2%-98.0%) | 97.0% | 94.4% (94.0%-94.8%) | 83.2% | 5 |
| random | EDDM_tuned | 3.0% (2.6%-3.4%) | 2.3% | 34.9% (34.0%-35.8%) | 30.8% | 16 |
| random | ADWIN_default | 24.1% (23.1%-25.1%) | 90.2% | 83.4% (82.7%-84.1%) | 50.2% | 5 |
| random | ADWIN_tuned | 33.0% (31.9%-34.1%) | 98.8% | 83.9% (83.2%-84.6%) | 51.8% | 5 |
| random | HDDM_A_default | 0.1% (0.0%-0.2%) | 0.3% | 83.3% (82.6%-84.0%) | 50.0% | 8 |
| random | HDDM_A_tuned | 1.8% (1.5%-2.2%) | 2.2% | 83.4% (82.6%-84.1%) | 50.1% | 6 |
| random | HDDM_W_default | 0.0% (0.0%-0.1%) | 0.0% | 0.0% (0.0%-0.0%) | 0.0% | – |
| random | HDDM_W_tuned | 0.1% (0.0%-0.2%) | 0.0% | 41.3% (40.4%-42.2%) | 46.2% | 12 |
| random | PageHinkley_default | 13.5% (12.7%-14.3%) | 50.0% | 83.4% (82.7%-84.1%) | 50.2% | 5 |
| random | PageHinkley_tuned | 18.3% (17.5%-19.2%) | 66.0% | 83.4% (82.7%-84.1%) | 50.3% | 5 |
