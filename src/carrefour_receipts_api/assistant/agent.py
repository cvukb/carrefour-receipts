"""The financial assistant: one Pydantic AI agent, whatever model runs it.

``config.ASSISTANT_MODEL`` (``provider:model``) is the only switch between a Claude
subscription (``claude-agent:``), a paid API (``anthropic:``, ``openai:``) and a local
model (``ollama:``). Prompt, tools and guardrails are strictly identical across them.

``claude-agent`` drives the official Claude Code executable with the user's own login
and its built-in tools disabled. Pydantic AI does not forward ``ANTHROPIC_API_KEY`` to
it, so a key lying in the environment cannot silently turn plan usage into API billing.
"""

from __future__ import annotations

import asyncio
import os
import threading
from collections.abc import Coroutine
from dataclasses import dataclass, field
from functools import cache
from typing import Any, Literal

# Must be set before the import: no banner, and no daily call home for updates.
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")

import duckdb  # noqa: E402
import pandas as pd
import plotly.graph_objects as go
from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.exceptions import (
    ModelAPIError,
    ModelHTTPError,
    UsageLimitExceeded,
    UserError,
)
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models import Model
from pydantic_ai.usage import UsageLimits

from carrefour_receipts_api import config
from carrefour_receipts_api.assistant.charts import ChartKind, build_chart
from carrefour_receipts_api.assistant.grounding import schema_card
from carrefour_receipts_api.assistant.read_only_runner import ReadOnlyRunner
from carrefour_receipts_api.assistant.sql_guard import UnsafeSqlError

# Rows shown to the model. The UI always gets the full (capped) result.
PREVIEW_ROWS = 60
# Model round-trips allowed per question: enough to fix a few SQL errors, not to loop.
MAX_REQUESTS = 12


@dataclass
class AssistantReply:
    """One assistant turn, decomposed for rendering."""

    text: str = ""
    sql_results: list[tuple[str, pd.DataFrame]] = field(default_factory=list)
    charts: list[go.Figure] = field(default_factory=list)
    messages: list[ModelMessage] = field(default_factory=list)  # pass back as history


@dataclass
class Turn:
    """State the tools share while answering one question."""

    runner: ReadOnlyRunner
    charts: list[go.Figure] = field(default_factory=list)


def run_sql(ctx: RunContext[Turn], sql: str) -> str:
    """Exécute une requête DuckDB SELECT (lecture seule) et renvoie un aperçu du résultat.

    Args:
        ctx: contexte d'exécution.
        sql: une seule requête SELECT sur les tables du schéma `main` décrites plus haut.
    """
    try:
        df = ctx.deps.runner.run_sql(sql)
    except (UnsafeSqlError, duckdb.Error) as exc:
        raise ModelRetry(f"Requête refusée ou en erreur, corrige-la : {exc}") from exc
    number = len(ctx.deps.runner.executed)
    preview = df.head(PREVIEW_ROWS).to_csv(index=False)
    note = f" ({PREVIEW_ROWS} premières affichées)" if len(df) > PREVIEW_ROWS else ""
    return f"Résultat n°{number} : {len(df)} lignes{note}\n{preview}"


def make_chart(
    ctx: RunContext[Turn],
    result_number: int,
    kind: ChartKind,
    x: str,
    y: list[str],
    title: str,
    color: str | None = None,
) -> str:
    """Affiche à l'utilisateur un graphique construit sur un résultat de `run_sql`.

    Args:
        ctx: contexte d'exécution.
        result_number: numéro du résultat renvoyé par `run_sql` (1 pour le premier).
        kind: `line` pour une évolution dans le temps, `bar` pour comparer des catégories.
        x: colonne en abscisse.
        y: une ou plusieurs colonnes numériques.
        title: titre court en français.
        color: colonne qui sépare les séries (seulement avec une seule colonne `y`).
    """
    executed = ctx.deps.runner.executed
    if not 1 <= result_number <= len(executed):
        raise ModelRetry(f"Résultat n°{result_number} inconnu : il y en a {len(executed)}.")
    try:
        figure = build_chart(executed[result_number - 1][1], kind, x, y, title, color)
    except ValueError as exc:
        raise ModelRetry(str(exc)) from exc
    ctx.deps.charts.append(figure)
    return "Graphique affiché."


def build_agent(model: Model | str | None = None, db_path: str | None = None) -> Agent[Turn, str]:
    """Build the agent for ``model`` (default: ``config.ASSISTANT_MODEL``)."""
    return Agent(
        model or config.ASSISTANT_MODEL,
        deps_type=Turn,
        instructions=schema_card(db_path),
        tools=[run_sql, make_chart],
        retries=4,
    )


def answer(
    agent: Agent[Turn, str],
    question: str,
    history: list[ModelMessage] | None = None,
    db_path: str | None = None,
) -> AssistantReply:
    """Answer one question. Pass the previous reply's ``messages`` to keep the thread."""
    turn = Turn(runner=ReadOnlyRunner(db_path))
    result = _run(
        agent.run(
            question,
            deps=turn,
            message_history=history or None,
            usage_limits=UsageLimits(request_limit=MAX_REQUESTS),
        )
    )
    return AssistantReply(
        text=result.output.strip(),
        sql_results=turn.runner.executed,
        charts=turn.charts,
        messages=result.all_messages(),
    )


def explain_error(exc: Exception) -> str:
    """Turn a model/provider failure into something the user can act on (French)."""
    status = getattr(exc, "status_code", None) if isinstance(exc, ModelHTTPError) else None
    subscription = config.ASSISTANT_MODEL.startswith("claude-agent:")
    if "Authentication" in type(exc).__name__ or status in (401, 403):
        fix = (
            "lance `claude auth login` dans un terminal"
            if subscription
            else "vérifie la clé API dans `.env`"
        )
        return f"Le modèle refuse la connexion : {fix}, puis réessaie."
    if "RateLimit" in type(exc).__name__ or status == 429:
        return (
            "Limite d'utilisation du forfait Claude atteinte : réessaie plus tard."
            if subscription
            else "Limite de débit ou crédit de l'API atteint : réessaie plus tard."
        )
    if isinstance(exc, UsageLimitExceeded):
        return "Je n'ai pas abouti en un nombre raisonnable d'essais. Reformule la question ?"
    if isinstance(exc, UserError):
        return f"Configuration de l'assistant incorrecte : {exc}"
    if isinstance(exc, ModelAPIError):
        return f"Le modèle est injoignable ou a échoué : {exc}"
    return f"Échec inattendu : {exc}"


# --- Event loop ---------------------------------------------------------------
# Streamlit runs every interaction in a different thread, while HTTP clients and the
# Claude Code process stay bound to the loop that created them. One long-lived loop
# avoids "Event loop is closed" from the second question onwards.
@cache
def _loop() -> asyncio.AbstractEventLoop:
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, name="assistant-loop", daemon=True).start()
    return loop


def _run[T](coroutine: Coroutine[Any, Any, T]) -> T:
    return asyncio.run_coroutine_threadsafe(coroutine, _loop()).result()


Mode = Literal["abonnement Claude", "API", "local"]


def billing_mode(model: str) -> Mode:
    """Who pays for a question, shown in the UI so it is never a surprise."""
    provider = model.split(":", 1)[0]
    if provider == "claude-agent":
        return "abonnement Claude"
    return "local" if provider == "ollama" else "API"
