"""
server.py — Resume Tailor MCP Server

This file is the "kitchen" in our restaurant analogy.
It exposes two tools via the MCP protocol:

  hello          — health check, always here so we can confirm the server is alive
  tailor_resume  — the real thing: takes a JD + LaTeX resume, returns a structured
                   JSON diff of suggested changes (before/after bullets, skills,
                   keyword analysis, gap summary, guardrails report)

How it works end-to-end:
  Client (Claude Desktop or client.py) spawns this server as a subprocess.
  They exchange JSON-RPC messages over stdin/stdout.
  When tailor_resume is called, we forward the inputs to Claude (Anthropic API)
  with a carefully constrained system prompt, parse the JSON response,
  and return it back to the client.

Phase history:
  Phase 1 — hello tool only
  Phase 3 — tailor_resume added (you are here)
  Phase 5 — guardrails validation added
"""

import json

from anthropic import Anthropic
from anthropic.types import TextBlock
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

from guardrails import validate_response
from prompts import TAILOR_SYSTEM_PROMPT

# Load ANTHROPIC_API_KEY from .env before anything else runs
load_dotenv()

# The MCP server instance — "resume-tailor" is the name clients will see
mcp = FastMCP("resume-tailor")

# Anthropic client — reads ANTHROPIC_API_KEY from environment automatically
# Initialized once at module level (this is a single-process stdio server, so that's fine)
anthropic_client = Anthropic()


# ---------------------------------------------------------------------------
# Tool 1: hello — health check
# ---------------------------------------------------------------------------

@mcp.tool()
def hello(name: str) -> str:
    """Say hello — a health check tool. Always kept so we can confirm the server is alive."""
    return f"Hello, {name}! The Resume Tailor server is alive."


# ---------------------------------------------------------------------------
# Tool 2: tailor_resume — the core feature
# ---------------------------------------------------------------------------

@mcp.tool()
def tailor_resume(job_description: str, resume_content: str) -> str:
    """Tailor a LaTeX resume to match a job description.

    Sends both inputs to Claude with a constrained system prompt that enforces:
    - No hallucinated facts or metrics
    - LaTeX formatting preserved exactly
    - Only experience bullets and skills section modified
    - Structured JSON output with before/after diffs and a guardrails report

    Args:
        job_description: Full text of the job posting (paste directly)
        resume_content:  Full LaTeX source of the resume (paste directly)

    Returns:
        JSON string with keys: jd_keywords, gap_summary, bullet_changes,
        skills_changes, guardrails_report
    """

    # --- Call Claude with the constrained system prompt ---
    # The system prompt (in prompts.py) does the heavy lifting:
    # it tells Claude the rules, the output format, and what NOT to do.
    message = anthropic_client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        system=TAILOR_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": (
                    f"## Job Description\n\n{job_description}\n\n"
                    f"## Resume (LaTeX)\n\n{resume_content}"
                ),
            }
        ],
    )

    # Extract the text block — Claude may return multiple content blocks,
    # we want the first TextBlock (the JSON response we asked for)
    text_block = next(b for b in message.content if isinstance(b, TextBlock))
    raw = text_block.text

    # --- Strip markdown code fences if Claude added them ---
    # Despite being told "no markdown fences", models sometimes wrap JSON in ```json ... ```.
    # We strip that defensively so the parser always sees clean JSON.
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]       # drop the opening ```json line
        cleaned = cleaned.rsplit("```", 1)[0].strip()  # drop the closing ```

    # --- Validate the response is parseable JSON before returning ---
    # If Claude goes off-format, we surface the raw text so you can debug
    # rather than silently returning garbage.
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        return json.dumps(
            {
                "error": "Claude response was not valid JSON — check the prompt or model output",
                "raw_response": cleaned,
            },
            indent=2,
        )

    # Run guardrails: 5 deterministic checks on the LLM output.
    # Adds a "validation": { "passed": bool, "issues": [...] } key to the response.
    # If validation.passed is False, the issues list tells you exactly what failed.
    validated = validate_response(parsed, resume_content)
    return json.dumps(validated, indent=2)


if __name__ == "__main__":
    mcp.run(transport="stdio")
