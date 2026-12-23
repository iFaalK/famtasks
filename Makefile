# `make help` lists the targets. COMPOSE="docker compose -f docker-compose.yml" for a
# prod-like stack.

SHELL := bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help

COMPOSE  ?= docker compose
SERVICES := user-service task-service collab-service calendar-service
PY_DIRS  := libs/common $(addprefix services/,$(SERVICES))

# Optional: limit to one service, e.g. `make test s=task-service`
s ?=
m ?=
TARGET_SERVICES := $(if $(s),$(s),$(SERVICES))
TARGET_PY_DIRS  := $(if $(s),services/$(s),$(PY_DIRS))

.PHONY: help
help: ## Show this help
	@grep -hE '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo
	@echo "  s=<service>  limits test/lint/fmt/logs/migrate to one service, e.g. s=task-service"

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

.PHONY: smoke
smoke: ## Smoke test through the gateway (BASE_URL=http://localhost)
	./scripts/smoke-test.sh

# Kubernetes: k3s in Docker via k3d, see docs/k3s.md.
K3S_OVERLAY   ?= k3s/overlays/local
K3D_CLUSTER   ?= famtasks
K3S_HTTP_PORT ?= 80
K3S_API_PORT  ?= 6550
IMAGE_TAG     ?= dev
K3S_IMAGES    := $(foreach svc,$(SERVICES) frontend,famtasks/$(svc):$(IMAGE_TAG))
K3S_WORKLOADS := $(addprefix statefulset/,postgres rabbitmq prometheus) \
	$(addprefix deployment/,$(SERVICES) frontend nginx grafana postgres-exporter nginx-exporter)
K3S_URL_PORT  := $(if $(filter 80,$(K3S_HTTP_PORT)),,:$(K3S_HTTP_PORT))

.PHONY: k3s k3s-cluster k3s-images k3s-up k3s-wait k3s-urls k3s-start k3s-stop
.PHONY: k3s-grafana k3s-prometheus k3s-down k3s-delete-cluster
k3s: ## Everything at once: the cluster (created or started), images, the app, monitoring
	@if k3d cluster get $(K3D_CLUSTER) >/dev/null 2>&1; then \
		k3d cluster start $(K3D_CLUSTER); \
	else \
		$(MAKE) --no-print-directory k3s-cluster; \
	fi
	@$(MAKE) --no-print-directory k3s-images k3s-up k3s-urls

k3s-cluster: ## Create a local k3s cluster in Docker (k3d), the app on http://localhost
	@# An explicit 127.0.0.1: otherwise k3d on Windows writes host.docker.internal into kubeconfig,
	@# which can resolve to an address kubectl cannot reach.
	k3d cluster create $(K3D_CLUSTER) --port "$(K3S_HTTP_PORT):80@loadbalancer" \
		--api-port 127.0.0.1:$(K3S_API_PORT) --wait

k3s-images: env ## Build the images (frontend without mocks) and import them into k3d
	VITE_USE_MOCKS=false docker compose -f docker-compose.yml build $(SERVICES) frontend
	k3d image import --cluster $(K3D_CLUSTER) $(K3S_IMAGES)

k3s-up: ## Apply the manifests and wait until everything is ready
	@# Dev values are fine only locally: any other overlay needs its secrets.env written by hand.
	@test -f $(K3S_OVERLAY)/secrets.env || { \
		test "$(K3S_OVERLAY)" = k3s/overlays/local || { echo "$(K3S_OVERLAY)/secrets.env is missing"; exit 1; }; \
		cp $(K3S_OVERLAY)/secrets.env.example $(K3S_OVERLAY)/secrets.env; \
		echo "Created $(K3S_OVERLAY)/secrets.env"; \
	}
	kubectl apply -k $(K3S_OVERLAY)
	@$(MAKE) --no-print-directory k3s-wait

k3s-wait:
	@for workload in $(K3S_WORKLOADS); do \
		kubectl -n famtasks rollout status $$workload --timeout=5m; \
	done

k3s-urls: ## The local cluster's addresses
	@echo "App         http://localhost$(K3S_URL_PORT)"
	@echo "Grafana     http://grafana.localhost$(K3S_URL_PORT)     admin / GRAFANA_ADMIN_PASSWORD"
	@echo "Prometheus  http://prometheus.localhost$(K3S_URL_PORT)"
	@echo "RabbitMQ    http://rabbitmq.localhost$(K3S_URL_PORT)    famtasks / RABBITMQ_PASSWORD"
	@echo "Passwords are in $(K3S_OVERLAY)/secrets.env"

k3s-start: ## Start the stopped cluster, the data kept, and wait until the app is ready
	k3d cluster start $(K3D_CLUSTER)
	@$(MAKE) --no-print-directory k3s-wait k3s-urls

k3s-stop: ## Stop the cluster, keeping the data
	k3d cluster stop $(K3D_CLUSTER)

k3s-grafana: ## Grafana by port-forward on http://localhost:3000 (a cluster without *.localhost)
	kubectl -n famtasks port-forward service/grafana 3000:3000

k3s-prometheus: ## Prometheus by port-forward on http://localhost:9090
	kubectl -n famtasks port-forward service/prometheus 9090:9090

k3s-down: ## Delete the app with its volumes: the database starts empty after k3s-up
	kubectl delete namespace famtasks --ignore-not-found

k3s-delete-cluster: ## Delete the k3d cluster
	k3d cluster delete $(K3D_CLUSTER)
