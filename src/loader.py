"""Load and validate YAML data files."""

from __future__ import annotations

import logging
from pathlib import Path

import yaml

from src.config import ARCHETYPES_DIR, DATA_DIR
from src.models import Archetype, MasterCV

logger = logging.getLogger(__name__)


def load_master_cv(path: Path | None = None) -> MasterCV:
    """Load and validate the master CV YAML.

    Args:
        path: Override path to master_cv.yaml.  Defaults to ``data/master_cv.yaml``.

    Returns:
        A validated ``MasterCV`` instance.

    Raises:
        FileNotFoundError: If the YAML file does not exist.
        yaml.YAMLError: If the file is not valid YAML.
        pydantic.ValidationError: If the YAML does not match the schema.
    """
    path = path or DATA_DIR / "master_cv.yaml"
    logger.info("Loading master CV from %s", path)

    if not path.exists():
        raise FileNotFoundError(f"Master CV file not found: {path}")

    with open(path, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)

    cv = MasterCV.model_validate(raw)
    logger.info(
        "Loaded master CV: %d experience entries, %d publications, %d awards",
        len(cv.experience),
        len(cv.publications),
        len(cv.awards),
    )
    return cv


def load_archetype(name: str, directory: Path | None = None) -> Archetype:
    """Load a single archetype by name.

    Args:
        name: Archetype filename stem (e.g. ``"research_scientist"``).
        directory: Override path to archetypes directory.

    Returns:
        A validated ``Archetype`` instance.
    """
    directory = directory or ARCHETYPES_DIR
    path = directory / f"{name}.yaml"
    logger.info("Loading archetype '%s' from %s", name, path)

    if not path.exists():
        raise FileNotFoundError(f"Archetype file not found: {path}")

    with open(path, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)

    return Archetype.model_validate(raw)


def load_all_archetypes(directory: Path | None = None) -> dict[str, Archetype]:
    """Load every archetype YAML in the archetypes directory.

    Returns:
        A dict mapping archetype ``name`` -> ``Archetype``.
    """
    directory = directory or ARCHETYPES_DIR
    logger.info("Loading all archetypes from %s", directory)

    if not directory.exists():
        raise FileNotFoundError(f"Archetypes directory not found: {directory}")

    archetypes: dict[str, Archetype] = {}
    for yaml_path in sorted(directory.glob("*.yaml")):
        archetype = load_archetype(yaml_path.stem, directory=directory)
        archetypes[archetype.name] = archetype
        logger.debug("  Loaded archetype: %s", archetype.name)

    logger.info("Loaded %d archetypes: %s", len(archetypes), list(archetypes.keys()))
    return archetypes
