# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

**Install dependencies:**
```bash
uv sync
```

**Run the MCP server (for development/inspection via MCP Inspector):**
```bash
uv run mcp dev server.py
```

**Run the standalone client (smoke test that spawns the server and calls `hello`):**
```bash
uv run python client.py
```

**Run guardrail unit tests (offline, no API key needed):**
```bash
uv run python test_guardrails.py
```

Requires `ANTHROPIC_API_KEY` in a `.env` file at the repo root for any tool call that hits the Anthropic API.

## Architecture

This is a single-tool MCP server that wraps Claude Sonnet to produce structured resume-tailoring diffs. The four source files divide responsibilities cleanly:

- **[server.py](server.py)** — MCP server entry point. Registers two tools (`hello`, `tailor_resume`) via `FastMCP`. The `tailor_resume` tool calls the Anthropic API, defensively strips markdown fences from the response, parses JSON, then delegates to `guardrails.py`.

- **[prompts.py](prompts.py)** — Contains `TAILOR_SYSTEM_PROMPT`, the only system prompt. This is intentionally isolated because it is the most frequently iterated piece. Editing it and restarting the server is the primary tuning loop.

- **[guardrails.py](guardrails.py)** — `validate_response(parsed, original_resume)` runs 5 deterministic checks after every LLM call and appends a `"validation"` key to the response dict. The checks are: self-reported new claims, self-reported removed metrics, fabricated `before` text (not found verbatim in original resume), dropped LaTeX commands, and >50% word-count growth in a bullet.

- **[test_guardrails.py](test_guardrails.py)** — One test per guardrail check. Tests are pure Python with no dependencies on the Anthropic API.

**Two-layer safety design:** `prompts.py` constrains what Claude generates (pre-LLM); `guardrails.py` verifies the output after the fact (post-LLM). When modifying either layer, test both together.

**Transport:** The server communicates over `stdio` (JSON-RPC). `client.py` demonstrates how this works programmatically; in production, Claude Desktop spawns the server as a subprocess.

**Output contract:** `tailor_resume` always returns a JSON string with keys: `jd_keywords`, `gap_summary`, `bullet_changes`, `skills_changes`, `guardrails_report`, `validation`. If parsing fails, it returns `{"error": ..., "raw_response": ...}` instead of raising.
