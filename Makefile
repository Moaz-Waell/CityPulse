# CityPulse Makefile - thin wrappers over infra/scripts/*.sh (P0-01, R10).
# No make (e.g. Windows)? Run the script directly: bash infra/scripts/<name>.sh

SHELL := bash
.DEFAULT_GOAL := help
S := infra/scripts

.PHONY: help keys preflight up down ps logs smoke reset demo tunnel db-dump db-restore android-ports sync-agent-docs migrate seed openapi test-integration load-qa52

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  %-16s %s\n", $$1, $$2}'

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

demo: ## Demo stack (compose.yaml + compose.demo.yaml, live providers)
	bash $(S)/demo.sh

tunnel: ## Start the Cloudflare Quick Tunnel (demo) and print its URL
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

load-qa52: ## QA 5.2 k6 spike + faults + 0-lost check: make load-qa52 ARGS="--duration 2m --faults 20,40,70,90"
	bash tests/load/run-qa52.sh $(ARGS)
