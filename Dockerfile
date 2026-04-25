# ── Build stage — install dependencies via uv ────────────────────────────────
FROM python:3.12-slim AS builder

# Install uv (fast resolver / installer)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Copy dependency manifests first so Docker can cache the layer.
COPY pyproject.toml uv.lock ./

# Install production deps into /app/.venv (no dev extras).
# --no-install-project skips the editable self-install; we copy source below.
RUN uv sync --frozen --no-dev --no-install-project

# Copy only the package source so uv can install it properly.
COPY toc_search/ ./toc_search/
RUN uv pip install --python /app/.venv/bin/python --no-deps -e .

# ── Runtime stage ─────────────────────────────────────────────────────────────
FROM python:3.12-slim

# Create a non-root user for security
RUN useradd --create-home --shell /bin/bash app

WORKDIR /app

# Copy the virtualenv from the build stage (includes toc_search installed as a package)
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/toc_search /app/toc_search

# Copy application entry points
COPY app.py main.py ./

# Ensure the assets directory exists so Streamlit can write uploaded PDFs
RUN mkdir -p assets && chown -R app:app /app

USER app

# Put the venv's bin first so `python` and entry points resolve correctly
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    # Disable Streamlit telemetry
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    # Tell Streamlit not to open a browser tab on start
    STREAMLIT_SERVER_HEADLESS=true

EXPOSE 8501

# Healthcheck so docker compose knows when the app is ready
HEALTHCHECK --interval=15s --timeout=5s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"

CMD ["streamlit", "run", "app.py", \
     "--server.address", "0.0.0.0", \
     "--server.port", "8501"]
