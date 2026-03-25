"""Reframe selected CV content using Claude."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

import anthropic

from src.config import ANTHROPIC_API_KEY, MODEL
from src.models import Archetype, JobAnalysis, MasterCV
from src.selector import SelectedContent

logger = logging.getLogger(__name__)


@dataclass
class ReframedContent:
    """Content after reframing for a specific role."""

    summary: str = ""
    reframed_bullets: dict[str, list[str]] = field(default_factory=dict)
    cover_letter_paragraphs: list[str] = field(default_factory=list)


_REFRAME_RULES = """\
You are reframing CV bullet points for a specific role. RULES:
- Reframe for emphasis only. Do NOT add skills, results, or claims not in the original.
- Preserve all numbers, dates, team sizes, and dollar amounts exactly.
- Do not use inflated language (visionary, world-class, cutting-edge).
- The candidate has an unusual career arc (music -> creative tech -> urban \
science -> government ops -> AI research). This is a feature, not a bug. \
Don't smooth it over.
- Be concrete and specific. Every bullet should contain a verb, an action, \
and a result.
- Return valid JSON only. No markdown fences, no commentary outside the JSON."""


def _build_reframe_prompt(
    selected: SelectedContent,
    archetype: Archetype,
    job_analysis: JobAnalysis,
) -> str:
    """Build a single prompt to reframe all selected bullets in one call."""
    # Collect all bullets that need reframing (skip those with pre-written variants)
    bullets_to_reframe: dict[str, list[dict[str, str]]] = {}
    pre_written: dict[str, list[str]] = {}

    for exp_id, bullets in selected.selected_bullets.items():
        to_reframe = []
        pre = []
        for bullet in bullets:
            if archetype.name in bullet.variants:
                pre.append(bullet.variants[archetype.name])
            else:
                to_reframe.append({"id": bullet.id, "text": bullet.text})
        if to_reframe:
            bullets_to_reframe[exp_id] = to_reframe
        if pre:
            pre_written[exp_id] = pre

    prompt = f"""\
Target role: {job_analysis.role_title} at {job_analysis.company_name}
Archetype: {archetype.display_name}
Tone guidance: {archetype.tone_guidance.strip()}

Reframe the following bullet points for this role. Return a JSON object with \
this exact structure:

{{
  "reframed_bullets": {{
    "<experience_id>": ["reframed bullet 1", "reframed bullet 2", ...]
  }}
}}

Bullets to reframe (grouped by experience entry ID):
"""

    for exp_id, bullets in bullets_to_reframe.items():
        # Find the experience entry for context
        entry = next(
            (e for e in selected.experience_entries if e.id == exp_id),
            None,
        )
        entry_label = f"{entry.title} at {entry.org}" if entry else exp_id
        prompt += f"\n## {exp_id} ({entry_label})\n"
        for b in bullets:
            prompt += f"- [{b['id']}] {b['text']}\n"

    return prompt, bullets_to_reframe, pre_written


def _build_summary_prompt(
    master_cv: MasterCV,
    archetype: Archetype,
    job_analysis: JobAnalysis,
) -> str:
    """Build prompt for generating a tailored summary paragraph."""
    # Use existing summary as a starting point if available
    existing = master_cv.summaries.get(archetype.name, "")
    existing_note = ""
    if existing:
        existing_note = f"""
Here is an existing summary for reference (you may adapt it but do not copy verbatim):
{existing.strip()}
"""

    return f"""\
Write a 2-3 sentence professional summary for a CV targeting the role of \
{job_analysis.role_title} at {job_analysis.company_name}.

Candidate background:
- Name: {master_cv.meta.name}
- Current tagline: {master_cv.meta.tagline}
- Career arc: music performance/production -> creative technology -> \
urban informatics/data science -> government operations -> AI/ML research
- Current focus: LLM evaluation, epistemic alignment, applied ML
{existing_note}
Archetype: {archetype.display_name}
Tone: {archetype.tone_guidance.strip()}

{_REFRAME_RULES}

Return ONLY the summary text, no JSON wrapping, no quotes around it."""


def _build_cover_letter_prompt(
    master_cv: MasterCV,
    archetype: Archetype,
    job_analysis: JobAnalysis,
) -> str:
    """Build prompt for generating cover letter paragraphs."""
    structure_desc = "\n".join(
        f"  {i+1}. {list(s.keys())[0]}: {list(s.values())[0]}"
        for i, s in enumerate(archetype.cover_letter.structure)
    )

    return f"""\
Write cover letter body paragraphs for a {job_analysis.role_title} role at \
{job_analysis.company_name}.

Candidate: {master_cv.meta.name}
Career arc: music -> creative tech -> urban science -> government ops -> AI research
Current focus: LLM evaluation, epistemic alignment, applied ML

Company context: {job_analysis.company_context}

Paragraph structure:
{structure_desc}

Tone: {archetype.cover_letter.tone}
Max paragraphs: {archetype.cover_letter.max_paragraphs}

{_REFRAME_RULES}

Return a JSON array of paragraph strings:
["paragraph 1 text", "paragraph 2 text", ...]"""


def reframe_content(
    selected: SelectedContent,
    master_cv: MasterCV,
    job_analysis: JobAnalysis,
    archetype: Archetype,
) -> ReframedContent:
    """Reframe selected content for the target role using Claude.

    For bullets with pre-written archetype variants, uses those directly.
    For all other bullets, sends a single batch call to Claude.
    Also generates a tailored summary and cover letter paragraphs.

    Args:
        selected: The content selected by the selector.
        master_cv: The full master CV (for context).
        job_analysis: Structured analysis of the target job.
        archetype: The matched archetype.

    Returns:
        A ``ReframedContent`` with reframed bullets, summary, and cover letter.
    """
    if not ANTHROPIC_API_KEY:
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not set. Add it to your .env file."
        )

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    result = ReframedContent()

    # --- Reframe bullets ---
    reframe_prompt, bullets_to_reframe, pre_written = _build_reframe_prompt(
        selected, archetype, job_analysis
    )

    # Start with pre-written variants
    for exp_id, texts in pre_written.items():
        result.reframed_bullets.setdefault(exp_id, []).extend(texts)

    # Send remaining bullets to Claude in a single call
    if bullets_to_reframe:
        logger.info(
            "Reframing %d bullet groups with Claude",
            len(bullets_to_reframe),
        )

        response = client.messages.create(
            model=MODEL,
            max_tokens=4096,
            system=_REFRAME_RULES,
            messages=[{"role": "user", "content": reframe_prompt}],
        )

        raw_text = response.content[0].text.strip()
        # Strip markdown fences if present
        if raw_text.startswith("```"):
            raw_text = raw_text.split("\n", 1)[1]
            if raw_text.endswith("```"):
                raw_text = raw_text.rsplit("```", 1)[0]
            raw_text = raw_text.strip()

        try:
            reframed_data = json.loads(raw_text)
            reframed_map: dict[str, list[str]] = reframed_data.get(
                "reframed_bullets", reframed_data
            )
            for exp_id, texts in reframed_map.items():
                result.reframed_bullets.setdefault(exp_id, []).extend(texts)
            logger.info("Reframed bullets for %d entries", len(reframed_map))
        except (json.JSONDecodeError, AttributeError) as exc:
            logger.error(
                "Failed to parse reframed bullets JSON: %s\nRaw: %s",
                exc,
                raw_text[:500],
            )
            # Fallback: use original bullet text
            for exp_id, bullets in selected.selected_bullets.items():
                if exp_id not in result.reframed_bullets:
                    result.reframed_bullets[exp_id] = [b.text for b in bullets]
    else:
        logger.info("All bullets have pre-written variants; skipping reframe call")

    # --- Generate summary ---
    logger.info("Generating tailored summary")
    summary_prompt = _build_summary_prompt(master_cv, archetype, job_analysis)
    summary_response = client.messages.create(
        model=MODEL,
        max_tokens=512,
        messages=[{"role": "user", "content": summary_prompt}],
    )
    result.summary = summary_response.content[0].text.strip().strip('"')

    # --- Generate cover letter paragraphs ---
    logger.info("Generating cover letter paragraphs")
    cl_prompt = _build_cover_letter_prompt(master_cv, archetype, job_analysis)
    cl_response = client.messages.create(
        model=MODEL,
        max_tokens=4096,
        system=_REFRAME_RULES,
        messages=[{"role": "user", "content": cl_prompt}],
    )

    cl_raw = cl_response.content[0].text.strip()
    if cl_raw.startswith("```"):
        cl_raw = cl_raw.split("\n", 1)[1]
        if cl_raw.endswith("```"):
            cl_raw = cl_raw.rsplit("```", 1)[0]
        cl_raw = cl_raw.strip()

    try:
        paragraphs = json.loads(cl_raw)
        if isinstance(paragraphs, list):
            result.cover_letter_paragraphs = paragraphs
            logger.info("Generated %d cover letter paragraphs", len(paragraphs))
        else:
            logger.error("Cover letter response is not a list: %s", type(paragraphs))
            result.cover_letter_paragraphs = [str(paragraphs)]
    except json.JSONDecodeError as exc:
        logger.error(
            "Failed to parse cover letter JSON: %s\nRaw: %s",
            exc,
            cl_raw[:500],
        )
        # Fallback: treat the whole response as a single paragraph
        result.cover_letter_paragraphs = [cl_raw]

    return result
