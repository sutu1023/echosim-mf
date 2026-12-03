SHELL := /bin/sh
.DEFAULT_GOAL := check
.PHONY: up down check check-security test web

up:
	docker compose up -d --build --wait

down:
	docker compose down

web:
	npm ci --prefix frontend --no-audit
	npm run build --prefix frontend

test:
	uv run --frozen --python 3.12 scripts/fetch_case.py
	uv run --frozen --python 3.12 pytest -q

check: web test
	openspec validate --all --strict --no-interactive

check-security:
	python3 scripts/check_secrets.py
	npm audit --prefix frontend --audit-level=high
	python3 scripts/audit_python.py
