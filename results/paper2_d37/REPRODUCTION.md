# D37: reproduction of the LUFlow detectors

Paper 1's LUFlow models and prediction files were not kept. Under the D37 amendment they were rebuilt on 30 December 2026 in Claude's workspace, which holds the LUFlow clone (github.com/ruzzzzz/LUFlow, commit db7847140f3ca4d6468ce3045b5b62abc92df980). Everything ran with the pinned package versions of `requirements.txt` (scikit-learn 1.8.0, numpy 2.4.6, pandas 3.0.6, scipy 1.17.1, Python 3.13.18), the versions Paper 1 used.

| Step | Command | Result against Paper 1's committed files |
|---|---|---|
| Daily windows | `scripts/prepare_luflow.py` | `results/luflow/days.csv` and `cleaning.csv` identical; `prepare.json` differs only in time, commit and version stamps |
| Detectors | `scripts/train_luflow.py --model rf` and `--model hgb` | `validation_window_metrics.csv` identical for both; `summary.json` differs only in time, commit and platform stamps |
| Reference | `scripts/run_luflow.py --partition validation` | `configs/luflow.toml` rewritten with no difference |

Both LUFlow detectors therefore reproduce Paper 1 exactly and are used in D37. The D37 check (`run_paper2_real.py --check --streams luflow_rf luflow_hgb`) found 164 test windows, 31 history windows and 0 harmful events for each detector, as in Paper 1.

The full LUFlow run takes about 6.5 minutes per draw per stream on the workspace's 2 cores, so it runs on Ali's computer. It uses these prediction files, made by the reproduced detectors (not committed; SHA-256):

| File | SHA-256 |
|---|---|
| `results/luflow/rf/validation_predictions.csv` | 78b0c9c6e52fcee2d4f8d6ad59c4bc85cb3a61db9f8333f836cd835b3730e7df |
| `results/luflow/hgb/validation_predictions.csv` | eeaf07309f6b6d937c1190fe277d0660bb785a0118f4d086ffd103bb76b8dd4d |
| `results/luflow/rf/test_predictions.csv.gz` | 6a6bd8a03cc62e44935f24e15ecd71b98772649674a6b040eeefa47390038035 |
| `results/luflow/hgb/test_predictions.csv.gz` | d801111260d6e7c75d19d636e1e5438ea9869898e104f7eba977c693e95f9a6e |

## Kyoto 2006+

Rebuilt on 30 December 2026 on Ali's computer, which holds the Kyoto data, with `run_kyoto.py prepare`, `train --model rf`, `train --model hgb` and `validation`:

- *Windows.* `prepare` found 1,666,360 training records (attack share 0.430), 12 validation windows and 60 test windows, with no month missing.
- *Reference.* `validation` printed the committed reference values exactly: rf with pi0 0.4837, recall 0.9795, n_min 44, calibrated F1 0.9656, thresholds 0.1166 / 0.1562; hgb with recall 0.9866, n_min 29, F1 0.9687, thresholds 0.1102 / 0.1572.
- *The rewritten config.* `git diff --ignore-cr-at-eol configs/kyoto.toml` showed no difference. The file differed only in Windows line endings and was restored from git.

Both Kyoto detectors therefore reproduce Paper 1 exactly. The D37 check then found the events of Paper 1 on all six streams.
