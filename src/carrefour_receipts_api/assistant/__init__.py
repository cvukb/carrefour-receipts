"""Natural-language assistant (Pydantic AI text-to-SQL) over the DuckDB marts.

Answers questions by generating SQL, running it **read-only** against the analytical
layer (never the raw PII tables) and optionally charting the result. The same agent runs
on a Claude subscription, a paid API or a local model. See ``docs/assistant.md``.
"""
