SHELL := /bin/sh
ifeq ($(shell uname -s),Darwin)
BREW_LIB := $(shell command -v brew >/dev/null && brew --prefix)/lib
export DYLD_FALLBACK_LIBRARY_PATH := $(BREW_LIB)$(if $(DYLD_FALLBACK_LIBRARY_PATH),:$(DYLD_FALLBACK_LIBRARY_PATH))
endif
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
	node --experimental-strip-types --test frontend/tests/*.test.mjs
	openspec validate --all --strict --no-interactive

check-security:
	python3 scripts/check_secrets.py
	npm audit --prefix frontend --audit-level=high
	python3 scripts/audit_python.py
