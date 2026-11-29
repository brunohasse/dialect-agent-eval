"""In-memory store for the fictional "La Boutique" environment.

Every episode works on its own deep copy of the seed data, so tools never
leak side effects across episodes.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

DATA_PATH = Path(__file__).parent / "data" / "store.json"


def load_seed_data(path: Path = DATA_PATH) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


_SEED: dict[str, Any] | None = None


class Store:
    """A mutable copy of the store data for a single episode."""

    def __init__(self, data: dict[str, Any] | None = None):
        global _SEED
        if data is None:
            if _SEED is None:
                _SEED = load_seed_data()
            data = _SEED
        self.data: dict[str, Any] = copy.deepcopy(data)

    @property
    def clients(self) -> dict[str, Any]:
        return self.data["clients"]

    @property
    def produits(self) -> dict[str, Any]:
        return self.data["produits"]

    @property
    def commandes(self) -> dict[str, Any]:
        return self.data["commandes"]

    def snapshot(self) -> dict[str, Any]:
        return copy.deepcopy(self.data)

    def state_hash(self) -> str:
        blob = json.dumps(self.data, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def get_path(data: dict[str, Any], dotted: str) -> Any:
    """Read a value with a dotted path such as ``commandes.W1001.statut``."""
    cur: Any = data
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise KeyError(dotted)
        cur = cur[part]
    return cur


def diff_states(actual: Any, expected: Any, prefix: str = "") -> list[dict[str, Any]]:
    """Recursive diff between two JSON-like states. Returns a list of differences."""
    diffs: list[dict[str, Any]] = []
    if isinstance(actual, dict) and isinstance(expected, dict):
        for key in sorted(set(actual) | set(expected)):
            path = f"{prefix}.{key}" if prefix else str(key)
            if key not in actual:
                diffs.append({"chemin": path, "attendu": expected[key], "obtenu": "<absent>"})
            elif key not in expected:
                diffs.append({"chemin": path, "attendu": "<absent>", "obtenu": actual[key]})
            else:
                diffs.extend(diff_states(actual[key], expected[key], path))
    elif actual != expected:
        diffs.append({"chemin": prefix, "attendu": expected, "obtenu": actual})
    return diffs
