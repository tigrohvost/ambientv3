#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="${PYTHONPATH:-}:$(pwd)/src"
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 NUMEXPR_NUM_THREADS=2 VECLIB_MAXIMUM_THREADS=2 TORCH_NUM_THREADS=2
/usr/bin/time -v python3 -m ambientgen generate --config tests/fixtures/smoke_v2.json --output-root ./var/benchmark --force
/usr/bin/time -v python3 -m ambientgen generate --config presets/demo_melodic_orbit.json --output-root ./var/benchmark --force

