from __future__ import annotations

from pathlib import Path

from src.config_loader import load_config_yaml


def test_load_config_yaml_returns_empty_when_missing(monkeypatch):
    cfg_path = Path("/does/not/matter/config.yaml")

    # Avoid touching the filesystem: pretend the file does not exist.
    monkeypatch.setattr(Path, "exists", lambda _self: False)

    assert load_config_yaml(cfg_path) == {}

