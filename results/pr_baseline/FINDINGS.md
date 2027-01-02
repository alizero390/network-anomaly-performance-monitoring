# D28: the sequential harmful-shift test of Podkopaev and Ramdas (ICLR 2022) as a baseline

Design: `RESEARCH_DECISIONS.md` D28 (approved 2026-12-07 before any D28 code). The test was implemented as published (`nadmon.sequential_risk`):

- a level-δ/2 upper confidence bound on the reference risk, computed from the labelled reference partition;
- a time-uniform lower confidence sequence on the risk of the labelled monitored records (predictably-mixed empirical Bernstein; Waudby-Smith and Ramdas, 2024);
- an alarm when the lower bound exceeds the upper bound plus a tolerance, at δ = 0.05;
- a new test started at every window, with all tests restarted after an alarm.

It was run in two forms:

- **PR_error:** on the 0-1 loss.
- **PR_per_class:** on the miss rate and the false-positive rate, each at δ/2.

Nothing was tuned. The tolerances are the risk changes that lower calibrated F1 by 0.05 (`configs/pr_baseline.toml`). Labels, streams and release times are those of B; alert-first labels are used unweighted.

Run history: the validation grid, then a single test grid, then a single real-traffic run (`real.json`). The real-traffic run was interrupted twice by restarts of the computing environment before it finished. One restart came after the script was changed to save per-draw results in the format of `run_baselines_cic.py` (`draws.csv.gz`, plus `table.csv` with the share of draws with a false alarm). No real-traffic result had been written as final before then.

## Controlled test streams (February test, 200 streams per scenario; `test/`)

| Labels | Method | False alarms (stable + harmless) | H1 | Harmful detected | Rare | Median delay |
|---|---|--:|--:|--:|--:|--:|
| random | PR_error | 0.0% | 0.0% | 83.3% | 50.0% | 8 |
| random | PR_per_class | 0.0% (0.0-0.05%) | 0.0% | 98.8% | 96.5% | 9 |
| random | *monitor B (D24)* | 0.0% | 0.0% | 100% | 100% | 8 |
| alert-first | PR_error | 9.1% | 36.5% | 75.7% | 98.2% | 6 |
| alert-first | PR_per_class | 92.5% | 94.0% | 87.2% | 90.5% | 5 |
| alert-first | *monitor B_ipw_ess (D24)* | 0.0% | 0.0% | 99.9% | 99.8% | 8 |

PR_per_class missed only the hard-attack rare streams with 20% labels (21% of those streams). PR_error missed every hard-attack rare stream (Proposition 2).

## Real traffic (`natural.csv`, `cic2_*`, `luflow_*`; 50 label draws per condition)

**UNSW-NB15 test windows** (degraded period: windows 43-57; nine random-label conditions):

- PR_error raised **no alarm** and missed the real degradation, in which the attack share fell to about 6.5% while recall fell (Proposition 1).
- PR_per_class raised 21 alarms inside the period and 3 outside. The 3 outside were all at window 2, with complete labels.
- With alert-first labels, PR_error raised 7 alarms (1 outside) and PR_per_class 9 alarms (3 outside).

**CIC-IDS-2017 Friday:**

| Detector | Method | Random labels: events detected / draws with a false alarm | Alert-first labels: events detected / draws with a false alarm |
|---|---|---|---|
| Random forest (2 events) | PR_error | 100% / 0% | 100% / 0% |
| Random forest (2 events) | PR_per_class | 100% / 0% | 100% / 0% |
| Random forest (2 events) | *B / B_ipw_ess* | 82% / 0% | 1% / 0% |
| Gradient boosting (no event) | PR_error | – / 100% (20.2 per run) | – / 0% |
| Gradient boosting (no event) | PR_per_class | – / 0% | – / 0% |

**LUFlow test period** (164 days, no harmful event), mean false alarms per run:

| Detector | Method | Random labels | Alert-first labels |
|---|---|--:|--:|
| Random forest | PR_error | 8.1 | 31.3 |
| Random forest | PR_per_class | 0 | 39.6 |
| Gradient boosting | PR_error | 0 | 11.5 |
| Gradient boosting | PR_per_class | 0 | 17.4 |
| Both | *B_ipw_ess (D27)* | 0 | 0 |

## What we learn

1. **Under random labels, PR_per_class is as clean as the monitor.** It had no false alarm on controlled streams, on CIC-IDS-2017 or on LUFlow, and its detection was close to the monitor's (98.8% against 100% on controlled streams). It is also the better detector of large real changes when labels are few. On CIC-IDS-2017 Friday it detected both events of the random forest in every draw, while the monitor detected 82%: its confidence sequence adapts to the size of the change, whereas the monitor's evidence rule requires a fixed number of labelled attacks derived from the margin (341 for this detector).
2. **Under alert-first labels it fails wherever the detector has false positives.** It false-alarmed on 92.5% of controlled stable and harmless streams, and 17-40 times per six-month LUFlow run. The unweighted false-positive rate of the labelled normal records is inflated by the alerts among them (Proposition 3). On CIC-IDS-2017 Friday, where both detectors raise almost no false positives, it did not false-alarm and it detected both events. There the monitor stayed nearly silent (1%), because with a 10% audit rate the labelled attacks never reached 341 effective records.
3. **PR_error fails in both directions, as Propositions 1 and 2 predict.** It missed the real UNSW-NB15 degradation and every controlled hard-attack rare change. It false-alarmed when the attack share fell on a detector whose false-positive rate exceeds its miss rate (LUFlow random forest, 8 per run; CIC gradient boosting, 20 per run).
4. **No method dominated.** The corrected monitor is the only one tested that raised no false alarm in any setting: controlled, UNSW-NB15, CIC-IDS-2017 and LUFlow, under random and alert-first labels. Its fixed evidence rule costs detection when a change is extreme and labels are scarce. A time-uniform version of the weighted evidence rule is the natural next step. Success criterion of D28: PR_per_class did not match B_ipw_ess in every label condition (it fails under alert-first labels), so the claim narrows to the alert-first correction and the evidence rules, as stated in the decision.
