"""Analyze a job posting with Claude to extract structured signals."""

from __future__ import annotations

import json
import logging

import anthropic

from src.config import ANTHROPIC_API_KEY, MODEL
from src.models import Archetype, JobAnalysis

logger = logging.getLogger(__name__)

# Tool definition that forces Claude to return structured output
_ANALYSIS_TOOL = {
    "name": "submit_job_analysis",
    "description": (
        "Submit the structured analysis of a job posting. "
        "Call this tool exactly once with your full analysis."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "matched_archetype": {
                "type": "string",
                "description": "The archetype name that best fits this role.",
            },
            "confidence": {
                "type": "number",
                "minimum": 0.0,
                "maximum": 1.0,
                "description": "Confidence in the archetype match (0-1).",
            },
            "extracted_requirements": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Key requirements extracted from the posting.",
            },
            "skill_signals": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Technical skills mentioned or implied. Use lowercase, "
                    "hyphenated identifiers (e.g. 'python', 'ml-ops', 'llm-evaluation')."
                ),
            },
            "domain_signals": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Domain areas relevant to the role. Use the canonical domain "
                    "names: ai-ml, urban, environment, operations, policy, "
                    "international-development, education."
                ),
            },
            "theme_priorities": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Themes to emphasize, ordered by importance. "
                    "E.g. research, technical, leadership, stakeholder, teaching."
                ),
            },
            "company_name": {
                "type": "string",
                "description": "Name of the hiring organization.",
            },
            "company_context": {
                "type": "string",
                "description": (
                    "Brief context about the company/org relevant to "
                    "personalizing a cover letter (mission, culture, recent work)."
                ),
            },
            "role_title": {
                "type": "string",
                "description": "The exact role title from the posting.",
            },
            "role_level": {
                "type": "string",
                "description": (
                    "Seniority level: entry, mid, senior, staff, principal, "
                    "director, or vp."
                ),
            },
            "fit_score": {
                "type": "integer",
                "minimum": 0,
                "maximum": 100,
                "description": (
                    "How well the candidate (ML researcher with background in "
                    "music, creative tech, urban science, government ops, and "
                    "AI research) fits this role. Be honest and grounded."
                ),
            },
            "fit_reasoning": {
                "type": "string",
                "description": (
                    "Honest assessment of fit — strengths, gaps, and risks. "
                    "Do not oversell the match."
                ),
            },
        },
        "required": [
            "matched_archetype",
            "confidence",
            "extracted_requirements",
            "skill_signals",
            "domain_signals",
            "theme_priorities",
            "company_name",
            "company_context",
            "role_title",
            "role_level",
            "fit_score",
            "fit_reasoning",
        ],
    },
}


def _build_system_prompt(archetypes: dict[str, Archetype]) -> str:
    """Build the system prompt describing available archetypes."""
    archetype_descriptions = "\n".join(
        f"- **{a.name}** ({a.display_name}): {a.description.strip()}"
        for a in archetypes.values()
    )

    return f"""\
You are analyzing a job posting to determine how to tailor a CV for a specific \
candidate. The candidate has an unusual career arc: music performance and \
production → creative technology → urban informatics / data science → \
government operations → AI/ML research. They are currently focused on LLM \
evaluation, epistemic alignment, and applied ML.

Your job is to:
1. Identify the role type, required skills, and domain signals from the posting.
2. Match the role to the best-fitting archetype from the list below.
3. Extract company context useful for cover letter personalization.
4. Score the candidate's fit (0-100) with honest reasoning about strengths \
   and gaps. Be grounded — do not oversell the match.

Available archetypes:
{archetype_descriptions}

Use the submit_job_analysis tool to return your structured analysis. \
Call the tool exactly once."""


def analyze_job_posting(
    posting_text: str,
    archetypes: dict[str, Archetype],
) -> JobAnalysis:
    """Analyze a job posting using Claude and return structured signals.

    Args:
        posting_text: The full text of the job posting.
        archetypes: All available archetypes, keyed by name.

    Returns:
        A ``JobAnalysis`` with matched archetype, skills, domains, and fit score.

    Raises:
        RuntimeError: If Claude does not return a tool_use response.
        anthropic.APIError: On API failures.
    """
    if not ANTHROPIC_API_KEY:
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not set. Add it to your .env file."
        )

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    logger.info("Analyzing job posting (%d chars) with model %s", len(posting_text), MODEL)

    response = client.messages.create(
        model=MODEL,
        max_tokens=2048,
        system=_build_system_prompt(archetypes),
        tools=[_ANALYSIS_TOOL],
        tool_choice={"type": "tool", "name": "submit_job_analysis"},
        messages=[
            {
                "role": "user",
                "content": (
                    "Analyze this job posting and submit your structured analysis.\n\n"
                    f"---\n{posting_text}\n---"
                ),
            }
        ],
    )

    # Extract the tool_use block
    for block in response.content:
        if block.type == "tool_use" and block.name == "submit_job_analysis":
            tool_input: dict = block.input  # type: ignore[assignment]
            logger.info(
                "Analysis complete: archetype=%s, confidence=%.2f, fit_score=%d",
                tool_input.get("matched_archetype"),
                tool_input.get("confidence", 0),
                tool_input.get("fit_score", 0),
            )
            logger.debug("Full analysis payload: %s", json.dumps(tool_input, indent=2))
            return JobAnalysis.model_validate(tool_input)

    raise RuntimeError(
        "Claude did not return a submit_job_analysis tool call. "
        f"Response content types: {[b.type for b in response.content]}"
    )
