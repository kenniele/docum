PYTHON ?= python3
VENV = .venv/bin
PY = $(VENV)/python
export GOCACHE := $(CURDIR)/dist/cache/go
export GOTOOLCHAIN := local
export GOPROXY := off
export GOWORK := off

.PHONY: setup demo check test site serve print release public diagrams browser portable

setup:
	$(PYTHON) -m venv .venv
	$(PY) -m pip install --disable-pip-version-check -r requirements.lock
	$(PY) -m pip check
	$(PY) scripts/tools_check.py

demo:
	@cd examples && go run ./cmd/demo

test:
	$(PY) -m unittest discover -s scripts -p 'test_*.py'
	cd examples && go vet ./... && go test -count=1 ./... && go test -race -count=1 ./...
	@test -z "$$(cd examples && gofmt -l .)" || { echo "Проверьте gofmt в examples"; exit 1; }

diagrams:
	$(PY) diagrams/draw.py

site: diagrams
	$(VENV)/mkdocs build --strict --clean --site-dir dist/site
	$(PY) scripts/check.py

check: test site

public: diagrams
	PUBLIC=1 $(VENV)/mkdocs build --strict --clean --site-dir dist/public
	PUBLIC=1 $(PY) scripts/check.py dist/public

serve: diagrams
	$(VENV)/mkdocs serve --dev-addr 127.0.0.1:8000

print: diagrams
	$(PY) scripts/printing.py

browser: site
	$(PY) scripts/browser.py

portable: site print
	$(PY) scripts/portable.py
	$(PY) scripts/portable_check.py

release: check public print
	$(PY) scripts/release.py
