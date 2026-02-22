"""
test_guardrails.py — Unit tests for the guardrails module (Phase 5)

These tests are fully offline — no API calls, no .env needed.
Each test targets exactly one check in guardrails.py.

Run with:
  uv run python test_guardrails.py

Design rule: one test = one failure mode.
If a test fails, you know exactly which guardrail broke and why.
"""

from guardrails import validate_response


# ---------------------------------------------------------------------------
# Helper: build a minimal valid response dict so each test only changes
# the one thing it's testing. DRY baseline, surgical mutations.
# ---------------------------------------------------------------------------

def base_response(resume_text: str, before: str, after: str) -> tuple[dict, str]:
    """Return (response_dict, original_resume) for a single bullet change."""
    response = {
        "jd_keywords": ["Python"],
        "gap_summary": "None",
        "bullet_changes": [
            {
                "section": "Acme Corp / Data Engineer",
                "before": before,
                "after": after,
                "rationale": "Test change",
            }
        ],
        "skills_changes": {"before": None, "after": None, "rationale": None},
        "guardrails_report": {
            "new_claims": [],
            "removed_metrics": [],
            "formatting_changes": [],
        },
    }
    return response, resume_text


# ---------------------------------------------------------------------------
# Test 1: Clean change — all checks should pass
# ---------------------------------------------------------------------------

def test_clean_change_passes():
    """A well-formed, safe bullet change should produce validation.passed = True."""
    resume = r"\resumeItem{Built pipeline tooling that reduced processing time by 35\%}"
    before = r"\resumeItem{Built pipeline tooling that reduced processing time by 35\%}"
    after  = r"\resumeItem{Built data pipeline tooling that reduced ETL processing time by 35\%}"

    result = validate_response(*base_response(resume, before, after))

    assert result["validation"]["passed"] is True, (
        f"Expected clean change to pass. Issues: {result['validation']['issues']}"
    )
    print("PASS: test_clean_change_passes")


# ---------------------------------------------------------------------------
# Test 2: Check 1 — model self-reported a new claim
# ---------------------------------------------------------------------------

def test_self_reported_new_claim_fails():
    """If the model admits to a new claim, validation must fail."""
    resume = r"\resumeItem{Built pipeline tooling that reduced time by 35\%}"
    before = r"\resumeItem{Built pipeline tooling that reduced time by 35\%}"
    after  = r"\resumeItem{Built pipeline tooling that reduced time by 35\%}"

    response, _ = base_response(resume, before, after)
    response["guardrails_report"]["new_claims"] = ["Added 'cross-functional' without evidence"]

    result = validate_response(response, resume)

    assert result["validation"]["passed"] is False
    assert any("new claim" in i for i in result["validation"]["issues"])
    print("PASS: test_self_reported_new_claim_fails")


# ---------------------------------------------------------------------------
# Test 3: Check 2 — model self-reported a removed metric
# ---------------------------------------------------------------------------

def test_self_reported_removed_metric_fails():
    """If the model admits to removing a metric, validation must fail."""
    resume = r"\resumeItem{Increased revenue by 40\%}"
    before = r"\resumeItem{Increased revenue by 40\%}"
    after  = r"\resumeItem{Increased revenue through optimization}"  # metric stripped

    response, _ = base_response(resume, before, after)
    response["guardrails_report"]["removed_metrics"] = ["40%"]

    result = validate_response(response, resume)

    assert result["validation"]["passed"] is False
    assert any("removed metric" in i for i in result["validation"]["issues"])
    print("PASS: test_self_reported_removed_metric_fails")


# ---------------------------------------------------------------------------
# Test 4: Check 3 — "before" text is not in the original resume (hallucination)
# ---------------------------------------------------------------------------

def test_fabricated_before_text_fails():
    """If the 'before' bullet doesn't appear in the resume, it's hallucinated."""
    resume = "Built a dashboard for internal reporting"
    before = "Led a team of 10 engineers to build a distributed system"  # NOT in resume
    after  = "Led a cross-functional team of 10 engineers"

    result = validate_response(*base_response(resume, before, after))

    assert result["validation"]["passed"] is False
    assert any("not found in original" in i for i in result["validation"]["issues"])
    print("PASS: test_fabricated_before_text_fails")


# ---------------------------------------------------------------------------
# Test 5: Check 4 — LaTeX command dropped in the rewrite
# ---------------------------------------------------------------------------

def test_latex_command_dropped_fails():
    r"""If \textbf is in 'before' but missing from 'after', flag it."""
    resume = r"\resumeItem{\textbf{Reduced} latency by 40\%}"
    before = r"\resumeItem{\textbf{Reduced} latency by 40\%}"
    after  = r"\resumeItem{Reduced latency by 40\%}"  # \textbf dropped

    result = validate_response(*base_response(resume, before, after))

    assert result["validation"]["passed"] is False
    assert any("LaTeX command" in i for i in result["validation"]["issues"])
    print(r"PASS: test_latex_command_dropped_fails")


# ---------------------------------------------------------------------------
# Test 6: Check 5 — bullet grew by more than 50%
# ---------------------------------------------------------------------------

def test_excessive_word_growth_fails():
    """A bullet that expands by more than 50% is likely keyword-stuffed."""
    resume = r"\resumeItem{Built a pipeline}"  # 4 words
    before = r"\resumeItem{Built a pipeline}"
    # 10 words in after — 150% growth, over the 50% limit
    after  = r"\resumeItem{Built a scalable distributed data pipeline using Python and Apache Spark}"

    result = validate_response(*base_response(resume, before, after))

    assert result["validation"]["passed"] is False
    assert any("50%" in i for i in result["validation"]["issues"])
    print("PASS: test_excessive_word_growth_fails")


# ---------------------------------------------------------------------------
# Run all tests
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    test_clean_change_passes()
    test_self_reported_new_claim_fails()
    test_self_reported_removed_metric_fails()
    test_fabricated_before_text_fails()
    test_latex_command_dropped_fails()
    test_excessive_word_growth_fails()
    print("\nAll 6 guardrail tests passed.")
