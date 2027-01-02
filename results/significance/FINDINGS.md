# Findings: paired significance on the controlled test grid (D31 b)

Analysis of recorded test results only (`scripts/run_significance.py`; no new use of test
data): D24 (`results/baselines`), D25 (`results/baselines_per_class`, prefix pc_), D28
(`results/pr_baseline`) and D29 (`results/av_monitor`). All ran on the same streams and,
at delay 0 and under alert-first labels, on the same label draws, so each comparison is
paired: 1,200 harmful streams (detected or not) and 800 stable or harmless streams (any
false alarm or not) per condition. Exact McNemar tests, Holm-corrected within each family
of 28 comparisons. Full table: `mcnemar.csv`; one line per family: `summary.md`.

## Main comparisons (Holm-adjusted p)

| Condition | Comparison | False alarms (streams) | Detected (streams) |
|---|---|---|---|
| alert-first | B_ipw_ess vs B (unweighted) | 0 vs 788 of 800, p < 1e-6 | 1,199 vs 717 of 1,200, p < 1e-6 |
| alert-first | B_ipw_ess vs PR_per_class (D28) | 0 vs 740, p < 1e-6 | 1,199 vs 1,047, p < 1e-6 |
| alert-first | AV_ipw vs PR_per_class | 0 vs 740, p < 1e-6 | 1,084 vs 1,047, p = 0.03 |
| alert-first | B_ipw_ess vs AV_ipw | 0 vs 0 | 1,199 vs 1,084, p < 1e-6 |
| random 20% | B_ipw_ess vs AV_ipw | 0 vs 0 | 1,200 vs 1,164, p < 1e-6 |
| random 20% | AV_ipw vs PR_per_class | 0 vs 0 | 1,164 vs 1,158, p = 0.42 |
| random 100% | B_ipw_ess vs per-class ADWIN (default) | 0 vs 91, p < 1e-6 | 1,200 vs 1,200 |

## What we learn

1. **B_ipw_ess is never significantly worse than any of the 28 other methods** on either
   outcome in any of the four paired conditions; it has significantly fewer false alarms
   than 15-18 of them and significantly higher detection than 17-19 (per condition).
2. **AV_ipw is never significantly worse on false alarms**; on detection it is
   significantly below B_ipw_ess with 20% labels and with alert-first labels (the rare
   hard-attack streams), and significantly above PR_per_class under alert-first labels.
3. **The controlled grid alone does not separate B_ipw_ess from every method.** Per-class
   ADWIN with default settings and the HDDM detectors are not significantly different
   from it on some conditions here; they are separated on real traffic (D25: per-class
   ADWIN, HDDM-A and Page-Hinkley false-alarm in every CIC-IDS-2017 draw and 10-64 times
   per LUFlow run), which is why the paper reports both.
4. Detection rates of methods that also false-alarm often are not informative on their
   own: an alarm before the change counts as a false alarm, and the run continues.
