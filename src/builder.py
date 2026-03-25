"""Build .docx CV and cover letter documents using python-docx."""

from __future__ import annotations

import logging
from datetime import date

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from docx.text.paragraph import Paragraph

from src.models import Archetype, JobAnalysis, MasterCV
from src.rewriter import ReframedContent
from src.selector import SelectedContent

logger = logging.getLogger(__name__)

# Style constants
_COLOR_DARK_GRAY = RGBColor(0x33, 0x33, 0x33)
_COLOR_MED_GRAY = RGBColor(0x66, 0x66, 0x66)
_COLOR_LIGHT_GRAY = RGBColor(0x99, 0x99, 0x99)
_COLOR_RULE = RGBColor(0xCC, 0xCC, 0xCC)
_FONT_NAME = "Calibri"


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------

def _set_margins(doc: Document, inches: float = 0.7) -> None:
    """Set page margins on all sections."""
    for section in doc.sections:
        section.top_margin = Inches(inches)
        section.bottom_margin = Inches(inches)
        section.left_margin = Inches(inches)
        section.right_margin = Inches(inches)


def _add_run(
    paragraph: Paragraph,
    text: str,
    *,
    bold: bool = False,
    italic: bool = False,
    size: int = 10,
    color: RGBColor = _COLOR_DARK_GRAY,
    font_name: str = _FONT_NAME,
) -> None:
    """Add a formatted run to a paragraph."""
    run = paragraph.add_run(text)
    run.bold = bold
    run.italic = italic
    run.font.size = Pt(size)
    run.font.color.rgb = color
    run.font.name = font_name


def _add_paragraph(
    doc: Document,
    text: str = "",
    *,
    bold: bool = False,
    italic: bool = False,
    size: int = 10,
    color: RGBColor = _COLOR_DARK_GRAY,
    alignment: int | None = None,
    space_before: int = 0,
    space_after: int = 4,
) -> Paragraph:
    """Add a paragraph with consistent formatting."""
    para = doc.add_paragraph()
    if alignment is not None:
        para.alignment = alignment
    para.paragraph_format.space_before = Pt(space_before)
    para.paragraph_format.space_after = Pt(space_after)

    if text:
        _add_run(para, text, bold=bold, italic=italic, size=size, color=color)

    return para


def _add_horizontal_rule(doc: Document) -> None:
    """Add a thin horizontal rule after the last paragraph."""
    last_para = doc.paragraphs[-1]
    pPr = last_para._p.get_or_add_pPr()
    pBdr = pPr.makeelement(qn("w:pBdr"), {})
    bottom = pBdr.makeelement(
        qn("w:bottom"),
        {
            qn("w:val"): "single",
            qn("w:sz"): "4",
            qn("w:space"): "1",
            qn("w:color"): "CCCCCC",
        },
    )
    pBdr.append(bottom)
    pPr.append(pBdr)


def _add_section_header(doc: Document, title: str) -> None:
    """Add an uppercase section header with a thin rule below."""
    _add_paragraph(
        doc,
        title.upper(),
        bold=True,
        size=12,
        color=_COLOR_DARK_GRAY,
        space_before=12,
        space_after=2,
    )
    _add_horizontal_rule(doc)


def _add_entry_header(
    doc: Document,
    title: str,
    org: str,
    date_range: str,
    location: str = "",
) -> None:
    """Add a job/education entry header: Title bold | Org italic | Date right."""
    para = doc.add_paragraph()
    para.paragraph_format.space_before = Pt(8)
    para.paragraph_format.space_after = Pt(2)

    # Title (bold)
    _add_run(para, title, bold=True, size=11)
    # Separator + Org (italic)
    _add_run(para, "  |  ", size=11, color=_COLOR_MED_GRAY)
    _add_run(para, org, italic=True, size=11, color=_COLOR_MED_GRAY)

    if location:
        _add_run(para, f"  |  {location}", size=10, color=_COLOR_LIGHT_GRAY)

    # Date right-aligned via a tab stop
    # We add a right-aligned tab stop at the right margin
    tab_stops = para.paragraph_format.tab_stops
    # Approximate right margin position (page width - 2*margin ~ 7" - 1.4" = ~5.6")
    tab_stops.add_tab_stop(Inches(6.1), alignment=WD_ALIGN_PARAGRAPH.RIGHT)
    _add_run(para, f"\t{date_range}", size=10, color=_COLOR_LIGHT_GRAY)


def _add_bullet_point(doc: Document, text: str) -> None:
    """Add a bullet point with standard formatting."""
    para = doc.add_paragraph()
    para.paragraph_format.space_before = Pt(0)
    para.paragraph_format.space_after = Pt(2)
    para.paragraph_format.left_indent = Inches(0.25)

    _add_run(para, "\u2022  ", size=10, color=_COLOR_MED_GRAY)
    _add_run(para, text, size=10)


# ---------------------------------------------------------------------------
# Header (shared between CV and cover letter)
# ---------------------------------------------------------------------------

def _add_cv_header(doc: Document, meta: "MasterCV.meta") -> None:
    """Add the CV header: name, tagline, contact info."""
    # Name
    _add_paragraph(
        doc,
        meta.name,
        bold=True,
        size=18,
        color=_COLOR_DARK_GRAY,
        space_after=0,
    )

    # Tagline
    if meta.tagline:
        _add_paragraph(
            doc,
            meta.tagline,
            italic=True,
            size=10,
            color=_COLOR_MED_GRAY,
            space_after=2,
        )

    # Contact line (right-aligned)
    contact_parts = []
    if meta.email:
        contact_parts.append(meta.email)
    if meta.phone:
        contact_parts.append(meta.phone)
    if meta.address:
        contact_parts.append(meta.address)
    if meta.linkedin:
        contact_parts.append(meta.linkedin)
    if meta.github:
        contact_parts.append(meta.github)
    if meta.website:
        contact_parts.append(meta.website)

    if contact_parts:
        _add_paragraph(
            doc,
            "  |  ".join(contact_parts),
            size=9,
            color=_COLOR_LIGHT_GRAY,
            alignment=WD_ALIGN_PARAGRAPH.RIGHT,
            space_after=6,
        )


# ---------------------------------------------------------------------------
# CV builder
# ---------------------------------------------------------------------------

def build_cv(
    content: ReframedContent,
    selected: SelectedContent,
    master_cv: MasterCV,
    archetype: Archetype,
) -> Document:
    """Build a tailored .docx CV.

    Args:
        content: Reframed text (summary, bullets, cover letter).
        selected: The selected content with original models for metadata.
        master_cv: Full master CV for meta/education/skills.
        archetype: The archetype controlling section order.

    Returns:
        A python-docx ``Document`` ready to save.
    """
    logger.info("Building CV document for archetype '%s'", archetype.name)
    doc = Document()
    _set_margins(doc)

    # Set default font
    style = doc.styles["Normal"]
    style.font.name = _FONT_NAME
    style.font.size = Pt(10)

    # Header
    _add_cv_header(doc, master_cv.meta)

    # Build sections in archetype order
    section_builders = {
        "summary": lambda: _build_summary_section(doc, content),
        "experience": lambda: _build_experience_section(doc, content, selected),
        "education": lambda: _build_education_section(doc, master_cv),
        "publications": lambda: _build_publications_section(doc, selected),
        "awards": lambda: _build_awards_section(doc, selected),
        "teaching": lambda: _build_teaching_section(doc, selected),
        "mentoring": lambda: _build_mentoring_section(doc, selected),
        "skills": lambda: _build_skills_section(doc, master_cv),
        "service": lambda: _build_service_section(doc, selected),
    }

    for section_name in archetype.section_order:
        builder = section_builders.get(section_name)
        if builder:
            builder()
        else:
            logger.warning("Unknown section in archetype order: %s", section_name)

    logger.info("CV document built successfully")
    return doc


def _build_summary_section(doc: Document, content: ReframedContent) -> None:
    """Add the summary/profile section."""
    if not content.summary:
        return
    _add_section_header(doc, "Summary")
    _add_paragraph(
        doc,
        content.summary,
        size=10,
        alignment=WD_ALIGN_PARAGRAPH.JUSTIFY,
        space_after=6,
    )


def _build_experience_section(
    doc: Document,
    content: ReframedContent,
    selected: SelectedContent,
) -> None:
    """Add the experience section with reframed bullets."""
    _add_section_header(doc, "Experience")

    for entry in selected.experience_entries:
        date_range = f"{entry.start} – {entry.end}"
        _add_entry_header(doc, entry.title, entry.org, date_range, entry.location)

        bullets = content.reframed_bullets.get(entry.id, [])
        for bullet_text in bullets:
            _add_bullet_point(doc, bullet_text)


def _build_education_section(doc: Document, master_cv: MasterCV) -> None:
    """Add the education section."""
    if not master_cv.education:
        return
    _add_section_header(doc, "Education")

    for edu in master_cv.education:
        _add_entry_header(doc, edu.degree, edu.institution, str(edu.year), edu.location)
        for detail in edu.details:
            _add_bullet_point(doc, detail)


def _build_publications_section(doc: Document, selected: SelectedContent) -> None:
    """Add the publications section as a numbered list."""
    if not selected.selected_publications:
        return
    _add_section_header(doc, "Publications")

    for idx, pub in enumerate(selected.selected_publications, 1):
        para = doc.add_paragraph()
        para.paragraph_format.space_before = Pt(0)
        para.paragraph_format.space_after = Pt(2)
        para.paragraph_format.left_indent = Inches(0.25)

        _add_run(para, f"{idx}. ", size=9, color=_COLOR_MED_GRAY)

        # Attempt to bold the title portion (text before the first period)
        parts = pub.text.split(". ", 1)
        if len(parts) == 2:
            _add_run(para, parts[0] + ". ", bold=True, size=9)
            _add_run(para, parts[1], size=9)
        else:
            _add_run(para, pub.text, size=9)


def _build_awards_section(doc: Document, selected: SelectedContent) -> None:
    """Add the awards section."""
    if not selected.selected_awards:
        return
    _add_section_header(doc, "Awards & Honors")

    for award in selected.selected_awards:
        para = doc.add_paragraph()
        para.paragraph_format.space_before = Pt(2)
        para.paragraph_format.space_after = Pt(2)

        _add_run(para, award.title, bold=True, size=10)
        _add_run(para, f"  —  {award.org}, {award.year}", size=10, color=_COLOR_MED_GRAY)

        if award.amount:
            _add_run(para, f"  ({award.amount})", size=9, color=_COLOR_LIGHT_GRAY)

        if award.description:
            _add_bullet_point(doc, award.description)


def _build_teaching_section(doc: Document, selected: SelectedContent) -> None:
    """Add the teaching section."""
    if not selected.selected_teaching:
        return
    _add_section_header(doc, "Teaching")

    for entry in selected.selected_teaching:
        _add_bullet_point(doc, f"{entry.text} ({entry.year})")


def _build_mentoring_section(doc: Document, selected: SelectedContent) -> None:
    """Add the mentoring section."""
    if not selected.selected_mentoring:
        return
    _add_section_header(doc, "Mentoring & Supervision")

    for entry in selected.selected_mentoring:
        _add_bullet_point(doc, f"{entry.text} ({entry.year})")


def _build_service_section(doc: Document, selected: SelectedContent) -> None:
    """Add the service section."""
    if not selected.selected_service:
        return
    _add_section_header(doc, "Professional Service & Outreach")

    for entry in selected.selected_service:
        _add_bullet_point(doc, f"{entry.text} ({entry.years})")


def _build_skills_section(doc: Document, master_cv: MasterCV) -> None:
    """Add the skills section."""
    if not master_cv.skills.technical:
        return
    _add_section_header(doc, "Skills")

    for cat in master_cv.skills.technical:
        para = doc.add_paragraph()
        para.paragraph_format.space_before = Pt(1)
        para.paragraph_format.space_after = Pt(1)

        _add_run(para, f"{cat.category}: ", bold=True, size=10)
        _add_run(para, ", ".join(cat.items), size=10, color=_COLOR_MED_GRAY)


# ---------------------------------------------------------------------------
# Cover letter builder
# ---------------------------------------------------------------------------

def build_cover_letter(
    content: ReframedContent,
    master_cv: MasterCV,
    job_analysis: JobAnalysis,
) -> Document:
    """Build a tailored .docx cover letter.

    Args:
        content: Reframed content including cover letter paragraphs.
        master_cv: Full master CV for contact info.
        job_analysis: Job analysis for addressee info.

    Returns:
        A python-docx ``Document`` ready to save.
    """
    logger.info("Building cover letter document")
    doc = Document()
    _set_margins(doc)

    # Set default font
    style = doc.styles["Normal"]
    style.font.name = _FONT_NAME
    style.font.size = Pt(10)

    # Header (same style as CV)
    _add_cv_header(doc, master_cv.meta)

    # Date
    _add_paragraph(
        doc,
        date.today().strftime("%B %d, %Y"),
        size=10,
        space_before=12,
        space_after=12,
    )

    # Salutation
    _add_paragraph(
        doc,
        "Dear Hiring Manager,",
        size=10,
        space_after=8,
    )

    # Body paragraphs
    for paragraph_text in content.cover_letter_paragraphs:
        _add_paragraph(
            doc,
            paragraph_text,
            size=10,
            alignment=WD_ALIGN_PARAGRAPH.JUSTIFY,
            space_after=8,
        )

    # Closing
    _add_paragraph(
        doc,
        "Sincerely,",
        size=10,
        space_before=12,
        space_after=4,
    )
    _add_paragraph(
        doc,
        master_cv.meta.name,
        bold=True,
        size=10,
        space_after=0,
    )

    logger.info("Cover letter document built successfully")
    return doc
