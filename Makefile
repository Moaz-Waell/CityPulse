# CityPulse Makefile - thin wrappers over infra/scripts/*.sh (P0-01, R10).
# No make (e.g. Windows)? Run the script directly: bash infra/scripts/<name>.sh

SHELL := bash
.DEFAULT_GOAL := help
S := infra/scripts

# Shell text, expanded when a recipe runs (never $(shell), never an argument): exports the seed
# password Compose itself would use (shell value, else .env, else empty = the public default), so a
# private one also reaches the test clients. Use it only in @-recipes. It prints nothing; stderr is
# dropped because Compose warnings can quote a part of a value that contains a dollar sign.
WITH_SEED_PASSWORD = SEED_USER_PASSWORD="$$(docker compose config --environment </dev/null 2>/dev/null | sed -n 's/^SEED_USER_PASSWORD=//p' | tr -d '\r')"; export SEED_USER_PASSWORD;

.PHONY: help keys preflight up down ps logs smoke reset demo tunnel db-dump db-restore android-ports sync-agent-docs migrate seed openapi test-integration load-qa52 e2e resilience dlq-list dlq-replay contract security load-qa51 probe-analytics require-seed-password require-local-stack e2e-web qa55 qa54-stats qa54-auto

help: ## List targets
	@grep -E '^[a-z0-9-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  %-16s %s\n", $$1, $$2}'

keys: ## Generate secrets into infra/secrets/ (keeps existing; FORCE=1 regenerates)
	bash $(S)/gen-keys.sh $(if $(FORCE),--force,)

# Every `file: ./infra/secrets/...` in compose.yaml must be a regular, non-empty file. Docker turns a
# missing one into an empty directory, and the stack then fails much later (P1-06, R5).
preflight: ## Check that every secret named in compose.yaml exists (run before up)
	@bad=0; \
	for f in $$(grep -oE 'file: *\./infra/secrets/[^ ]+' compose.yaml | sed 's|^file: *\./||'); do \
	  if [ -d "$$f" ]; then echo "preflight: $$f is a directory (created by Docker), not a secret file" >&2; bad=1; \
	  elif [ ! -f "$$f" ]; then echo "preflight: $$f is missing" >&2; bad=1; \
	  elif [ ! -s "$$f" ]; then echo "preflight: $$f is empty" >&2; bad=1; fi; \
	done; \
	if [ "$$bad" -ne 0 ]; then echo "preflight: run 'make keys' first (it also removes empty directories Docker created)" >&2; exit 1; fi; \
	echo "preflight: all secrets present"

up: preflight ## Build + start the local stack
	bash $(S)/up.sh

down: ## Stop the stack (keeps data)
	bash $(S)/down.sh

ps: ## Container status
	bash $(S)/ps.sh

logs: ## Follow logs: make logs s=civic
	bash $(S)/logs.sh $(s)

smoke: ## Health of every container, APIs, web console + headers, worker
	bash $(S)/smoke.sh

reset: ## DELETE local data (asks first), then start fresh
	bash $(S)/reset.sh

# The default is read from its one definition, so a changed default cannot slip past this check.
require-seed-password:
	@$(WITH_SEED_PASSWORD) \
	public="$$(sed -n 's/^DEFAULT_SEED_USER_PASSWORD = "\([^"]*\)".*/\1/p' backend/packages/identity/src/identity/config.py)"; \
	if [ -z "$$public" ] || [ -z "$$SEED_USER_PASSWORD" ] || [ "$$SEED_USER_PASSWORD" = "$$public" ]; then \
	  echo "refused: set a private SEED_USER_PASSWORD in .env - see DEMO_RUNBOOK.md section 5" >&2; exit 2; \
	fi

# First prerequisite of every target that sends OTPs or writes test data to a live stack.
require-local-stack:
	@sh $(S)/require-local-stack.sh

demo: require-seed-password ## Demo stack (compose.yaml + compose.demo.yaml, live providers)
	bash $(S)/demo.sh

tunnel: require-seed-password ## Start the Cloudflare Quick Tunnel (demo) and print its URL
	bash $(S)/tunnel.sh

db-dump: ## Dump both databases into infra/backups/
	bash $(S)/db-dump.sh

db-restore: ## Restore: make db-restore f=infra/backups/<ts> (or one .dump file)
	bash $(S)/db-restore.sh $(f)

android-ports: ## adb reverse 8080 + 9000 for emulator / USB phone
	bash $(S)/android-ports.sh

sync-agent-docs: ## Copy CLAUDE.md -> AGENTS.md
	bash $(S)/sync-agent-docs.sh

migrate: ## Re-run all migration jobs
	docker compose run --rm migrate-identity && docker compose run --rm migrate-emergency && docker compose run --rm migrate-civic

seed: ## Seed: civic config (insert missing rows) + identity staff/demo users (upsert by id)
	docker compose run --rm seed && docker compose run --rm seed-identity

openapi: ## Export docs/api/openapi-*.json from the services
	cd backend && uv run python scripts/export_openapi.py

test-integration: ## Cross-boundary tests (testcontainers; needs Docker)
	cd backend && uv run pytest -q -m integration tests/integration

load-qa52: require-local-stack ## QA 5.2 k6 spike + faults + 0-lost check: make load-qa52 ARGS="--duration 2m --faults 20,40,70,90"
	@$(WITH_SEED_PASSWORD) bash tests/load/run-qa52.sh $(ARGS)

# The stack must be up (make up). Evidence: docs/m3/qa/e2e/.
e2e: require-local-stack ## End-to-end flows E1-E4 through the gateway (running stack)
	@$(WITH_SEED_PASSWORD) cd backend && CP_BASE_URL="$${CP_BASE_URL:-http://localhost:8080}" uv run pytest tests/e2e -q -m e2e

# Stack up and gateway image rebuilt after the last web change. Evidence: docs/m3/qa/web-e2e/.
e2e-web: require-local-stack smoke ## Playwright E2E of the web console through the gateway (smoke first; running stack)
	@$(WITH_SEED_PASSWORD) cd frontend/web && CP_BASE_URL="$${CP_BASE_URL:-http://localhost:8080}" npm run test:e2e

# Starts with infra/scripts/reset.sh, which asks before it deletes the local data.
resilience: require-local-stack ## Fault runs F1-F4 on a fresh stack: DELETES local data (asks first), about 20 min
	@$(WITH_SEED_PASSWORD) bash tests/resilience/run_resilience.sh

dlq-list: ## Dead letters of a stream, no payload: make dlq-list s=civic.intake
	docker compose exec -T worker python -m worker.dlq_cli list $(s)

dlq-replay: ## Dead letters back to the stream: make dlq-replay s=civic.intake [id=<id>]
	docker compose exec -T worker python -m worker.dlq_cli replay $(s) $(if $(id),--id $(id),)

contract: ## SAD route table vs OpenAPI + role matrix over every route (no Docker)
	cd backend && uv run pytest tests/contract tests/security -q

# The stack must be up (make up); best right after make reset. Evidence: docs/m3/qa/qa53/.
security: require-local-stack ## QA 5.3 live checks: storage, logs, database dump, gateway errors (running stack)
	@$(WITH_SEED_PASSWORD) cd backend && CP_BASE_URL="$${CP_BASE_URL:-http://localhost:8080}" uv run pytest -c pyproject.toml --rootdir . ../tests/security/qa53_live.py -q -m live

# The stack must be up, the laptop quiet (CLAUDE.md §17). Evidence: docs/m3/qa/qa51/.
load-qa51: require-local-stack ## QA 5.1 SOS load, two consoles, verdict: make load-qa51 ARGS="--mode normal|busy"
	@$(WITH_SEED_PASSWORD) bash tests/load/run-qa51.sh $(ARGS)

probe-analytics: require-local-stack ## Latency of the three analytics endpoints, 30 requests each (running stack)
	@$(WITH_SEED_PASSWORD) uv run --project backend python tests/load/analytics_probe.py

# Right after `printf 'reset\n' | make reset && make smoke`; a person operates the console (P7-03).
# Evidence: docs/m3/qa/qa55/. --api-mode is a rehearsal of the observer, never evidence.
qa55: require-local-stack ## QA 5.5 timed config change under QA 5.2 load: make qa55 [ARGS="--api-mode"]
	@$(WITH_SEED_PASSWORD) bash tests/qa55/run_qa55.sh $(ARGS)

# Read-only SELECTs on identity_db, no login. Evidence: docs/m3/qa/qa54/.
qa54-stats: require-local-stack ## QA 5.4 sign-up statistics: make qa54-stats ARGS="--since <UTC ISO> [--until ...] [--sheet docs/m3/qa/qa54/sessions.csv]"
	@uv run --no-project python tests/qa54/kyc_stats.py $(ARGS)

# No person: the app's calls through the gateway, synthetic cards, OTP from the worker log (P7-03).
qa54-auto: require-local-stack ## QA 5.4 automated API walkthrough of sign-up (not a usability study): make qa54-auto ARGS="--count 8"
	@uv run --project backend --with pillow python tests/qa54/auto_signup.py $(ARGS)
