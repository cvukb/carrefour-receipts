# Streamlit analytics dashboard over the DuckDB marts.
# Build:  docker build -t carrefour-dashboard .
# Run:    docker run --rm -p 8501:8501 -v "$PWD/carrefour.duckdb:/data/carrefour.duckdb" carrefour-dashboard
#
# The image ships only the dashboard surface (no scraping/ml). It expects a
# pre-built DuckDB file (run `make build` on the host) mounted at /data.
# Pinned, as a named stage so that Dependabot can bump it. Same version as in the CI.
FROM ghcr.io/astral-sh/uv:0.12.17 AS uv

FROM python:3.13-slim

# uv for fast, reproducible installs.
COPY --from=uv /uv /usr/local/bin/uv

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    DUCKDB_PATH=/data/carrefour.duckdb

# Install dependencies first (better layer caching), then the package.
COPY pyproject.toml uv.lock README.md ./
COPY .streamlit ./.streamlit
COPY src ./src
RUN uv sync --no-dev --extra dashboard --frozen

EXPOSE 8501

# Not root: the dashboard only reads the mounted database. The environment is already
# built, so the venv's streamlit runs directly, without uv writing anything.
RUN useradd --create-home app
USER app

# Streamlit needs to bind to all interfaces inside the container.
CMD ["/app/.venv/bin/streamlit", "run", "src/carrefour_receipts_api/dashboard/Dashboard.py", \
     "--server.address=0.0.0.0", "--server.port=8501"]
