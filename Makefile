
.PHONY: help db-up db-down db-status db-logs migrate migrate-down api test lint format

export PYTHONPATH := $(CURDIR)/apps/api/src$(if $(PYTHONPATH),:$(PYTHONPATH))

help:
	@echo "CloudSage development commands"
	@echo "  make db-up       Start PostgreSQL"
	@echo "  make db-down     Stop PostgreSQL (preserve data)"
	@echo "  make db-status   Show container status"
	@echo "  make db-logs     Follow PostgreSQL logs"
	@echo "  make migrate     Apply database migrations"
	@echo "  make migrate-down Roll back one migration"
	@echo "  make api         Start FastAPI"
	@echo "  make test        Run API tests"
	@echo "  make lint        Run Ruff checks"
	@echo "  make format      Format Python code"

db-up:
	docker compose up -d postgres

db-down:
	docker compose stop postgres

db-status:
	docker compose ps

db-logs:
	docker compose logs -f postgres

migrate:
	uv run --project apps/api alembic -c apps/api/alembic.ini upgrade head

migrate-down:
	uv run --project apps/api alembic -c apps/api/alembic.ini downgrade -1

api:
	uv run --project apps/api uvicorn cloudsage.main:app --app-dir apps/api/src --reload --host 127.0.0.1 --port 8000

test:
	uv run --project apps/api pytest -c apps/api/pyproject.toml apps/api/tests -v

lint:
	uv run --project apps/api ruff check apps/api

format:
	uv run --project apps/api ruff format apps/api
