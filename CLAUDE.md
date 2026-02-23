# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

**Install dependencies:**
```bash
uv sync
```

> **Annotation 1 — Why `uv sync` instead of `pip install`:** `uv` installs from `uv.lock`, a fully pinned lockfile, not from the version ranges in `pyproject.toml`. This means every developer and every environment gets identical package versions — no "works on my machine" drift. `pip install -r requirements.txt` without pinning produces environment drift over time. Treating the lockfile as the source of truth is the key design decision here, not the tool choice itself.

**Run the MCP server (for development/inspection via MCP Inspector):**
```bash
uv run mcp dev server.py
```

> **Annotation 2 — Why `mcp dev` not just `uv run server.py`:** `mcp dev` launches the MCP Inspector alongside the server — a local web UI where you can call `tailor_resume` interactively with real inputs and see the full JSON response immediately. This is the primary iteration loop for `prompts.py`: edit the system prompt, restart with `mcp dev`, test end-to-end in ~30 seconds. Running `server.py` directly gives you no way to interact with the tools without a connected client.

**Run the standalone client (smoke test that spawns the server and calls `hello`):**
```bash
uv run python client.py
```

**Run guardrail unit tests (offline, no API key needed):**
```bash
uv run python test_guardrails.py
```

> **Annotation 3 — Why the guardrail tests are offline:** The 5 checks in `guardrails.py` are deterministic Python functions — they do not call any LLM. This was an explicit architectural decision: by keeping validation logic as pure functions, the tests run instantly in any environment (CI, a machine without an API key, offline). If the guardrails required a live Claude call to verify, developers would skip running them. Fast tests get run; slow tests get skipped. The offline-testability is a direct consequence of the two-layer design.

Requires `ANTHROPIC_API_KEY` in a `.env` file at the repo root for any tool call that hits the Anthropic API.

## Architecture

This is a single-tool MCP server that wraps Claude Sonnet to produce structured resume-tailoring diffs. The four source files divide responsibilities cleanly:

- **[server.py](server.py)** — MCP server entry point. Registers two tools (`hello`, `tailor_resume`) via `FastMCP`. The `tailor_resume` tool calls the Anthropic API, defensively strips markdown fences from the response, parses JSON, then delegates to `guardrails.py`.

- **[prompts.py](prompts.py)** — Contains `TAILOR_SYSTEM_PROMPT`, the only system prompt. This is intentionally isolated because it is the most frequently iterated piece. Editing it and restarting the server is the primary tuning loop.

- **[guardrails.py](guardrails.py)** — `validate_response(parsed, original_resume)` runs 5 deterministic checks after every LLM call and appends a `"validation"` key to the response dict. The checks are: self-reported new claims, self-reported removed metrics, fabricated `before` text (not found verbatim in original resume), dropped LaTeX commands, and >50% word-count growth in a bullet.

- **[test_guardrails.py](test_guardrails.py)** — One test per guardrail check. Tests are pure Python with no dependencies on the Anthropic API.

**Two-layer safety design:** `prompts.py` constrains what Claude generates (pre-LLM); `guardrails.py` verifies the output after the fact (post-LLM). When modifying either layer, test both together.

> **Annotation 4 — Why two layers instead of trusting the prompt alone:** A system prompt is an instruction to a language model, not a contract. The model can misread, partially follow, or ignore instructions — especially on edge cases like unusual resume formats or very long job descriptions. The deterministic checks in `guardrails.py` are not redundant with `prompts.py`; they catch what the prompt fails to prevent. The principle: the prompt handles the common case, the guardrails handle the model's failure modes. This is the same reason aircraft have both autopilot and manual override — you don't rely solely on a probabilistic system for safety-critical outcomes.

**Transport:** The server communicates over `stdio` (JSON-RPC). `client.py` demonstrates how this works programmatically; in production, Claude Desktop spawns the server as a subprocess.

**Output contract:** `tailor_resume` always returns a JSON string with keys: `jd_keywords`, `gap_summary`, `bullet_changes`, `skills_changes`, `guardrails_report`, `validation`. If parsing fails, it returns `{"error": ..., "raw_response": ...}` instead of raising.

> **Annotation 5 — Why return a JSON string (not a Python dict) and why the structured error fallback:** The MCP protocol delivers tool results as strings — there is no native dict type at the transport boundary. Returning a JSON string means any MCP client can parse the result without knowing Python internals. The error fallback (`{"error": ..., "raw_response": ...}`) is equally important: if Claude returns malformed JSON, raising an exception would crash the tool call silently in some MCP clients, ending the session. Returning a structured error instead keeps the session alive, surfaces the raw model output for debugging, and lets the user or Claude Desktop decide what to do next.
