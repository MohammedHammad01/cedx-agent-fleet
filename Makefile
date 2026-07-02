# Uniform probe interface — graders invoke these identically. Exit codes matter.
PY ?= python3
SEED_DIR ?= seed

.PHONY: demo record verify trace eval replay probe-approval probe-agent-failure \
        probe-budget probe-append-only probe-idempotency probe-crash probe-all clean

# Full multi-agent pipeline, offline replay, on $(SEED_DIR).
demo:
	$(PY) -m app.cli demo

# Regenerate the committed transcripts (record mode). Run after changing agents/seed.
record:
	REPLAY_LLM=false $(PY) -m app.cli demo

# The PROVIDED grading gate. Do not modify verify_audit.py.
verify:
	$(PY) verify_audit.py --audit out/audit.json --transcripts transcripts --schema audit.schema.json

# One record's full agent decision path from the log alone.
trace:
	$(PY) -m app.cli trace --id $(ID)

# Agent eval harness: golden cases + per-agent judge.
eval:
	$(PY) -m app.cli eval

# Reconstruct one delivered output's data lineage from the log alone.
replay:
	$(PY) -m app.cli replay --id $(ID)

probe-approval:
	$(PY) -m app.cli probe-approval

probe-agent-failure:
	$(PY) -m app.cli probe-agent-failure

probe-budget:
	$(PY) -m app.cli probe-budget

probe-append-only:
	$(PY) -m app.cli probe-append-only

probe-idempotency:
	$(PY) -m app.cli probe-idempotency

probe-crash:
	$(PY) -m app.cli probe-crash

probe-all: probe-approval probe-agent-failure probe-budget probe-append-only probe-idempotency
	@echo "all probes complete"

clean:
	rm -rf out
