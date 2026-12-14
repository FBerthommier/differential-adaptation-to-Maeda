#!/usr/bin/env bash
# run_all.sh — Re-runs the full reproducibility chain of this repository.
# Total duration ≈ 4 minutes (01: 40 s; 02a: 75 s; 02b: 75 s; 03+04: 90 s).
# Outputs in results_kappa8000/ and results_kappa25154/ (created here).
set -euo pipefail
cd "$(dirname "$0")/.."
echo "── differential-adaptation-to-Maeda: full chain ──"
python3 scripts/01_kappa_recalibration_human.py
python3 scripts/02a_simulations_kappa8000.py
python3 scripts/02b_simulations_kappa25154.py
python3 scripts/03_before_after_comparison.py
python3 scripts/04_reproducibility_verification.py
echo "── Full chain OK — figures and JSON in results_*/ ──"
