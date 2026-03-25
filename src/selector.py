"""Deterministic scoring and selection of CV content."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from src.models import (
    Archetype,
    Award,
    Bullet,
    Experience,
    JobAnalysis,
    MasterCV,
    MentoringEntry,
    Publication,
    ServiceEntry,
    TeachingEntry,
)

logger = logging.getLogger(__name__)

# Impact multiplier mapping
_IMPACT_MULTIPLIER: dict[str, int] = {"high": 3, "medium": 2, "low": 1}

# Venue tier ordering (lower index = less prestigious)
_VENUE_TIER_ORDER: list[str] = [
    "workshop",
    "symposium",
    "notable",
    "top-venue",
    "journal",
]

# Award prestige ordering
_PRESTIGE_ORDER: list[str] = [
    "departmental",
    "institutional",
    "national",
    "international",
]


@dataclass
class SelectedContent:
    """Content selected from the master CV for a specific role."""

    selected_bullets: dict[str, list[Bullet]] = field(default_factory=dict)
    selected_publications: list[Publication] = field(default_factory=list)
    selected_awards: list[Award] = field(default_factory=list)
    selected_teaching: list[TeachingEntry] = field(default_factory=list)
    selected_mentoring: list[MentoringEntry] = field(default_factory=list)
    selected_service: list[ServiceEntry] = field(default_factory=list)
    experience_entries: list[Experience] = field(default_factory=list)


def _parse_range(range_str: str) -> tuple[int, int]:
    """Parse a 'min-max' range string into (min, max) ints."""
    parts = range_str.split("-")
    if len(parts) == 2:
        return int(parts[0]), int(parts[1])
    # Single number means exact count
    n = int(parts[0])
    return n, n


def score_bullet(
    bullet: Bullet,
    job_analysis: JobAnalysis,
    archetype: Archetype,
) -> float:
    """Score a single bullet against job requirements and archetype fit.

    Scoring algorithm:
        1. Base score: 10 if archetype name is in bullet's archetypes list, else 0
        2. Skill overlap: +2 per matching skill
        3. Domain overlap: +3 per match, multiplied by archetype domain_weight
        4. Theme alignment: +5 for first preferred_theme match, +3 for second, +1 for rest
        5. Impact multiplier: high=3, medium=2, low=1
        6. Final = (base + skill + domain + theme) * impact_multiplier
    """
    tags = bullet.tags
    rules = archetype.selection_rules

    # 1. Base score: archetype membership
    base = 10.0 if archetype.name in tags.archetypes else 0.0

    # 2. Skill overlap
    job_skills = {s.lower() for s in job_analysis.skill_signals}
    bullet_skills = {s.lower() for s in tags.skills}
    skill_score = 2.0 * len(job_skills & bullet_skills)

    # 3. Domain overlap with weights
    job_domains = {d.lower() for d in job_analysis.domain_signals}
    bullet_domains = {d.lower() for d in tags.domains}
    domain_score = 0.0
    for domain in job_domains & bullet_domains:
        weight = rules.domain_weights.get(domain, 1.0)
        domain_score += 3.0 * weight

    # 4. Theme alignment (positional bonus)
    preferred = [t.lower() for t in rules.preferred_themes]
    bullet_themes = {t.lower() for t in tags.themes}
    theme_score = 0.0
    for idx, theme in enumerate(preferred):
        if theme in bullet_themes:
            if idx == 0:
                theme_score += 5.0
            elif idx == 1:
                theme_score += 3.0
            else:
                theme_score += 1.0

    # 5. Impact multiplier
    impact_mult = _IMPACT_MULTIPLIER.get(tags.impact, 1)

    final = (base + skill_score + domain_score + theme_score) * impact_mult

    logger.debug(
        "Bullet %s: base=%.0f skill=%.0f domain=%.1f theme=%.0f "
        "impact=%s -> final=%.1f",
        bullet.id,
        base,
        skill_score,
        domain_score,
        theme_score,
        tags.impact,
        final,
    )

    return final


def _tier_at_or_above(value: str, minimum: str, order: list[str]) -> bool:
    """Check whether *value* is at or above *minimum* in the ordering."""
    try:
        return order.index(value) >= order.index(minimum)
    except ValueError:
        # Unknown tier — include it to be safe
        return True


def _select_bullets(
    experience: list[Experience],
    job_analysis: JobAnalysis,
    archetype: Archetype,
) -> tuple[dict[str, list[Bullet]], list[Experience]]:
    """Score and select bullets for each experience entry."""
    selected: dict[str, list[Bullet]] = {}
    included_entries: list[Experience] = []
    rules = archetype.selection_rules

    for entry in experience:
        tier = entry.tier
        range_str = rules.bullets_per_job.get(tier, "0-0")
        min_count, max_count = _parse_range(range_str)

        if max_count == 0:
            logger.debug("Skipping %s (tier=%s, max=0)", entry.id, tier)
            continue

        # Score all bullets for this entry
        scored = [
            (score_bullet(b, job_analysis, archetype), b)
            for b in entry.bullets
        ]
        scored.sort(key=lambda x: x[0], reverse=True)

        # Filter by min_impact
        min_impact_level = _IMPACT_MULTIPLIER.get(rules.min_impact, 1)
        scored = [
            (s, b)
            for s, b in scored
            if _IMPACT_MULTIPLIER.get(b.tags.impact, 1) >= min_impact_level
        ]

        # Take top N (up to max_count, at least min_count if available)
        top = [b for _, b in scored[:max_count]]
        if len(top) < min_count:
            logger.warning(
                "Entry %s: only %d bullets available (wanted %d-%d)",
                entry.id,
                len(top),
                min_count,
                max_count,
            )

        if top:
            selected[entry.id] = top
            included_entries.append(entry)
            logger.info(
                "Selected %d/%d bullets for %s (%s)",
                len(top),
                len(entry.bullets),
                entry.id,
                entry.title,
            )

    return selected, included_entries


def _select_publications(
    publications: list[Publication],
    archetype: Archetype,
    job_analysis: JobAnalysis,
) -> list[Publication]:
    """Filter and rank publications."""
    pub_config = archetype.selection_rules.publications
    min_tier = pub_config.min_venue_tier
    max_count = pub_config.max_count

    # Filter by venue tier
    filtered = [
        p
        for p in publications
        if _tier_at_or_above(p.venue_tier, min_tier, _VENUE_TIER_ORDER)
    ]

    # Score by domain relevance and year (prefer recent)
    job_domains = {d.lower() for d in job_analysis.domain_signals}

    def pub_sort_key(pub: Publication) -> tuple[int, int]:
        domain_overlap = len(
            {d.lower() for d in pub.tags.domains} & job_domains
        )
        return (domain_overlap, pub.year)

    filtered.sort(key=pub_sort_key, reverse=True)
    selected = filtered[:max_count]

    logger.info(
        "Selected %d/%d publications (min_tier=%s)",
        len(selected),
        len(publications),
        min_tier,
    )
    return selected


def _select_awards(
    awards: list[Award],
    archetype: Archetype,
) -> list[Award]:
    """Filter awards by prestige level."""
    award_config = archetype.selection_rules.awards
    min_prestige = award_config.min_prestige
    max_count = award_config.max_count

    filtered = [
        a
        for a in awards
        if _tier_at_or_above(a.tags.prestige, min_prestige, _PRESTIGE_ORDER)
    ]

    # Sort by year (most recent first)
    filtered.sort(key=lambda a: a.year, reverse=True)
    selected = filtered[:max_count]

    logger.info(
        "Selected %d/%d awards (min_prestige=%s)",
        len(selected),
        len(awards),
        min_prestige,
    )
    return selected


def select_content(
    master_cv: MasterCV,
    job_analysis: JobAnalysis,
    archetype: Archetype,
) -> SelectedContent:
    """Select and rank all CV content for a specific role.

    Args:
        master_cv: The full master CV.
        job_analysis: Structured analysis of the target job posting.
        archetype: The matched archetype with selection rules.

    Returns:
        A ``SelectedContent`` with the best-fit subset of the master CV.
    """
    logger.info(
        "Selecting content for archetype '%s' (fit_score=%d)",
        archetype.name,
        job_analysis.fit_score,
    )

    selected_bullets, experience_entries = _select_bullets(
        master_cv.experience, job_analysis, archetype
    )

    selected_pubs = _select_publications(
        master_cv.publications, archetype, job_analysis
    )

    selected_awards = _select_awards(master_cv.awards, archetype)

    # Teaching, mentoring, service: include all if the section is in section_order
    selected_teaching = (
        list(master_cv.teaching)
        if "teaching" in archetype.section_order
        else []
    )
    selected_mentoring = (
        list(master_cv.mentoring)
        if "mentoring" in archetype.section_order
        else []
    )
    selected_service = (
        list(master_cv.service)
        if "service" in archetype.section_order
        else []
    )

    content = SelectedContent(
        selected_bullets=selected_bullets,
        selected_publications=selected_pubs,
        selected_awards=selected_awards,
        selected_teaching=selected_teaching,
        selected_mentoring=selected_mentoring,
        selected_service=selected_service,
        experience_entries=experience_entries,
    )

    total_bullets = sum(len(b) for b in selected_bullets.values())
    logger.info(
        "Selection complete: %d experience entries, %d bullets, "
        "%d pubs, %d awards",
        len(experience_entries),
        total_bullets,
        len(selected_pubs),
        len(selected_awards),
    )

    return content
