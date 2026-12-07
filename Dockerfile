FROM node:22-bookworm-slim AS web
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci --no-audit
COPY frontend/ .
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/backend PATH="/app/.venv/bin:$PATH"
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-noto-cjk && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv==0.13.6
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY fixtures fixtures
COPY scripts/fetch_case.py scripts/fetch_case.py
RUN python scripts/fetch_case.py
COPY backend backend
COPY --from=web /build/dist frontend/dist
RUN useradd -r -u 10001 runner && mkdir -p /var/lib/echosim && chown runner /var/lib/echosim
USER runner
EXPOSE 8000
CMD ["uvicorn","echosim.app:app","--host","0.0.0.0","--port","8000","--no-access-log"]
