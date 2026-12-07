# Findings: capacity-limited triage (D30)

Run 2026-12-07 (`scripts/run_triage.py`), February validation grid (check), then the test
grid once: 10 scenarios x 200 streams, the streams of D24/D28/D29. In every window of
5,000 records the team labels the 1,000 highest-scored records; every other record is
audited at random with probability epsilon; labels are released 5 windows later. Nothing
is tuned (B from `configs/strategies.toml`; PR_per_class and AV_ipw thresholds from
`configs/pr_baseline.toml`).

## Test results (`test/summary.csv`)

Stable and harmless scenarios: share of streams with any alarm. Harmful scenarios:
detected share / median delay in windows. "–" = not applicable (AV_ipw needs epsilon > 0).

| Audit epsilon | Monitor | S0 | H1 | H2 | H3 | X1 | X1 gradual | X1 rare | X2 | X2 gradual | X2 rare |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 (pure top-K) | B = B_ipw_ess | 0% | 26.5% | 0% | 0% | 0% | 0% | 100% / 6 | 0% | 0% | 100% / 6 |
| 0 | PR_per_class | 100% | 100% | 100% | 100% | (alarms before the change in 100%) |||||| 
| 0 | AV_ipw | – | – | – | – | – | – | – | – | – | – |
| 1% | B | 0% | 17% | 0% | 0% | 44% / 19 | 15% / 24 | 100% / 6 | 0% | 0% | 100% / 6 |
| 1% | B_ipw_ess | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% |
| 1% | **AV_ipw** | **0%** | **0%** | **0%** | **0%** | 100% / 8 | 100% / 16 | 75% / 23 | 96% / 15 | 75% / 19 | 100% / 5 |
| 2.5% | B | 100% | 100% | 100% | 100% | (alarms before the change in 100%) ||||||
| 2.5% | B_ipw_ess | 0% | 0% | 0% | 0% | 81% / 19 | 66% / 19 | 100% / 12 | 82% / 19 | 62% / 19 | 100% / 12 |
| 2.5% | **AV_ipw** | **0%** | **0%** | **0%** | **0%** | 100% / 6 | 100% / 14 | 100% / 13 | 100% / 9 | 100% / 16 | 100% / 5 |
| 5% | B | 100% | 100% | 100% | 100% | (alarms before the change in 100%) ||||||
| 5% | B_ipw_ess | 0% | 0% | 0% | 0% | 100% / 11 | 100% / 14 | 100% / 9 | 100% / 11 | 100% / 14 | 100% / 9 |
| 5% | **AV_ipw** | **0%** | **0%** | **0%** | **0%** | 100% / 6 | 100% / 14 | 100% / 10 | 100% / 7 | 100% / 14 | 100% / 5 |

PR_per_class alarmed on 100% of streams in every condition; on harmful streams its alarms
come before the change, so its "detection" is not informative. 0 of 200 streams has a 95%
Wilson upper bound of 1.9%.

## What we learn

1. **Pure top-K triage defeats every monitor, as expected from positivity.** Without a
   random audit, missed attacks score low and are never labelled: B (weighted or not)
   misses the hard-attack and false-positive changes (0%) and false-alarms on H1 (26.5%);
   the unweighted sequential test alarms on every stream. No weighting can repair this,
   because some records have zero chance of a label.
2. **A small random audit restores the guarantee.** With an audit of 1% of the
   non-triaged records (about 40 records per window), AV_ipw raised no false alarm and
   detected 75-100% of harmful changes; from 2.5% it detected all of them. B_ipw_ess
   needs more audit: nothing at 1% (its evidence rule never sees enough effective
   labels), 62-100% at 2.5%, 100% at 5%.
3. **The unweighted monitors get worse, not better, with more audit.** At 2.5% and 5%
   unweighted B alarms on every stream (the cause was not analysed; a likely one is that
   unweighted audited records, mostly low-scored, mix two labelling rates into one
   estimate that no longer matches the reference). Labels must be used with their weights.
4. **Design rule for security teams:** keep a random audit of at least 1% of the
   non-triaged traffic (2.5% for the fixed-evidence monitor), record each record's
   labelling probability, and weight by it. This is a concrete, cheap change to triage.
