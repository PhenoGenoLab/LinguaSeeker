# Lingua Seeker — deployment entry points
#
# Every target runs from the repo root and relies on the `.env` file sitting
# next to each compose file (deploy/backend/<env>/.env, git-ignored).

SHELL := /bin/bash

# Docker Compose v2 plugin vs legacy v1 binary (production host may only have one).
COMPOSE := $(shell \
	if docker compose version >/dev/null 2>&1; then \
		echo "docker compose"; \
	else \
		echo "docker-compose"; \
	fi)

DEV_COMPOSE     := deploy/backend/dev/docker-compose.yml
STAGING_COMPOSE := deploy/backend/staging/docker-compose.yml
PROD_COMPOSE    := deploy/backend/production/docker-compose.yml

.PHONY: help dev-up dev-down dev-logs dev-status dev-backend \
        staging-up staging-down staging-logs staging-status staging-pull \
        prod-up prod-down prod-logs prod-status prod-pull \
        deploy-config deploy-image deploy-hotfix deploy-restart deploy-graph deploy-verify \
        frontend-build frontend-deploy

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-16s %s\n", $$1, $$2}'

# ── Local infrastructure (Postgres + Redis) ───────────────────────────────
dev-up: ## Start local database containers
	$(COMPOSE) -f $(DEV_COMPOSE) up -d

dev-down: ## Stop local database containers (volumes kept)
	$(COMPOSE) -f $(DEV_COMPOSE) down

dev-logs: ## Follow local database logs
	$(COMPOSE) -f $(DEV_COMPOSE) logs -f

dev-status: ## Show local database status
	$(COMPOSE) -f $(DEV_COMPOSE) ps

dev-backend: ## Run the FastAPI dev server (host, hot reload)
	./scripts/dev/start_backend_dev.sh

# ── Staging backend ───────────────────────────────────────────────────────
staging-up: ## Deploy the staging backend
	test -f deploy/backend/config/vault/staging.yaml || { echo "missing deploy/backend/config/vault/staging.yaml (create from staging.yaml.example)" >&2; exit 1; }
	$(COMPOSE) -f $(STAGING_COMPOSE) up -d --remove-orphans

staging-down: ## Stop the staging backend
	$(COMPOSE) -f $(STAGING_COMPOSE) down

staging-logs: ## Follow staging backend logs
	$(COMPOSE) -f $(STAGING_COMPOSE) logs -f backend

staging-status: ## Show staging backend status
	$(COMPOSE) -f $(STAGING_COMPOSE) ps

staging-pull: ## Pull the staging backend image
	$(COMPOSE) -f $(STAGING_COMPOSE) pull

# ── Production backend ────────────────────────────────────────────────────
prod-up: ## Deploy the production backend
	test -f deploy/backend/config/vault/production.yaml || { echo "missing deploy/backend/config/vault/production.yaml (create from production.yaml.example)" >&2; exit 1; }
	$(COMPOSE) -f $(PROD_COMPOSE) up -d --remove-orphans

prod-down: ## Stop the production backend
	$(COMPOSE) -f $(PROD_COMPOSE) down

prod-logs: ## Follow production backend logs
	$(COMPOSE) -f $(PROD_COMPOSE) logs -f backend

prod-status: ## Show production backend status
	$(COMPOSE) -f $(PROD_COMPOSE) ps

prod-pull: ## Pull the production backend image
	$(COMPOSE) -f $(PROD_COMPOSE) pull

# ── Offline deploy from the local machine (no Docker Hub) ─────────────────
# These targets run on your workstation and reach the server over SSH
# (SSH_HOST, default `npd`). Image build/transfer is offline; remote steps
# use sudo and will prompt for the server password.

deploy-config: ## Upload production compose/config (never .env or vault)
	./deploy/scripts/offline_deploy.sh config

deploy-image: ## Build + upload + load a full offline image (TAG=..., BASE_IMAGE=...)
	./deploy/scripts/offline_deploy.sh image

deploy-hotfix: ## Incremental image update: make deploy-hotfix FILES="backend/src/x.py ..."
	./deploy/scripts/offline_deploy.sh hotfix $(FILES)

deploy-restart: ## Recreate the backend container and wait for /health
	./deploy/scripts/offline_deploy.sh up

deploy-graph: ## Rebuild graph data (terminology seed + literature backfill)
	./deploy/scripts/offline_deploy.sh graph

deploy-verify: ## Check local/public health and the MECP2 graph endpoint
	./deploy/scripts/offline_deploy.sh verify

# ── Frontend (static build, no container) ─────────────────────────────────
frontend-build: ## Build the SPA into frontend/dist
	cd frontend && bun run build

frontend-deploy: ## Build + upload frontend/dist (deploy/scripts/deploy_frontend.sh)
	./deploy/scripts/deploy_frontend.sh
