# Findings: ablation of B_ipw_ess (D31 a)

Run 2026-12-07 (`scripts/run_d31.py grid --set ablation`), February validation (check),
then the test grid once: 10 scenarios x 200 streams x 10 label conditions, the D24 streams
and label draws. B_ipw_ess here reproduces the recorded D24 B_ipw_ess exactly (20,000
validation stream results identical). Each version removes one component.

Pooled over conditions (`test/stream_results.csv.gz`): share of stable and harmless
streams with any alarm (7,200 random-label and 800 alert-first streams), share of harmful
streams detected, median delay in windows.

| Version | False alarms, random | False alarms, alert-first | Detected | Median delay |
|---|---|---|---|---|
| B_ipw_ess (full) | 0 / 7,200 | 0 / 800 | 99.99% / 99.9% | 8 |
| plain F1 instead of calibrated F1 | **1,800 / 7,200 (25%)** | **200 / 800 (25%)** | 100% | 8 |
| alarm after one degraded cohort (k = 1) | 0 / 7,200 | **30 / 800 (3.8%)** | 100% | 6 |
| no evidence rule (n_min = m_min = 1, no pooling) | **7 / 7,200 (0.1%)** | **3 / 800 (0.4%)** | 100% | 6 |
| no Kish ESS (eligibility on raw counts, = B_ipw) | 0 / 7,200 | 1 / 800 (0.1%) | 100% | 8 |
| no insufficient-evidence outcome | 0 / 7,200 | 0 / 800 | 100% | 8 |

(Detected: random / alert-first for the full monitor; the other versions detect 99.9-100%
under both.) Every false alarm of the plain-F1 version is on H1 (fewer attacks): all 200
H1 streams in every condition, as Section 5.1 of the paper predicts. The false alarms of
k = 1, no evidence rule and no ESS are also on H1.

## What we learn

1. **Calibrated F1 is the component that matters most.** Without it every harmless fall
   in attack share is an alarm.
2. **k = 2 and the evidence rule buy their false-alarm control with two windows of
   delay.** Removing either speeds detection by about two windows (median 8 to 6) and
   brings false alarms, mostly under alert-first labels where weighted cohorts are noisy
   (k = 1: 3.8%).
3. **Kish ESS adds little on this grid** (one alert-first false alarm without it); its
   role is the minimum audit rate (Chapter 8, D30: B_ipw_ess at 1% audit stays silent
   rather than judging on 40 heavily weighted records).
4. **The insufficient-evidence outcome changes no alarm here.** With pooling up to five
   windows, ineligible pools are rare in this grid, and judging them anyway did not flip
   a verdict. Its value is reporting (it tells the operator the state is unknown), not
   false-alarm control; the paper says so and does not claim it improves the rates.
