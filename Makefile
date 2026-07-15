PYTHON ?= python3
export PYTHONPATH := $(CURDIR)/src:$(PYTHONPATH)
export OMP_NUM_THREADS := 2
export MKL_NUM_THREADS := 2
export OPENBLAS_NUM_THREADS := 2
export NUMEXPR_NUM_THREADS := 2
export VECLIB_MAXIMUM_THREADS := 2
export TORCH_NUM_THREADS := 2

.PHONY: doctor validate test smoke demo benchmark

doctor:
	$(PYTHON) -m ambientgen doctor --output-root ./var

validate:
	$(PYTHON) -m ambientgen validate --config presets/demo_melodic_orbit.json
	$(PYTHON) -m ambientgen validate --config presets/demo_organic_cloud.json
	$(PYTHON) -m ambientgen validate --config presets/demo_two_waves_signal.json

test:
	$(PYTHON) -m pytest -q -m "not integration"

smoke:
	bash scripts/smoke.sh

demo:
	$(PYTHON) scripts/render_demo.py

benchmark:
	bash scripts/benchmark.sh

