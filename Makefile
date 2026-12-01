# Lingua Seeker — deployment entry points
#
# Every target runs from the repo root and relies on the `.env` file sitting
# next to each compose file (deploy/backend/<env>/.env, git-ignored).

SHELL := /bin/bash

DEV_COMPOSE     := deploy/backend/dev/docker-compose.yml
STAGING_COMPOSE := deploy/backend/staging/docker-compose.yml
PROD_COMPOSE    := deploy/backend/production/docker-compose.yml

.PHONY: help dev-up dev-down dev-logs dev-status dev-backend \
        staging-up staging-down staging-logs staging-status staging-pull \
        prod-up prod-down prod-logs prod-status prod-pull \
        frontend-build frontend-deploy

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-16s %s\n", $$1, $$2}'

# ── Local infrastructure (Postgres + Redis) ───────────────────────────────
dev-up: ## Start local database containers
	docker compose -f $(DEV_COMPOSE) up -d

dev-down: ## Stop local database containers (volumes kept)
	docker compose -f $(DEV_COMPOSE) down

dev-logs: ## Follow local database logs
	docker compose -f $(DEV_COMPOSE) logs -f

dev-status: ## Show local database status
	docker compose -f $(DEV_COMPOSE) ps

dev-backend: ## Run the FastAPI dev server (host, hot reload)
	./scripts/dev/start_backend_dev.sh

# ── Staging backend ───────────────────────────────────────────────────────
staging-up: ## Deploy the staging backend
	test -f deploy/backend/config/vault/staging.yaml || { echo "missing deploy/backend/config/vault/staging.yaml (create from staging.yaml.example)" >&2; exit 1; }
	docker compose -f $(STAGING_COMPOSE) up -d --remove-orphans

staging-down: ## Stop the staging backend
	docker compose -f $(STAGING_COMPOSE) down

staging-logs: ## Follow staging backend logs
	docker compose -f $(STAGING_COMPOSE) logs -f backend

staging-status: ## Show staging backend status
	docker compose -f $(STAGING_COMPOSE) ps

staging-pull: ## Pull the staging backend image
	docker compose -f $(STAGING_COMPOSE) pull

# ── Production backend ────────────────────────────────────────────────────
prod-up: ## Deploy the production backend
	test -f deploy/backend/config/vault/production.yaml || { echo "missing deploy/backend/config/vault/production.yaml (create from production.yaml.example)" >&2; exit 1; }
	docker compose -f $(PROD_COMPOSE) up -d --remove-orphans

prod-down: ## Stop the production backend
	docker compose -f $(PROD_COMPOSE) down

prod-logs: ## Follow production backend logs
	docker compose -f $(PROD_COMPOSE) logs -f backend

prod-status: ## Show production backend status
	docker compose -f $(PROD_COMPOSE) ps

prod-pull: ## Pull the production backend image
	docker compose -f $(PROD_COMPOSE) pull

# ── Frontend (static build, no container) ─────────────────────────────────
frontend-build: ## Build the SPA into frontend/dist
	cd frontend && bun run build

frontend-deploy: ## Build + upload frontend/dist (deploy/scripts/deploy_frontend.sh)
	./deploy/scripts/deploy_frontend.sh
