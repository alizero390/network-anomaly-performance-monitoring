# Claims of Paper 1 (JNSM submission, tag `v1.0-jnsm`)

"Monitoring intrusion detectors with the labels analysts actually produce: a provable
false-alarm bound under delayed, partial and alert-first labels", submitted to the Journal
of Network and Systems Management on 7 December 2026. This page lists what the paper
claims, with its numbers and where each number comes from, so that later papers add only
new contributions. Numbers are copied from the manuscript; folders are under `results/`.
(`results/paper1_status_and_claims.xlsx` describes the November version and is superseded.)

## What Paper 1 claims

| # | Claim | Numbers in the paper | Section | Results |
|---|---|---|---|---|
| C1 | Window F1 and MCC raise false degradation alarms when only the attack share changes; calibrated F1 does not, and balanced accuracy hides false-positive bursts. | At 1% attacks, 100% of streams alarmed with F1 and MCC for every UNSW-NB15 detector; main detector F1 0.973 to about 0.77. January UNSW-NB15: false-positive rate under 1% to 4-9% while balanced accuracy moved about 0.02. | 3.2, 5.1 | `attack_share/`, `runs/` |
| C2 | Monitoring the error rate cannot separate harmful from harmless changes, and alert-first labels compress the observed miss rate and inflate the observed false-positive rate. | Propositions 1-3; main detector: recall 0.968 to 0.876 leaves the error rate at or below its reference whenever the attack share falls from 19.8% to 4.4% or less. Error-stream drift detectors detected at most 3.5% of X1 rare streams. | 3.3, 5.3 | `baselines/` |
| C3 | AV_ipw: the probability of any false alarm over a fixed horizon is at most a chosen level (5%) when every record's labelling probability is known, positive and independent of its true label. | Proposition 4 (proof). | 3.4 | - |
| C4 | Under random and alert-first labels the weighted monitors avoid false alarms; unweighted monitoring does not. | AV_ipw: 0 false alarms on 7,200 stable or harmless streams (95% interval 0.0-0.05%), 99.0% detection under random labels. Alert-first (pa=0.9, pn=0.1, d=5): AV_ipw and B_ipw_ess 0 of 800, detection 90.3% and 99.9%; B without weights 98.5%, PR-per-class 92.5% false alarms. | 5.2 | `av_monitor/`, `pr_baseline/`, `significance/` |
| C5 | On real traffic AV_ipw raised no false alarm and detected every real degradation. | No false alarm on 8,000 controlled harmless streams or in about 3,000 real-traffic runs (UNSW-NB15, CIC-IDS-2017 Friday, LUFlow 164 days, Kyoto 2011-2015); both CIC-IDS-2017 events and the Kyoto event detected in every run. | 5.4 | `luflow/`, `kyoto/`, `baselines/` |
| C6 | Pure top-k triage breaks every monitor; a small random audit restores AV_ipw. | 1% audit (about 40 records a window): 0 false alarms and 75-100% detection; 2.5%: all harmful changes detected. | 5.6 | `triage/` |
| C7 | B_ipw_ess complements AV_ipw when few labelled attacks carry the harm. | Rare hard-attack streams: AV_ipw 42% (alert-first) and 82% (20% random), B_ipw_ess 99% and 100%. | 3.5, 5.5 | `av_monitor/`, `ablation/` |
| C8 | Retraining on the labels a team produces does not make monitoring unnecessary. | Kyoto, nine retrains: harmful months 2014-2015 fell from 100% to 49-50% with 20% random labels, stayed 99-100% with alert-first labels; AV_ipw no false alarm in 60 runs. | 5.7 | `retraining/` |

Robustness also reported (Section 5.7): 1-10% wrong labels (B kept at most 0.2% false
alarms at 1% errors except on H1, alarmed on every stream at 5% or more), an unannounced
halving of the audit rate (0% false alarms with stale weights), windows of 2,500 and
10,000 records, the multilayer perceptron, and an ablation of B_ipw_ess. A doubly robust
variant (AV_dr, `av_dr/`) is reported as indicative only: alert-first detection 44.5% to
52.5% on fresh streams (p=0.0004), no gain on Kyoto.

## What Paper 1 does not claim (open for later papers)

- **Unknown labelling probabilities.** The bound needs each probability to be known. Only fixed misspecified rates and one unannounced halving were tested; no probability is estimated from data. (Paper 2.)
- **Wrong labels.** The bound and B_ipw_ess assume correct labels; no correction for label errors is proposed.
- **Operational labels.** All labels are simulated; no real security-centre labels were used.
- **Other detector families and traffic.** Random forest, gradient boosting and, on UNSW-NB15, a multilayer perceptron; no autoencoder, sequence model or unsupervised detector; no backbone traffic such as MAWILab.
- **Reference after a model update.** After retraining, the reference is estimated from partial labels without a confidence bound.
- **Small changes with few labels.** AV_ipw's time-uniform bound makes it slow there (C7); no faster method with the same guarantee is proposed.
