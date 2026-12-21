"""Streamlit page: natural-language assistant over the marts.

Ask in French; the agent writes guarded read-only SQL, and the page shows the answer, the
chart, and the SQL behind it. The backend is ``ASSISTANT_MODEL`` (``.env``).
"""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path

import streamlit as st

from carrefour_receipts_api import config

if find_spec("pydantic_ai") is None:  # dashboard-only install (e.g. the Docker image)
    st.info("L'assistant n'est pas installé ici. Lance `make assistant`.")
    st.stop()

from carrefour_receipts_api.assistant.agent import (  # noqa: E402
    AssistantReply,
    answer,
    billing_mode,
    build_agent,
    explain_error,
)

SUGGESTIONS = (
    "Combien ai-je dépensé par an ?",
    "Quels produits pèsent le plus dans mon budget ?",
    "Magasin ou Drive : où est-ce que je dépense le plus ?",
)


@st.cache_resource(show_spinner="Initialisation de l'assistant…")
def _agent(model: str, db_path: str, db_mtime: float):  # mtime: rebuild after `make build`
    return build_agent(model, db_path)


def _render(reply: AssistantReply) -> None:
    if reply.text:
        # "$" would open a LaTeX formula in Streamlit markdown.
        st.markdown(reply.text.replace("$", "\\$"))
    for figure in reply.charts:
        st.plotly_chart(figure, width="stretch", key=f"chart-{id(figure)}")
    if reply.sql_results:
        with st.expander("Requêtes et données utilisées"):
            for sql, df in reply.sql_results:
                st.code(sql, language="sql")
                st.dataframe(df, width="stretch", hide_index=True)


st.set_page_config(page_title="Assistant", page_icon="💬", layout="wide")
st.title("💬 Assistant")

if not Path(config.DUCKDB_PATH).exists():
    st.warning(f"Aucune base `{config.DUCKDB_PATH}`. Lance d'abord `make build`, puis recharge.")
    st.stop()
if problem := config.assistant_problem():
    st.warning(problem)
    st.stop()

st.caption(
    f"Modèle `{config.ASSISTANT_MODEL}` · facturation : **{billing_mode(config.ASSISTANT_MODEL)}** "
    "· lecture seule, sans accès aux tables brutes"
)

turns: list[tuple[str, AssistantReply]] = st.session_state.setdefault("assistant_turns", [])
if turns and st.button("Nouvelle conversation"):
    turns.clear()
    st.rerun()

for asked, reply in turns:
    with st.chat_message("user"):
        st.markdown(asked)
    with st.chat_message("assistant"):
        _render(reply)

question = st.chat_input("Pose une question sur tes courses")
if not turns and not question:
    question = st.pills("Exemples", SUGGESTIONS, label_visibility="collapsed")

if question:
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        try:
            with st.spinner("Analyse…"):
                db_path = config.DUCKDB_PATH
                agent = _agent(config.ASSISTANT_MODEL, db_path, Path(db_path).stat().st_mtime)
                history = turns[-1][1].messages if turns else None
                new_reply = answer(agent, question, history, db_path)
        except Exception as exc:  # noqa: BLE001 - every failure must reach the user
            st.error(explain_error(exc))
            st.stop()
        _render(new_reply)
    turns.append((question, new_reply))
