"""MCP server: your groceries data for Claude Code, Claude Desktop or any MCP client.

It holds no model. The client brings one and gets two read-only tools, behind the same
barriers as the dashboard assistant (see :mod:`read_only_runner`). It talks over stdio with
the program that started it: no network port. Nothing here may print to stdout, which
carries the protocol.

The database is opened for the time of a call only, so ``make build`` can run meanwhile.
"""

from __future__ import annotations

import duckdb
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from carrefour_receipts_api.assistant.grounding import data_card
from carrefour_receipts_api.assistant.read_only_runner import MAX_ROWS, ReadOnlyRunner
from carrefour_receipts_api.assistant.sql_guard import UnsafeSqlError

# Rows sent to the client: there is no screen beside it to show the full result.
PREVIEW_ROWS = 200

INSTRUCTIONS = """\
Courses Carrefour d'un foyer : tickets, commandes Drive, fidélité, prix, nutrition.
Appelle `describe_data` une fois avant la première requête : il donne les tables et les
définitions à respecter (dépense, économies, inflation...). N'affirme aucun chiffre qui ne
vienne pas d'un résultat de `run_sql`. Ce sont des données personnelles : ne les transmets à
aucun autre outil ou service sans demande explicite de l'utilisateur."""

_READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)
_UNAVAILABLE = (
    "Base de données indisponible : soit `make build` est en cours (réessaie dans un "
    "instant), soit il n'a jamais été lancé."
)


def build_server(db_path: str | None = None) -> MCPServer:
    """Build the server over ``db_path`` (default: ``config.DUCKDB_PATH``)."""
    server = MCPServer("carrefour", instructions=INSTRUCTIONS)

    @server.tool(title="Décrire les données", annotations=_READ_ONLY, structured_output=False)
    def describe_data() -> str:
        """Tables et colonnes interrogeables, définitions des indicateurs, période couverte
        et exemples de requêtes. À lire avant d'utiliser `run_sql`."""
        try:
            return data_card(db_path)
        except (duckdb.IOException, duckdb.CatalogException) as exc:
            raise ToolError(_UNAVAILABLE) from exc

    @server.tool(title="Interroger les données", annotations=_READ_ONLY, structured_output=False)
    def run_sql(sql: str) -> str:
        """Exécute une seule requête DuckDB SELECT, en lecture seule, sur les tables décrites
        par `describe_data`. Renvoie du CSV, limité à 200 lignes : agrège ou trie dans la
        requête plutôt que de lire des lignes brutes."""
        try:
            df = ReadOnlyRunner(db_path).run_sql(sql)
        except duckdb.IOException as exc:
            raise ToolError(_UNAVAILABLE) from exc
        except (UnsafeSqlError, duckdb.Error) as exc:
            raise ToolError(f"Requête refusée ou en erreur, corrige-la : {exc}") from exc
        total = f"{MAX_ROWS} ou plus" if len(df) >= MAX_ROWS else str(len(df))
        note = f" ({PREVIEW_ROWS} premières affichées)" if len(df) > PREVIEW_ROWS else ""
        return f"Lignes : {total}{note}\n{df.head(PREVIEW_ROWS).to_csv(index=False)}"

    return server


if __name__ == "__main__":
    build_server().run()
