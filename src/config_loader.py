"""Configuration loader.

Rule: modules should not read config files implicitly.

This module is the only place that reads config.yaml.
Other modules should receive only the relevant configuration data.

No sys.exit()/SystemExit here; raise exceptions.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


class ConfigLoaderError(Exception):
    pass


def load_config_yaml(path: Path) -> dict[str, Any]:
    """Load YAML config from `path`.

    Returns {} if the file doesn't exist.
    Raises ConfigLoaderError if the file exists but can't be parsed.
    """

    if not path.exists():
        return {}

    try:
        import yaml  # PyYAML
    except Exception as e:  # pragma: no cover
        raise ConfigLoaderError(
            f"{path.name} exists but PyYAML is not installed. Install dependencies."
        ) from e

    try:
        with path.open("r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        if not isinstance(data, dict):
            raise TypeError("config root must be a mapping")
        return data
    except Exception as e:
        raise ConfigLoaderError(f"Failed to parse {path.name}: {e}") from e
