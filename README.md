# CV Builder

A system for generating tailored CVs and cover letters from job postings. Given a job posting, the pipeline analyzes the role, selects the most relevant content from a structured master CV, reframes bullet points for the target position, and outputs polished `.docx` documents.

## Why

Manually customizing a CV for every application is slow and tedious. This tool keeps a single source of truth (a tagged YAML file with all experience, publications, and awards) and programmatically assembles the right version for each role.

## How It Works

The pipeline has four stages:

1. **Analyze** (`src/analyzer.py`) — Sends the job posting to Claude, which identifies the role type, required skills, domain signals, and a candidate fit score (0–100).
2. **Select** (`src/selector.py`) — Scores every bullet point against the job requirements using a deterministic algorithm (no LLM). Picks the top bullets per role based on archetype rules.
3. **Reframe** (`src/rewriter.py`) — Sends selected bullets to Claude to adjust emphasis for the target role. Never adds claims or inflates results — only shifts framing.
4. **Build** (`src/builder.py`) — Assembles the final `.docx` CV and cover letter using `python-docx`, matching a consistent visual template.

### Role Archetypes

Four archetypes control which content gets selected, how many bullets per job, section ordering, and tone:

| Archetype | Use For |
|---|---|
| `research_scientist` | R&D labs, research teams (DeepMind, Anthropic, FAIR) |
| `analytics_leader` | CDAO, VP of Data, Head of Analytics at mission-driven orgs |
| `tpm` | Technical Program Manager, research operations |
| `practitioner` | Senior IC, staff engineer, applied scientist |

The system auto-matches postings to archetypes, or you can force one with `--archetype`.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Add your Anthropic API key
cp .env.example .env
# Edit .env and add your key
```

## Usage

```bash
# Full pipeline: analyze posting → select → reframe → generate .docx
python generate.py --posting job_postings/some_role.txt

# Dry run: see what would be selected (no API calls for reframing)
python generate.py --posting job_postings/some_role.txt --dry-run

# Force a specific archetype
python generate.py --posting job_postings/some_role.txt --archetype analytics_leader

# Skip cover letter
python generate.py --posting job_postings/some_role.txt --no-cover-letter

# Verbose logging
python generate.py --posting job_postings/some_role.txt -v
```

Output goes to `output/{date}_{company}_{role}/` with the CV, cover letter, and a copy of the job posting.

## Project Structure

```
CV-builder/
├── data/
│   ├── master_cv.yaml          # Single source of truth — all experience, tagged
│   └── archetypes/             # Role archetype configs (selection rules, tone)
│       ├── research_scientist.yaml
│       ├── analytics_leader.yaml
│       ├── tpm.yaml
│       └── practitioner.yaml
├── src/
│   ├── analyzer.py             # Claude-powered job posting analysis
│   ├── selector.py             # Deterministic bullet scoring and selection
│   ├── rewriter.py             # Claude-powered bullet reframing
│   ├── builder.py              # .docx document generation
│   ├── models.py               # Pydantic data models
│   ├── loader.py               # YAML loading and validation
│   └── config.py               # Paths and settings
├── job_postings/               # Input: saved job posting text files
├── output/                     # Output: generated .docx files
├── about_me/                   # Reference: historical CVs and application materials
├── generate.py                 # CLI entry point
├── requirements.txt
└── .env                        # API key (not committed)
```

## Master CV Data

`data/master_cv.yaml` contains every bullet point tagged with:
- **skills**: specific technical skills (python, machine-learning, rag, etc.)
- **themes**: what the bullet demonstrates (research, technical, leadership, stakeholder)
- **impact**: high / medium / low
- **domains**: subject area (ai-ml, urban, policy, operations, etc.)
- **archetypes**: which role types this bullet is relevant to

The selector scores each bullet against the job posting signals and archetype preferences to pick the best subset.

## Dependencies

- `anthropic` — Claude API for posting analysis and bullet reframing
- `python-docx` — .docx document generation
- `pydantic` — YAML schema validation
- `pyyaml` — YAML parsing
- `python-dotenv` — Environment variable management
