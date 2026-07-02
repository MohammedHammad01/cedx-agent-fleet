PY ?= python

.PHONY: help up demo verify trace replay eval test \
        probe-approval probe-agent-failure probe-budget probe-idempotency probe-append-only \
        probe-all seed-pdf

help:
	@echo "CEDX Tiny Agent Fleet — targets:"
	@echo "  make up                     docker compose up (build + run)"
	@echo "  make demo                   run the full pipeline once"
	@echo "  make verify                 validate out/audit.json against the schema"
	@echo "  make eval                   demo + verify (grader entrypoint)"
	@echo "  make trace RUN=<id>         reconstruct a run's history"
	@echo "  make trace RECORD=<id>      reconstruct a record's history"
	@echo "  make replay                 run, then re-run in replay mode; prove identity"
	@echo "  make test                   run the test suite"
	@echo "  make probe-all              run every control probe"

up:
	docker compose up --build

demo:
	$(PY) -m app.cli demo

verify:
	$(PY) -m app.cli verify

eval:
	$(PY) -m app.cli eval

trace:
	$(PY) -m app.cli trace $(if $(RUN),--run $(RUN),) $(if $(RECORD),--record $(RECORD),)

replay:
	$(PY) -m app.cli replay

test:
	$(PY) -m pytest -q

seed-pdf:
	$(PY) seed/make_pdf.py

probe-approval:
	$(PY) -m app.cli probe-approval

probe-agent-failure:
	$(PY) -m app.cli probe-agent-failure

probe-budget:
	$(PY) -m app.cli probe-budget

probe-idempotency:
	$(PY) -m app.cli probe-idempotency

probe-append-only:
	$(PY) -m app.cli probe-append-only

probe-all: probe-approval probe-agent-failure probe-budget probe-idempotency probe-append-only
	@echo "all probes complete"
