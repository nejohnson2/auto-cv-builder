"""Pydantic models for master CV schema, archetypes, and job analysis."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Master CV models
# ---------------------------------------------------------------------------

class BulletTags(BaseModel):
    """Tags that describe a CV bullet for scoring and selection."""

    skills: list[str] = Field(default_factory=list)
    themes: list[str] = Field(default_factory=list)
    impact: Literal["high", "medium", "low"] = "medium"
    domains: list[str] = Field(default_factory=list)
    archetypes: list[str] = Field(default_factory=list)


class Bullet(BaseModel):
    """A single CV bullet point with metadata."""

    id: str
    text: str
    tags: BulletTags = Field(default_factory=BulletTags)
    variants: dict[str, str] = Field(
        default_factory=dict,
        description="Archetype-specific pre-written rewrites keyed by archetype name",
    )


class Experience(BaseModel):
    """A single work experience entry."""

    id: str
    title: str
    org: str
    start: str
    end: str
    location: str
    tier: Literal["primary", "secondary", "condensed"] = "primary"
    bullets: list[Bullet] = Field(default_factory=list)


class PublicationTags(BaseModel):
    """Tags for publications -- simpler than BulletTags."""

    topics: list[str] = Field(default_factory=list)
    domains: list[str] = Field(default_factory=list)


class Publication(BaseModel):
    """A publication entry."""

    id: str
    text: str
    year: int
    status: str = "published"
    venue_tier: str = "workshop"
    tags: PublicationTags = Field(default_factory=PublicationTags)


class AwardTags(BaseModel):
    """Tags for awards -- includes impact and prestige."""

    impact: Literal["high", "medium", "low"] = "medium"
    prestige: Literal["institutional", "national", "international"] = "institutional"
    domains: list[str] = Field(default_factory=list)


class Award(BaseModel):
    """An award or honor entry."""

    id: str
    title: str
    org: str
    year: int
    amount: Optional[str] = None
    role: Optional[str] = None
    description: str = ""
    tags: AwardTags = Field(default_factory=AwardTags)


class Education(BaseModel):
    """An education entry."""

    id: str
    degree: str
    institution: str
    location: str = ""
    year: int
    details: list[str] = Field(default_factory=list)


class SimpleTags(BaseModel):
    """Simple tags with just domains."""

    domains: list[str] = Field(default_factory=list)


class TeachingEntry(BaseModel):
    """A teaching experience entry."""

    id: str
    text: str
    year: int
    role: str = ""
    institution: str = ""
    tags: SimpleTags = Field(default_factory=SimpleTags)


class MentoringEntry(BaseModel):
    """A mentoring experience entry."""

    id: str
    text: str
    year: int
    tags: SimpleTags = Field(default_factory=SimpleTags)


class ServiceEntry(BaseModel):
    """A professional service entry."""

    id: str
    text: str
    years: str = ""
    tags: SimpleTags = Field(default_factory=SimpleTags)


class SkillCategory(BaseModel):
    """A named category of skills (e.g., 'Languages', 'ML Frameworks')."""

    category: str
    items: list[str] = Field(default_factory=list)


class Skills(BaseModel):
    """Skill categories grouped by type."""

    technical: list[SkillCategory] = Field(default_factory=list)


class Meta(BaseModel):
    """Contact and identity information."""

    name: str = ""
    tagline: str = ""
    address: str = ""
    email: str = ""
    phone: str = ""
    linkedin: str = ""
    github: str = ""
    website: str = ""
    google_scholar: str = ""


class MasterCV(BaseModel):
    """Root model for the complete master CV YAML."""

    meta: Meta = Field(default_factory=Meta)
    summaries: dict[str, str] = Field(default_factory=dict)
    experience: list[Experience] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    publications: list[Publication] = Field(default_factory=list)
    awards: list[Award] = Field(default_factory=list)
    teaching: list[TeachingEntry] = Field(default_factory=list)
    mentoring: list[MentoringEntry] = Field(default_factory=list)
    service: list[ServiceEntry] = Field(default_factory=list)
    skills: Skills = Field(default_factory=Skills)


# ---------------------------------------------------------------------------
# Archetype models
# ---------------------------------------------------------------------------

class PublicationsConfig(BaseModel):
    """Rules for filtering publications."""

    min_venue_tier: str = "workshop"
    max_count: int = 12


class AwardsConfig(BaseModel):
    """Rules for filtering awards."""

    min_prestige: str = "institutional"
    max_count: int = 8


class SelectionRules(BaseModel):
    """Rules governing how content is selected for a given archetype."""

    bullets_per_job: dict[str, str] = Field(
        default_factory=dict,
        description="Mapping of tier -> 'min-max' range string (e.g. '4-6')",
    )
    preferred_themes: list[str] = Field(default_factory=list)
    min_impact: Literal["high", "medium", "low"] = "medium"
    domain_weights: dict[str, float] = Field(default_factory=dict)
    publications: PublicationsConfig = Field(default_factory=PublicationsConfig)
    awards: AwardsConfig = Field(default_factory=AwardsConfig)


class CoverLetterConfig(BaseModel):
    """Configuration for cover letter generation."""

    structure: list[dict[str, str]] = Field(default_factory=list)
    tone: str = ""
    max_paragraphs: int = 5


class Archetype(BaseModel):
    """A role archetype that controls CV tailoring strategy."""

    name: str
    display_name: str = ""
    description: str = ""
    section_order: list[str] = Field(default_factory=list)
    selection_rules: SelectionRules = Field(default_factory=SelectionRules)
    tone_guidance: str = ""
    cover_letter: CoverLetterConfig = Field(default_factory=CoverLetterConfig)


# ---------------------------------------------------------------------------
# Job analysis models
# ---------------------------------------------------------------------------

class JobAnalysis(BaseModel):
    """Structured output from analyzing a job posting with Claude."""

    matched_archetype: str
    confidence: float = Field(ge=0.0, le=1.0)
    extracted_requirements: list[str] = Field(default_factory=list)
    skill_signals: list[str] = Field(default_factory=list)
    domain_signals: list[str] = Field(default_factory=list)
    theme_priorities: list[str] = Field(default_factory=list)
    company_name: str = ""
    company_context: str = ""
    role_title: str = ""
    role_level: str = ""
    fit_score: int = Field(ge=0, le=100, default=50)
    fit_reasoning: str = ""
