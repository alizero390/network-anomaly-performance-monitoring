# Findings: third model family, multilayer perceptron (D31 d)

Run 2026-12-07. MLP (`nadmon.models.mlp`: two hidden layers of 64, one-hot and
standardised features, early stopping, seed 42) trained on the February training
partition with `scripts/train_model.py --session feb --model mlp`: validation recall
0.967, false-positive rate 0.95% (random forest: 0.968 and 0.54%), F1 0.964. Its reference
(n_min 70) and the D28/D29 thresholds were frozen in `configs/d31_mlp.toml` and committed
before the test run (`scripts/run_d31.py`). Controlled scenarios are rebuilt for the MLP
(its own hard and easy strata), with the D24 stream seeds.

## Controlled test grid (`test/`; 200 streams per scenario and condition)

| Monitor | False alarms, random (7,200) | False alarms, alert-first (800) | Detected, random | Detected, alert-first | Median delay |
|---|---|---|---|---|---|
| B | 0 | **800 (100%)** | 100% | – (all alarms before the change) | 8 |
| B_ipw_ess | **0** | **0** | 100% | 99.8% | 8 / 10 |
| PR_per_class | 0 | **800 (100%)** | 96.4% | – (all alarms before the change) | 10 |
| AV_ipw | **0** | **0** | 96.5% | 76.3% | 10 / 14 |

## Real February test windows (`natural.csv`, `natural.json`; one label draw per condition)

With full labels, 14 of 87 windows have calibrated F1 at least 0.05 below the MLP's
reference (2, 5, 32, 44-50, 53, 54, 56, 82), the same degraded period 44-56 as for the
random forest. B and B_ipw_ess alarmed at windows 45 and 54 (or 47 with 20% labels) in
every random condition, with three alarms next to a degraded window (3, 83). AV_ipw alarmed
at 48 and 50 with 50-100% labels and not at all with 20% labels. Under alert-first labels
B raised 5 alarms (4 outside the degraded windows), PR_per_class 30, B_ipw_ess one (48)
and AV_ipw one (50).

## What we learn

1. **The ranking of methods does not depend on the model family.** With a neural network,
   as with the random forest and gradient boosting, only the weighted monitors avoid false
   alarms under alert-first labels; unweighted B and the unweighted sequential test alarm
   on every alert-first stream.
2. **AV_ipw's weak spot is again few heavily weighted labels:** 76% detection under
   alert-first labels (B_ipw_ess 99.8%) and no alarm on the real dip with 20% labels.
   With alert-first labels it did detect the real dip (window 50) without false alarms.
