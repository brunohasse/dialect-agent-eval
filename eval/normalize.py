"""Value normalization shared by step labelling and final-state comparison.

Harmless surface differences (case, accents, spacing, "boul." vs "boulevard",
"G7H4C3" vs "G7H 4C3") must not count as agent errors.
"""

from __future__ import annotations

import copy
import re
import unicodedata
from typing import Any

_ABBREV = {
    "boul": "boulevard",
    "bd": "boulevard",
    "blvd": "boulevard",
    "ch": "chemin",
    "av": "avenue",
    "ave": "avenue",
    "st": "saint",
    "ste": "sainte",
    "app": "appartement",
    "apt": "appartement",
}
ID_KEYS = {"commande_id", "article_id", "nouveau_produit_id", "client_id", "province"}


def norm_text(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.strip().casefold())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[,.;:#'’\-]", " ", s)
    words = [_ABBREV.get(w, w) for w in s.split()]
    return " ".join(words)


def norm_value(key: str | None, v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, str):
        if not v.strip():
            return None
        if key in ID_KEYS:
            return v.strip().upper().lstrip("#")
        if key == "code_postal":
            return re.sub(r"\s+", "", v).upper()
        if key == "courriel":
            return v.strip().casefold()
        return norm_text(v)
    if isinstance(v, (list, tuple)):
        items = [norm_value(key[:-1] if key and key.endswith("s") else key, x) for x in v]
        try:
            return sorted(items)
        except TypeError:
            return items
    if isinstance(v, dict):
        return {k: norm_value(k, x) for k, x in v.items()}
    return v


def norm_args(args: dict[str, Any]) -> dict[str, Any]:
    out = {k: norm_value(k, v) for k, v in args.items()}
    return {k: v for k, v in out.items() if v is not None}


def normalize_state(state: dict[str, Any]) -> dict[str, Any]:
    """Normalize free-text address fields so formatting variants compare equal."""
    s = copy.deepcopy(state)
    for order in s.get("commandes", {}).values():
        addr = order.get("adresse_livraison")
        if isinstance(addr, dict):
            order["adresse_livraison"] = {k: norm_value(k, v) for k, v in addr.items()}
    return s
