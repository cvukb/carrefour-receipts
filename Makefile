.PHONY: audit backup refresh-cpi refresh-ciqual classify demo eval-assistant install lint format format-check typecheck test elt dbt build clean dashboard assistant docs-dbt docker-build docker-run auth-service

# Dev workflow. Requires `uv` (https://docs.astral.sh/uv/).

# Modern data stack modules — mypy scope (legacy modules have unresolved typing debt).
STACK := src/carrefour_receipts_api/config.py src/carrefour_receipts_api/db.py src/carrefour_receipts_api/backup.py src/carrefour_receipts_api/demo_data.py src/carrefour_receipts_api/categorization.py src/carrefour_receipts_api/analysis src/carrefour_receipts_api/logging_config.py src/carrefour_receipts_api/elt src/carrefour_receipts_api/dashboard src/carrefour_receipts_api/auth_service src/carrefour_receipts_api/assistant

install:  ## Create the venv and install the full local stack (dev + `all` extra)
	uv sync --extra all

lint:  ## Ruff lint (whole codebase)
	uv run ruff check src tests tools transform

format:  ## Auto-format the whole codebase
	uv run ruff format src tests tools transform

format-check:  ## Check formatting without modifying files (CI / pre-commit parity)
	uv run ruff format --check src tests tools transform

typecheck:  ## Mypy on the modern stack code (legacy modules excluded — unresolved typing debt)
	uv run mypy $(STACK)

test:  ## Run offline tests with coverage (skip live-API integration tests)
	uv run pytest -n 4 -m "not integration" --cov=carrefour_receipts_api --cov-report=term-missing --cov-fail-under=75 -q

elt:  ## Load receipt + loyalty fixtures into DuckDB via dlt
	uv run python -m carrefour_receipts_api.elt.load

dbt:  ## Build + test the dbt models against DuckDB
	cd transform && uv run dbt build --profiles-dir .

build: elt dbt  ## Full data pipeline: load then transform

docs-dbt:  ## Generate + serve the dbt documentation site (independent of the README)
	cd transform && uv run dbt docs generate --profiles-dir . && uv run dbt docs serve --profiles-dir .

dashboard:  ## Run the Streamlit analytics dashboard (needs `make build` first)
	uv run --extra dashboard streamlit run src/carrefour_receipts_api/dashboard/Dashboard.py --server.address=127.0.0.1

assistant:  ## Run the dashboard incl. the NL financial assistant page (ASSISTANT_MODEL in .env)
	uv run --extra dashboard --extra assistant streamlit run src/carrefour_receipts_api/dashboard/Dashboard.py --server.address=127.0.0.1

classify:  ## Let the configured model classify your product labels (then `make dbt`)
	uv run --extra elt --extra assistant python -m carrefour_receipts_api.assistant.classify

refresh-cpi:  ## Download the latest INSEE food price index (then `make dbt`)
	uv run python tools/refresh_food_cpi.py

refresh-ciqual:  ## Extract the foods of seed_foods.csv from Anses's composition table (then `make dbt`)
	uv run --with openpyxl python tools/refresh_ciqual.py

backup:  ## Dated zip of extractions + database in BACKUP_DIR (never cookies or secrets)
	uv run --extra elt python -m carrefour_receipts_api.backup

audit:  ## Known vulnerabilities in the locked dependencies (experimental uv command)
	uv audit --frozen --preview-features audit-command

eval-assistant:  ## Score the assistant on reference questions, on fictional data (uses your quota)
	uv run --extra elt --extra assistant python tools/eval_assistant.py

DEMO_ENV := DUCKDB_PATH=$(CURDIR)/data/demo/demo.duckdb
demo:  ## Dashboard on a fictional 3-year dataset (never touches your own database)
	uv run --extra elt python -m carrefour_receipts_api.demo_data --out data/demo
	uv run --extra elt python -m carrefour_receipts_api.elt.load --source data/demo/receipts --loyalty data/demo/loyalty --orders data/demo/orders --db data/demo/demo.duckdb --pipelines-dir data/demo/.dlt
	cd transform && $(DEMO_ENV) uv run --extra elt dbt build --profiles-dir .
	$(DEMO_ENV) uv run --extra dashboard --extra assistant streamlit run src/carrefour_receipts_api/dashboard/Dashboard.py --server.address=127.0.0.1

auth-service:  ## Run the FastAPI auth service (browser login -> cookies) at :8000
	uv run --extra api --extra scraping uvicorn carrefour_receipts_api.auth_service.app:app --port 8000

docker-build:  ## Build the dashboard Docker image
	docker build -t carrefour-dashboard .

docker-run:  ## Run the dashboard container against the local carrefour.duckdb
	docker run --rm -p 8501:8501 -v "$(PWD)/carrefour.duckdb:/data/carrefour.duckdb:ro" carrefour-dashboard

clean:  ## Remove the local DuckDB file, dbt artifacts and the dlt pipeline state
	rm -f carrefour.duckdb carrefour.duckdb.wal
	rm -rf transform/target transform/dbt_packages transform/logs
	rm -rf "$(HOME)/.dlt/pipelines/carrefour"
