# AGENTS.md — Crush Exporter

## Project Overview

A single-module Python CLI tool that exports [Crush](https://github.com/collinpfeifer/crush) CLI conversation history from its SQLite database (`~/.crush/crush.db`) to Markdown, JSON, or HTML. Zero external dependencies — stdlib only.

## Essential Commands

```bash
# Install (requires uv)
uv sync

# List sessions
uv run crush-export --list

# Export specific / recent / all sessions
uv run crush-export --extract <session-id>
uv run crush-export --recent 5
uv run crush-export --all

# Format & output options
uv run crush-export --format json|html|markdown --output ~/backups --all

# Custom database path
uv run crush-export --db /path/to/crush.db --list
```

There is no test suite, linter config, CI pipeline, or Makefile.

## Architecture

Everything lives in **one file**: `crush_exporter/cli.py`.

- **`CrushExporter`** class — opens SQLite connection, queries `sessions` and `messages` tables, exports to 3 formats. Constructed with an optional `db_path` (defaults to `~/.crush/crush.db`). Raises `FileNotFoundError` if DB missing.
- **`main()`** — argparse CLI entry point. Dispatches to list/extract/recent/all modes. Registered as `crush-export` console script.

`__init__.py` re-exports `CrushExporter` and sets `__version__`.

### Build & packaging

Uses `pyproject.toml` with hatchling backend. Managed with `uv` — no `setup.py`, no `requirements.txt`.

The tool reads from Crush's `crush.db` SQLite database:

| Table | Columns queried | Notes |
|---|---|---|
| `sessions` | `id`, `title`, `message_count`, `prompt_tokens`, `completion_tokens`, `cost`, `created_at`, `updated_at` | Timestamps are **Unix epochs** (integers), not ISO strings |
| `messages` | `id`, `role`, `parts`, `model`, `created_at`, `finished_at`, `provider` | Filtered by `session_id` (FK) |

The README also mentions `files` and `read_files` tables, but the code does **not** query them.

### Data flow

1. CLI parses args → creates `CrushExporter` (opens SQLite connection)
2. `get_sessions(limit)` returns session metadata sorted by `created_at DESC`
3. `get_messages(session_id)` returns messages for one session sorted by `created_at ASC`
4. Export method (`export_session_to_markdown`/`json`/`html`) formats the data
5. `export_session()` orchestrates lookup + format + writes file to disk

## Key Conventions & Gotchas

- **`parts` is JSON-in-SQLite**: The `messages.parts` column stores a JSON-encoded string of part objects. The code calls `json.loads()` on it and handles `type` fields: `text`, `tool_use`, `tool_result`, `image`. Falls back to raw string on `JSONDecodeError`.
- **`LIMIT` is f-string interpolated** in `get_sessions()` rather than parameterized (`?`), because SQLite doesn't support parameterized `LIMIT`. The value comes from argparse as `int`, so injection is not a practical concern.
- **`finished_at` can be NULL**: The JSON exporter checks for it; the Markdown exporter doesn't use it.
- **Filename sanitization**: `export_session()` strips non-alphanumeric chars from session title for the output filename, truncates to 50 chars, and appends the first 8 chars of the session UUID.
- **Console script name is `crush-export`** (hyphen), not `crush_exporter` (underscore). The module invocation is `python3 -m crush_exporter.cli`.
- **No external dependencies**: All imports are stdlib.
- **Python ≥3.8 required**.
