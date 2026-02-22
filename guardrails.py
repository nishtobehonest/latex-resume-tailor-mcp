"""
guardrails.py — Post-LLM safety validation (Phase 5)

Why two layers?
  Layer 1 (prompts.py): tells Claude the rules BEFORE it generates output.
  Layer 2 (this file):  verifies the rules AFTER we receive the output.

  A model can misunderstand, hallucinate, or ignore instructions.
  We don't rely on self-reporting alone — we check the work ourselves.

This module has one public function: validate_response().
It takes the parsed LLM response + the original resume text,
runs 5 deterministic checks, and returns the response with an added
"validation" key: { "passed": bool, "issues": [...] }

The checks are intentionally strict. A false positive (flagging a safe change)
is far less damaging than a false negative (missing a hallucinated fact).
"""

import re


def validate_response(parsed: dict, original_resume: str) -> dict:
    """Run 5 safety checks on the LLM's tailoring response.

    Mutates and returns the parsed dict with a new top-level key:
      "validation": { "passed": bool, "issues": [str, ...] }

    Args:
        parsed:          The dict parsed from Claude's JSON response.
        original_resume: The raw LaTeX resume text the user provided.
    """
    issues = []

    # ------------------------------------------------------------------
    # Check 1: Trust-but-verify — model's own new_claims list should be empty.
    # If Claude admitted to adding new facts, surface that immediately.
    # ------------------------------------------------------------------
    new_claims = parsed.get("guardrails_report", {}).get("new_claims", [])
    if new_claims:
        issues.append(
            f"Model self-reported {len(new_claims)} new claim(s): {new_claims}"
        )

    # ------------------------------------------------------------------
    # Check 2: No metrics should have been removed.
    # Quantifiable impact is the most valuable thing in a resume bullet.
    # ------------------------------------------------------------------
    removed_metrics = parsed.get("guardrails_report", {}).get("removed_metrics", [])
    if removed_metrics:
        issues.append(
            f"Model self-reported {len(removed_metrics)} removed metric(s): {removed_metrics}"
        )

    # ------------------------------------------------------------------
    # Check 3: Every "before" string must exist verbatim in the original resume.
    # If it doesn't, the model invented the source text — that's a hallucination.
    # We normalize whitespace before comparing to tolerate minor spacing diffs.
    # ------------------------------------------------------------------
    normalized_resume = " ".join(original_resume.split())

    for change in parsed.get("bullet_changes", []):
        before = change.get("before", "")
        normalized_before = " ".join(before.split())
        if normalized_before and normalized_before not in normalized_resume:
            issues.append(
                f"'before' text not found in original resume "
                f"(possible hallucination): «{before[:80]}»"
            )

    # ------------------------------------------------------------------
    # Check 4: LaTeX commands must be preserved.
    # Extract all \commands from "before" and confirm they all appear in "after".
    # A missing \textbf or \resumeItem means formatting was silently corrupted.
    # ------------------------------------------------------------------
    for change in parsed.get("bullet_changes", []):
        before_cmds = set(re.findall(r"\\[a-zA-Z]+", change.get("before", "")))
        after_cmds = set(re.findall(r"\\[a-zA-Z]+", change.get("after", "")))
        dropped = before_cmds - after_cmds
        if dropped:
            issues.append(
                f"LaTeX command(s) dropped in a bullet change: {sorted(dropped)}"
            )

    # ------------------------------------------------------------------
    # Check 5: Word count delta — no bullet should grow by more than 50%.
    # A bullet that doubles in length is likely stuffed with keywords, not refined.
    # ------------------------------------------------------------------
    for change in parsed.get("bullet_changes", []):
        before_words = len(change.get("before", "").split())
        after_words = len(change.get("after", "").split())
        if before_words > 0 and after_words > before_words * 1.5:
            issues.append(
                f"Bullet grew by more than 50% "
                f"({before_words} → {after_words} words): «{change.get('before', '')[:60]}»"
            )

    # ------------------------------------------------------------------
    # Attach the validation result to the response dict and return it.
    # Callers check parsed["validation"]["passed"] to know if it's safe.
    # ------------------------------------------------------------------
    parsed["validation"] = {
        "passed": len(issues) == 0,
        "issues": issues,
    }
    return parsed
