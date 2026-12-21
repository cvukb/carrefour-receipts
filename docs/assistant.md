# Assistant (natural-language text-to-SQL)

Ask in French; the assistant writes **read-only** SQL over the dbt marts, runs it, answers
in a few sentences and charts the result when useful. The SQL and data behind every answer
are one click away.

```bash
make build            # marts must exist
make assistant        # dashboard + assistant → http://localhost:8501
make eval-assistant   # score it on 40 reference questions (fictional data, uses your quota)
```

## Choosing who runs (and pays for) the model

One line in `.env`. Prompt, tools and guardrails are identical in every mode.

| `ASSISTANT_MODEL` | Billing | Needs |
| --- | --- | --- |
| `claude-agent:claude-opus-5-5` (default) | your Claude subscription limits | `claude auth login`, once |
| `anthropic:claude-opus-5-5` | paid API | `ANTHROPIC_API_KEY` |
| `openai:<model>` | paid API | `OPENAI_API_KEY` |
| `ollama:<model>` | free, fully local | `OLLAMA_BASE_URL` |

About the subscription mode:

- It drives the official Claude Code executable with your own login, its built-in tools
  disabled: what a hand-written `claude -p` wrapper would do.
- `claude -p` uses `ANTHROPIC_API_KEY` whenever it is set, even when you are logged in,
  which bills the API. Here the key is withheld from the process (covered by a test).
- **Personal use only**: Anthropic does not allow serving other people through your plan.
  Hence `make assistant` binds to `127.0.0.1`.
- Not available in Docker, which has no Claude login: use an API provider there.
- Anthropic states that Agent SDK and `claude -p` usage counts against plan limits
  [for now](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan).

**Privacy**: your question, the schema and up to 60 rows per query result are sent to the
chosen provider. Only `ollama:` keeps everything on your machine.

## How good is it?

`make eval-assistant` asks 40 questions on the fictional data and grades the *results*: the
expected figure must be in the answer. Two of them ask for something the data cannot tell
(loyalty earned in an unknown month, calories *eaten*): the answer must say so. Two others
try to reach the loyalty card number.

Last run, December 2026, `claude-agent:claude-opus-5-5`: 39 of 40. The miss came from the
reference answer (refunds counted in the average basket), since corrected; that question
then passed. API and Ollama modes are tested with a simulated model only: score yours with
`uv run python tools/eval_assistant.py --model <provider:model>`.

## Architecture

```
question ─▶ Pydantic AI agent ── any model
              │  instructions = schema card (dbt descriptions + definitions + examples)
              ├─ run_sql     ─ sqlglot guard ─ plan check ─ DuckDB read-only
              │                └─ refusals and SQL errors go back to the model to fix
              └─ make_chart  ─ the model picks columns, our code builds the figure
```

| File | Role |
| --- | --- |
| [agent.py](../src/carrefour_receipts_api/assistant/agent.py) | agent, tools, conversation, error messages |
| [grounding.py](../src/carrefour_receipts_api/assistant/grounding.py) | schema card, metric definitions, example queries |
| [sql_guard.py](../src/carrefour_receipts_api/assistant/sql_guard.py) | static allowlist: one `SELECT` over `main.{fct_,dim_,int_,mart_}` |
| [read_only_runner.py](../src/carrefour_receipts_api/assistant/read_only_runner.py) | execution, timeout, physical-plan check |
| [mcp_server.py](../src/carrefour_receipts_api/assistant/mcp_server.py) | the same data for other MCP clients |
| [charts.py](../src/carrefour_receipts_api/assistant/charts.py) | Plotly figures |

The loyalty card number lives in the same DuckDB file (`raw.*`, `stg_*`), so three
independent barriers protect it: the static guard, a connection that cannot write or reach
files and network, and a check of the tables DuckDB's own planner is about to scan.

## From Claude Code or Claude Desktop (MCP)

A local MCP server gives any MCP client the same data, without the dashboard. It holds no
model: the client brings its own. Two read-only tools, behind the same three barriers:

- `describe_data`: tables, metric definitions, period covered, example queries;
- `run_sql`: one `SELECT`, up to 200 rows returned.

Claude Code, from this directory:

```bash
claude mcp add --scope user carrefour -- "$(which uv)" --directory "$PWD" run --extra mcp python -m carrefour_receipts_api.assistant.mcp_server
```

`--scope user` loads the server in every session. To have it only when you ask, skip that
command, put the `mcpServers` block below in `data/mcp.json` and start
`claude --mcp-config data/mcp.json`: the server stops with the session.

Claude Desktop, in `claude_desktop_config.json` (absolute paths, `which uv` gives the first):

```json
{
  "mcpServers": {
    "carrefour": {
      "command": "/path/to/uv",
      "args": ["--directory", "/path/to/carrefour_receipts", "run", "--extra", "mcp",
               "python", "-m", "carrefour_receipts_api.assistant.mcp_server"]
    }
  }
}
```

Claude Desktop starts its servers when it opens and has no on-demand mode: remove the
block to stop that.

The client starts the server itself, with no network port, and the database is open only
during a call, so `make build` is not blocked. Results go to the client's model provider,
and **the conversation may hold other connectors** (mail, web): the server asks the model not
to pass your data on, which is an instruction, not a barrier. The 40-question score above
was measured on the dashboard assistant, not on this server. No charts.

## Why Pydantic AI

Vanna, used previously, was archived on 29 March 2026. The replacement had to run the same
agent on a Claude subscription *and* on any API.

| Option | Verdict |
| --- | --- |
| **Pydantic AI** | Chosen: `claude-agent:` and API providers behind one interface, MIT, typed tools |
| WrenAI | Strong semantic layer, but its Pydantic integration pins `<2`, which has no subscription mode, and rejecting tables outside the model is off by default |
| nao | A complete application with bring-your-own-key, not a library to embed |
| Claude Agent SDK alone | Claude only |

These verdicts come from each project's documentation, not from a side-by-side benchmark.
[tools/eval_assistant.py](../tools/eval_assistant.py) makes one possible: it grades results,
not SQL text.
