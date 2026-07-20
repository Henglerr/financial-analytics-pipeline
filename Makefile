PYTHON ?= python3
SEED ?= 20260719

.PHONY: install lint test demo ci refresh-artifacts clean

install:
	$(PYTHON) -m pip install -r requirements.lock
	$(PYTHON) -m pip install --no-deps -e .

lint:
	$(PYTHON) -m ruff check .

test:
	install -d -m 700 build/pytest-temp
	PYTEST_DEBUG_TEMPROOT="$(CURDIR)/build/pytest-temp" $(PYTHON) -m pytest -q

demo:
	$(PYTHON) -m finance_pipeline.cli demo --seed $(SEED) --scenario clean --out build/demo

ci: lint test
	$(PYTHON) -m finance_pipeline.cli demo --seed $(SEED) --scenario clean --out build/ci
	$(PYTHON) -m finance_pipeline.cli verify --run build/ci --release artifacts

refresh-artifacts:
	$(PYTHON) -m finance_pipeline.cli demo --seed $(SEED) --scenario clean --out build/release
	$(PYTHON) -m finance_pipeline.cli promote --run build/release --release artifacts

clean:
	$(PYTHON) -m finance_pipeline.cli clean --path build
