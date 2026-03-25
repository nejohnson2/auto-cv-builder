"""Configuration and path management."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# Paths
PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = PROJECT_ROOT / "data"
ARCHETYPES_DIR = DATA_DIR / "archetypes"
TEMPLATES_DIR = PROJECT_ROOT / "templates"
OUTPUT_DIR = PROJECT_ROOT / "output"
JOB_POSTINGS_DIR = PROJECT_ROOT / "job_postings"

# API
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
MODEL = "claude-sonnet-4-20250514"  # Use sonnet for speed/cost, opus for quality

# Ensure output dirs exist
OUTPUT_DIR.mkdir(exist_ok=True)
JOB_POSTINGS_DIR.mkdir(exist_ok=True)
