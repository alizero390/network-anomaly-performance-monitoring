#!/usr/bin/env bash
# Re-run every study of the paper from raw data and compare with the committed results.
#
# Run ONLY in a fresh clone (never in your working copy): with --fresh it deletes the
# committed outputs of the studies it re-runs, then recomputes them. At the end,
# `git status --short results/` lists every output that differs from the committed one.
#
#   git clone <repository> repro && cd repro
#   python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt
#   export NADMON_DATA_DIR=... NADMON_CICIDS2017_DIR=... NADMON_LUFLOW_DIR=...
#   bash scripts/reproduce_all.sh --fresh          # many hours on 2 cores
#
# The steps are the paper's studies in the order they were run (RESEARCH_DECISIONS.md
# D24-D31). Configs in configs/ are the committed, frozen ones: nothing is re-calibrated
# (validation runs use --use-frozen where the script offers it).
set -euo pipefail

if [[ "${1:-}" != "--fresh" ]]; then
  echo "Usage: bash scripts/reproduce_all.sh --fresh   (in a fresh clone only)" >&2
  exit 2
fi
if [[ -n "$(git status --porcelain -- src scripts configs)" ]]; then
  echo "Code or configs have uncommitted changes: use a fresh clone." >&2
  exit 2
fi
export PYTHONPATH=src
run() { echo; echo "=== $*"; python "$@"; }

STUDIES=(baselines baselines_per_class label_stress luflow pr_baseline av_monitor triage
         ablation window_size mlp significance)
for d in "${STUDIES[@]}"; do rm -rf "results/$d"; done
git checkout -- results/luflow/cleaning.csv results/luflow/days.csv 2>/dev/null || true

# 1. Detectors (deterministic seeds; models/ is not committed)
run scripts/baseline.py
run scripts/train_cicids2017.py --model rf --split cic2
run scripts/train_cicids2017.py --model hgb --split cic2
run scripts/prepare_luflow.py
run scripts/train_luflow.py --model rf
run scripts/train_luflow.py --model hgb
run scripts/train_model.py --session feb --model mlp

# 2. Published baselines (D24) and per-class detectors (D25)
for pc in "" "--per-class"; do
  run scripts/run_baselines.py --partition validation --use-frozen $pc
  run scripts/run_baselines.py --partition test --confirm-committed $pc
  run scripts/run_baselines_cic.py --model rf $pc
  run scripts/run_baselines_cic.py --model hgb $pc
done

# 3. Imperfect labels (D26), LUFlow (D27)
run scripts/run_label_stress.py --partition validation
run scripts/run_label_stress.py --partition test --confirm-committed
run scripts/run_luflow.py --partition test --confirm-committed

# 4. Sequential tests: Podkopaev-Ramdas (D28) and AV_ipw (D29)
for s in run_pr_baseline run_av_monitor; do
  run scripts/$s.py grid --partition validation
  run scripts/$s.py grid --partition test --confirm-committed
  run scripts/$s.py real --confirm-committed
done

# 5. Triage (D30); ablation, window size, MLP and significance (D31)
run scripts/run_triage.py --partition validation
run scripts/run_triage.py --partition test --confirm-committed
for set in ablation w2500 w10000 mlp; do
  run scripts/run_d31.py grid --set "$set" --partition validation
  run scripts/run_d31.py grid --set "$set" --partition test --confirm-committed
done
run scripts/run_d31.py mlp-natural --confirm-committed
run scripts/run_significance.py

echo
echo "=== Outputs that differ from the committed results (run.json files differ by design:"
echo "    they record the time, machine and package versions):"
git status --short results/ | grep -v 'run.json\|real.json' || echo "none"
