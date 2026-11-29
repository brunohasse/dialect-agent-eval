"""Configuration loading (YAML files in this directory)."""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import Any

import yaml

CONFIG_DIR = Path(__file__).parent


@cache
def load(name: str) -> Any:
    with open(CONFIG_DIR / f"{name}.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def models() -> dict[str, Any]:
    return load("models")


def limits() -> dict[str, Any]:
    return load("limits")


def personas() -> list[dict[str, Any]]:
    return load("personas")


def agent_ids() -> list[str]:
    return [a["id"] for a in models()["agents"]]
