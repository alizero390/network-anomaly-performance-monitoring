# Baselines against Strategy B: February validation (D25: detectors on per-class error streams)

Stable and harmless streams: S0, H1-H3. Harmful: X1, X2 with rare and gradual variants. Random labels: nine conditions pooled. 95% Wilson intervals.

| Labels | Method | False alarms (stable + harmless) | H1 (fewer attacks) | Harmful detected | Rare attacks detected | Median delay |
|---|---|---|---:|---|---:|---:|
| alert-first | B | 100.0% (99.5%-100.0%) | 100.0% | 7.6% (6.2%-9.2%) | 5.5% | 6 |
| alert-first | B_ipw_ess | 0.1% (0.0%-0.7%) | 0.5% | 99.9% (99.5%-100.0%) | 99.8% | 8 |
| alert-first | DDM_default | 97.8% (96.5%-98.6%) | 95.5% | 99.8% (99.4%-100.0%) | 99.5% | 5 |
| alert-first | DDM_tuned | 93.1% (91.2%-94.7%) | 92.5% | 54.7% (51.8%-57.5%) | 41.0% | 13 |
| alert-first | EDDM_default | 99.9% (99.3%-100.0%) | 99.5% | 100.0% (99.7%-100.0%) | 100.0% | 5 |
| alert-first | EDDM_tuned | 11.0% (9.0%-13.4%) | 11.0% | 78.3% (75.9%-80.6%) | 53.2% | 11 |
| alert-first | ADWIN_default | 0.1% (0.0%-0.7%) | 0.5% | 100.0% (99.7%-100.0%) | 100.0% | 5 |
| alert-first | ADWIN_tuned | 2.4% (1.5%-3.7%) | 3.5% | 100.0% (99.7%-100.0%) | 100.0% | 5 |
| alert-first | HDDM_A_default | 0.2% (0.1%-0.9%) | 0.0% | 81.6% (79.3%-83.7%) | 50.2% | 6 |
| alert-first | HDDM_A_tuned | 3.4% (2.3%-4.9%) | 3.0% | 83.5% (81.3%-85.5%) | 50.7% | 6 |
| alert-first | HDDM_W_default | 0.0% (0.0%-0.5%) | 0.0% | 50.0% (47.2%-52.8%) | 50.0% | 5 |
| alert-first | HDDM_W_tuned | 0.6% (0.3%-1.5%) | 0.5% | 50.1% (47.3%-52.9%) | 50.0% | 5 |
| alert-first | PageHinkley_default | 0.4% (0.1%-1.1%) | 1.5% | 83.5% (81.3%-85.5%) | 50.5% | 6 |
| alert-first | PageHinkley_tuned | 0.4% (0.1%-1.1%) | 1.5% | 83.5% (81.3%-85.5%) | 50.5% | 6 |
| no labels | CBPE | 25.0% (22.1%-28.1%) | 100.0% | 100.0% (99.7%-100.0%) | 100.0% | 1 |
| no labels | ATC | 36.2% (33.0%-39.6%) | 2.0% | 83.2% (81.0%-85.3%) | 50.2% | 1 |
| no labels | OutputKS | 55.5% (52.0%-58.9%) | 100.0% | 99.8% (99.4%-100.0%) | 99.8% | 1 |
| random | B | 0.0% (0.0%-0.1%) | 0.0% | 100.0% (100.0%-100.0%) | 100.0% | 8 |
| random | B_ipw_ess | 0.0% (0.0%-0.1%) | 0.0% | 100.0% (100.0%-100.0%) | 100.0% | 8 |
| random | DDM_default | 97.9% (97.6%-98.2%) | 96.7% | 99.1% (98.9%-99.2%) | 97.5% | 6 |
| random | DDM_tuned | 89.9% (89.2%-90.6%) | 87.5% | 63.8% (62.9%-64.7%) | 49.1% | 12 |
| random | EDDM_default | 100.0% (99.9%-100.0%) | 99.8% | 100.0% (100.0%-100.0%) | 100.0% | 5 |
| random | EDDM_tuned | 2.7% (2.3%-3.1%) | 2.3% | 59.3% (58.4%-60.2%) | 50.5% | 15 |
| random | ADWIN_default | 4.4% (4.0%-4.9%) | 0.0% | 100.0% (100.0%-100.0%) | 100.0% | 5 |
| random | ADWIN_tuned | 9.2% (8.5%-9.9%) | 2.0% | 100.0% (100.0%-100.0%) | 100.0% | 5 |
| random | HDDM_A_default | 0.0% (0.0%-0.1%) | 0.0% | 100.0% (100.0%-100.0%) | 100.0% | 6 |
| random | HDDM_A_tuned | 3.1% (2.7%-3.5%) | 3.3% | 100.0% (99.9%-100.0%) | 100.0% | 6 |
| random | HDDM_W_default | 0.0% (0.0%-0.1%) | 0.0% | 43.7% (42.8%-44.7%) | 32.9% | 11 |
| random | HDDM_W_tuned | 4.6% (4.2%-5.1%) | 4.0% | 93.4% (92.9%-93.8%) | 96.7% | 9 |
| random | PageHinkley_default | 8.0% (7.4%-8.6%) | 0.0% | 100.0% (100.0%-100.0%) | 100.0% | 6 |
| random | PageHinkley_tuned | 8.4% (7.8%-9.1%) | 0.0% | 100.0% (100.0%-100.0%) | 100.0% | 6 |
