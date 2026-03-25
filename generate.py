#!/usr/bin/env python3
"""Generate a tailored CV and cover letter from a job posting.

Usage:
    python generate.py --posting job_postings/example.txt
    python generate.py --posting job_postings/example.txt --archetype research_scientist
    python generate.py --posting job_postings/example.txt --dry-run
    python generate.py --posting job_postings/example.txt --no-cover-letter
"""

import argparse
import logging
import sys
from datetime import date
from pathlib import Path

from src.config import OUTPUT_DIR
from src.loader import load_all_archetypes, load_master_cv

logger = logging.getLogger(__name__)


def setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate a tailored CV and cover letter from a job posting."
    )
    parser.add_argument(
        "--posting",
        type=Path,
        help="Path to a .txt file with the job posting",
    )
    parser.add_argument(
        "--posting-text",
        type=str,
        help="Inline job posting text (alternative to --posting)",
    )
    parser.add_argument(
        "--archetype",
        type=str,
        help="Force a specific archetype (skip LLM matching)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show analysis and selected bullets without generating docs",
    )
    parser.add_argument(
        "--no-cover-letter",
        action="store_true",
        help="Skip cover letter generation",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Override output directory",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable debug logging",
    )
    args = parser.parse_args()

    setup_logging(args.verbose)

    # --- Load job posting ---
    if args.posting:
        if not args.posting.exists():
            logger.error("Posting file not found: %s", args.posting)
            sys.exit(1)
        posting_text = args.posting.read_text(encoding="utf-8")
        posting_name = args.posting.stem
    elif args.posting_text:
        posting_text = args.posting_text
        posting_name = "inline"
    else:
        logger.error("Provide --posting or --posting-text")
        sys.exit(1)

    logger.info("Loaded posting '%s' (%d chars)", posting_name, len(posting_text))

    # --- Load data ---
    master_cv = load_master_cv()
    archetypes = load_all_archetypes()

    # --- Analyze posting ---
    from src.analyzer import analyze_job_posting

    logger.info("Analyzing job posting with Claude...")
    job_analysis = analyze_job_posting(posting_text, archetypes)

    print("\n" + "=" * 60)
    print(f"  Role:       {job_analysis.role_title}")
    print(f"  Company:    {job_analysis.company_name}")
    print(f"  Archetype:  {job_analysis.matched_archetype} (confidence: {job_analysis.confidence:.0%})")
    print(f"  Fit Score:  {job_analysis.fit_score}/100")
    print(f"  Level:      {job_analysis.role_level}")
    print(f"\n  Fit Assessment:\n  {job_analysis.fit_reasoning}")
    print(f"\n  Skills:     {', '.join(job_analysis.skill_signals[:10])}")
    print(f"  Domains:    {', '.join(job_analysis.domain_signals)}")
    print("=" * 60 + "\n")

    # Override archetype if specified
    if args.archetype:
        if args.archetype not in archetypes:
            logger.error(
                "Unknown archetype '%s'. Available: %s",
                args.archetype,
                list(archetypes.keys()),
            )
            sys.exit(1)
        archetype = archetypes[args.archetype]
        logger.info("Using forced archetype: %s", args.archetype)
    else:
        archetype = archetypes[job_analysis.matched_archetype]

    # --- Select content ---
    from src.selector import select_content

    selected = select_content(master_cv, job_analysis, archetype)

    if args.dry_run:
        print("\n--- DRY RUN: Selected Content ---\n")
        for exp_id, bullets in selected.selected_bullets.items():
            entry = next((e for e in selected.experience_entries if e.id == exp_id), None)
            label = f"{entry.title} at {entry.org}" if entry else exp_id
            print(f"\n{label}:")
            for b in bullets:
                print(f"  - [{b.tags.impact}] {b.text[:100]}...")
        print(f"\nPublications: {len(selected.selected_publications)}")
        print(f"Awards: {len(selected.selected_awards)}")
        print(f"Teaching: {len(selected.selected_teaching)}")
        print(f"Mentoring: {len(selected.selected_mentoring)}")
        print(f"Service: {len(selected.selected_service)}")
        return

    # --- Reframe content ---
    from src.rewriter import reframe_content

    logger.info("Reframing content with Claude...")
    content = reframe_content(selected, master_cv, job_analysis, archetype)

    # --- Build documents ---
    from src.builder import build_cover_letter, build_cv

    # Create output directory
    output_dir = args.output_dir or OUTPUT_DIR
    company_slug = job_analysis.company_name.lower().replace(" ", "-")[:30]
    role_slug = job_analysis.role_title.lower().replace(" ", "-")[:30]
    today = date.today().isoformat()
    run_dir = output_dir / f"{today}_{company_slug}_{role_slug}"
    run_dir.mkdir(parents=True, exist_ok=True)

    # Build and save CV
    cv_doc = build_cv(content, selected, master_cv, archetype)
    cv_path = run_dir / f"Johnson-CV-{company_slug}.docx"
    cv_doc.save(str(cv_path))
    logger.info("CV saved to %s", cv_path)

    # Build and save cover letter
    if not args.no_cover_letter:
        cl_doc = build_cover_letter(content, master_cv, job_analysis)
        cl_path = run_dir / f"Johnson-CoverLetter-{company_slug}.docx"
        cl_doc.save(str(cl_path))
        logger.info("Cover letter saved to %s", cl_path)

    # Save the posting for reproducibility
    posting_save = run_dir / "job_posting.txt"
    posting_save.write_text(posting_text, encoding="utf-8")

    print(f"\nOutput saved to: {run_dir}")
    print(f"  CV:           {cv_path.name}")
    if not args.no_cover_letter:
        print(f"  Cover Letter: {cl_path.name}")
    print(f"  Posting:      {posting_save.name}")


if __name__ == "__main__":
    main()
