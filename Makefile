# Repeatable local commands. `make help` lists targets.
SHELL := /bin/bash
.SHELLFLAGS := -euo pipefail -c
.DEFAULT_GOAL := help

LOCAL_PG_PORT ?= 55432
DATABASE_URL ?= postgresql+psycopg://kitchen@127.0.0.1:$(LOCAL_PG_PORT)/kitchen_dev
export TEST_DATABASE_URL ?= postgresql+psycopg://kitchen@127.0.0.1:$(LOCAL_PG_PORT)/postgres

UV := cd backend && uv run
NPM := cd frontend && npm

.PHONY: help
help: ## Show targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk -F':.*?## ' '{printf "  %-16s %s\n", $$1, $$2}'

## ---- setup --------------------------------------------------------------
.PHONY: install secrets db-start db-stop
install: ## Install locked backend + frontend dependencies
	cd backend && uv sync --locked
	$(NPM) ci

secrets: ## Generate dev secret files in ./secrets (never overwrites)
	@umask 077; mkdir -p secrets
	@for name in postgres_password session_secret; do \
	  if [[ -s secrets/$$name ]]; then echo "secrets/$$name exists, keeping"; \
	  else openssl rand -base64 48 | tr -d '\n' > secrets/$$name; echo "created secrets/$$name"; fi; \
	  chmod 644 secrets/$$name; \
	done
	@chmod 700 secrets

db-start: ## Start the disposable local PostgreSQL (no Docker)
	scripts/local-postgres.sh start

db-stop: ## Stop the local PostgreSQL
	scripts/local-postgres.sh stop

## ---- development --------------------------------------------------------
.PHONY: migrate dev-api dev-web openapi
migrate: ## Apply migrations to DATABASE_URL
	cd backend && DATABASE_URL="$(DATABASE_URL)" uv run alembic upgrade head

dev-api: migrate ## Run the API with hot reload on 127.0.0.1:8000
	cd backend && DATABASE_URL="$(DATABASE_URL)" APP_ENV=development SESSION_COOKIE_SECURE=false \
	  uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

dev-web: ## Run Vite with hot reload on 127.0.0.1:5173 (proxies /api)
	$(NPM) run dev

openapi: ## Regenerate backend/openapi.json and frontend API types
	$(UV) python -m app.cli export-openapi
	$(NPM) run generate:api

## ---- verification -------------------------------------------------------
.PHONY: verify lint-backend test-backend lint-frontend test-frontend check-api-drift compose-config test-e2e
lint-backend: ## Ruff lint + format check + mypy strict
	$(UV) ruff check .
	$(UV) ruff format --check .
	$(UV) mypy app tests

test-backend: ## Pytest (unit + integration against TEST_DATABASE_URL) with coverage
	$(UV) pytest --cov=app --cov-report=term-missing

lint-frontend: ## ESLint, TypeScript, Prettier
	$(NPM) run lint
	$(NPM) run typecheck
	$(NPM) run format:check

test-frontend: ## Vitest + production build
	$(NPM) test
	$(NPM) run build

check-api-drift: ## Fail if openapi.json or generated TS types are out of date
	@tmp="$$(mktemp -d)"; trap 'rm -rf "$$tmp"' EXIT; \
	(cd backend && uv run python -m app.cli export-openapi --output "$$tmp/openapi.json" >/dev/null); \
	diff -u backend/openapi.json "$$tmp/openapi.json" || { echo "openapi.json is stale: run make openapi" >&2; exit 1; }; \
	(cd frontend && npx openapi-typescript ../backend/openapi.json --default-non-nullable false -o "$$tmp/schema.d.ts" >/dev/null 2>&1 \
	  && npx prettier --stdin-filepath src/api/schema.d.ts < "$$tmp/schema.d.ts" > "$$tmp/schema.fmt.d.ts"); \
	diff -u frontend/src/api/schema.d.ts "$$tmp/schema.fmt.d.ts" || { echo "frontend API types are stale: run make openapi" >&2; exit 1; }
	@echo "API schema and generated client are current"

test-e2e: ## Playwright (Chromium desktop + WebKit mobile) against a fresh seeded DB
	@# macOS: headless WebKit drops mouse input while the display sleeps; keep it awake.
	cd frontend && if command -v caffeinate >/dev/null; then caffeinate -d npm run test:e2e; else npm run test:e2e; fi

compose-config: ## Validate Compose files (needs Docker)
	docker compose -f compose.yaml config --quiet

verify: lint-backend test-backend lint-frontend test-frontend check-api-drift ## Full local suite
	@echo "verify: all checks passed"

## ---- docker ---------------------------------------------------------------
.PHONY: up down logs ps
up: ## Build and start the Compose stack (http://localhost:8080)
	docker compose up --build -d

down: ## Stop the stack (keeps the database volume)
	docker compose down

logs: ## Tail API logs
	docker compose logs --tail 100 -f api

ps: ## Show service health
	docker compose ps

.PHONY: docker-ready rebuild-web rebuild-api backup update
docker-ready: # Start Colima if the Docker engine isn't reachable (macOS)
	@docker info >/dev/null 2>&1 || { command -v colima >/dev/null && echo "starting colima…" && colima start; }
	@docker info >/dev/null 2>&1 || { echo "Docker isn't running" >&2; exit 1; }

rebuild-web: docker-ready ## Rebuild and restart only the frontend (no database changes)
	docker compose up --build -d --no-deps web
	@echo "web rebuilt: http://localhost:8080"

rebuild-api: docker-ready ## Rebuild and restart only the API (no migrations; use 'make update' for those)
	docker compose up --build -d --no-deps api
	@docker compose ps api

backup: docker-ready ## pg_dump the Compose database to backups/ (owner-only file)
	@umask 077; mkdir -p backups; \
	f="backups/manual-$$(date -u +%Y%m%dT%H%M%SZ).dump"; \
	docker compose exec -T db sh -c 'pg_dump -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" -Fc' > "$$f" \
	  && [ -s "$$f" ] && echo "backup written: $$f" || { echo "backup failed" >&2; rm -f "$$f"; exit 1; }

update: backup ## Back up, then rebuild everything and run migrations (http://localhost:8080)
	docker compose up --build -d
	@docker compose ps
