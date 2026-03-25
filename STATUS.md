# CV Builder - Status

## Current State: MVP Complete (2026-03-24)

The core CV generation system is built and working. All data loads cleanly, the selector produces sensible bullet selections, and document generation outputs clean .docx files.

## What's Complete

- **Master CV data** (`data/master_cv.yaml`): 9 experience entries, 50 tagged bullets, 11 publications, 14 awards, 9 teaching/9 service/14 mentoring entries, 4 summaries
- **4 role archetypes**: research_scientist, analytics_leader, tpm, practitioner
- **Full Python pipeline**:
  - `src/analyzer.py` - Claude API job posting analysis with fit scoring
  - `src/selector.py` - Deterministic bullet scoring and selection
  - `src/rewriter.py` - Claude API bullet reframing + cover letter generation
  - `src/builder.py` - python-docx document generation matching template style
- **CLI entry point** (`generate.py`) with dry-run, archetype override, and output options
- **Data validation** via Pydantic models

## What's Left

1. **Add your Anthropic API key** to `.env` to enable the Claude-powered analysis and rewriting
2. **Test with real job postings** and iterate on:
   - Bullet reframing quality (tune the rewriter prompt)
   - Cover letter tone and structure
   - Formatting tweaks in the .docx output
3. **Optional enhancements**:
   - Add more pre-written bullet variants for common archetypes
   - Fine-tune scoring weights based on real results
   - Add European-specific formatting (e.g., photo, date of birth fields for some EU countries)

## How to Use

```bash
# Set up
cp .env.example .env  # Add your API key
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Generate a CV
python generate.py --posting job_postings/some_role.txt

# Dry run (see what would be selected without calling the API)
python generate.py --posting job_postings/some_role.txt --dry-run

# Force a specific archetype
python generate.py --posting job_postings/some_role.txt --archetype analytics_leader

# Skip cover letter
python generate.py --posting job_postings/some_role.txt --no-cover-letter
```

## Known Issues

- `.env` needs manual API key entry
- Cover letter `structure` field in archetypes uses dict format that could be simplified
- The `publications` section in the template PDF uses a specific bold-title format that the builder approximates but doesn't perfectly match
