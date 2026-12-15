# FamTasks developer commands. `make help` lists them.
# Docker targets use docker-compose.yml + docker-compose.override.yml (dev);
# set COMPOSE="docker compose -f docker-compose.yml" for a prod-like stack.
# Python targets run through uv inside each service directory.

SHELL := bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help

COMPOSE  ?= docker compose
SERVICES := user-service task-service collab-service calendar-service analytics-service
PY_DIRS  := libs/common $(addprefix services/,$(SERVICES))

# Optional: limit to one service, e.g. `make test s=task-service`
s ?=
m ?=
TARGET_SERVICES := $(if $(s),$(s),$(SERVICES))
TARGET_PY_DIRS  := $(if $(s),services/$(s),$(PY_DIRS))

.PHONY: help
help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'
	@echo
	@echo "  s=<service>  limits test/lint/fmt/logs/migrate to one service, e.g. s=task-service"

# ---------- Docker stack ----------
.PHONY: env up down build logs ps restart
env: ## Create .env from .env.example if it does not exist
	@test -f .env || { cp .env.example .env; echo "Created .env from .env.example"; }

up: env ## Build if needed and start the whole stack in the background
	$(COMPOSE) up -d --build

down: ## Stop the stack (volumes are kept; `make clean` drops them)
	$(COMPOSE) down

build: env ## Build all images
	$(COMPOSE) build

logs: ## Follow logs (all services, or s=<service>)
	$(COMPOSE) logs -f --tail=200 $(s)

ps: ## Show containers and their health
	$(COMPOSE) ps

restart: ## Restart application services (or s=<service>)
	$(COMPOSE) restart $(TARGET_SERVICES)

.PHONY: clean
clean: ## Stop the stack and delete its volumes (DB, RabbitMQ, metrics)
	$(COMPOSE) down -v

# ---------- Database ----------
.PHONY: migrate new-migration db-check
migrate: ## Apply migrations in running containers (all, or s=<service>)
	@for svc in $(TARGET_SERVICES); do \
		echo "==> $$svc: alembic upgrade head"; \
		$(COMPOSE) exec -T $$svc alembic upgrade head; \
	done

new-migration: ## Autogenerate a migration: make new-migration s=task-service m="add tasks"
	@test -n "$(s)" || { echo 's= is required, e.g. s=task-service'; exit 1; }
	@test -n "$(m)" || { echo 'm= is required, e.g. m="add tasks table"'; exit 1; }
	$(COMPOSE) exec $(s) alembic revision --autogenerate -m "$(m)"

db-check: ## Verify that each service role only reaches its own schema
	COMPOSE="$(COMPOSE)" ./scripts/check-db-isolation.sh

# ---------- Python quality ----------
.PHONY: sync test lint fmt
sync: ## Install locked dependencies for libs/common and every service
	@for dir in $(TARGET_PY_DIRS); do \
		echo "==> $$dir: uv sync"; \
		uv sync --directory $$dir --frozen; \
	done

test: ## Run pytest (all, or s=<service>)
	@for dir in $(TARGET_PY_DIRS); do \
		echo "==> $$dir: pytest"; \
		uv run --directory $$dir --frozen pytest -q; \
	done

lint: ## ruff check + format check (all, or s=<service>)
	@for dir in $(TARGET_PY_DIRS); do \
		echo "==> $$dir: ruff"; \
		uv run --directory $$dir --frozen ruff check . ; \
		uv run --directory $$dir --frozen ruff format --check . ; \
	done

fmt: ## Auto-fix lint issues and format (all, or s=<service>)
	@for dir in $(TARGET_PY_DIRS); do \
		echo "==> $$dir: ruff fix + format"; \
		uv run --directory $$dir --frozen ruff check --fix . ; \
		uv run --directory $$dir --frozen ruff format . ; \
	done

# ---------- Checks against a running stack ----------
.PHONY: smoke
smoke: ## Smoke test through the gateway (BASE_URL=http://localhost)
	./scripts/smoke-test.sh
