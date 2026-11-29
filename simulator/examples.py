"""Human conversations: loading, calibration / held-out split, style excerpts.

Two input formats:
* hand-written placeholder YAML (``data/placeholder/conversations.yaml``)
* trace JSONL files written by the app's "Participer" tab (one file per conversation)
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PLACEHOLDER_PATH = ROOT / "data" / "placeholder" / "conversations.yaml"


@dataclass
class Conversation:
    conversation_id: str
    participant_id: str
    task_id: str
    variante: str
    turns: list[tuple[str, str]]  # (auteur, texte), auteur ∈ {"agent", "utilisateur"}
    placeholder: bool = False
    meta: dict = field(default_factory=dict)


def load_placeholder(path: Path = PLACEHOLDER_PATH) -> list[Conversation]:
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return [
        Conversation(
            conversation_id=f"{c['participant_id']}:{c['task_id']}",
            participant_id=c["participant_id"],
            task_id=c["task_id"],
            variante=c.get("variante", "qc"),
            turns=[(a, t) for a, t in c["tours"]],
            placeholder=bool(data.get("placeholder", True)),
        )
        for c in data["conversations"]
    ]


def load_trace(path: Path) -> Conversation:
    meta, turns = {}, []
    with open(path, encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            if row.get("type") == "meta":
                meta = row
            elif row.get("texte") and not row.get("outil"):
                turns.append((row["auteur"], row["texte"]))
    return Conversation(
        conversation_id=meta.get("episode_id", path.stem),
        participant_id=meta.get("participant_id", "inconnu"),
        task_id=meta["task_id"],
        variante=meta.get("variante", "qc"),
        turns=turns,
        meta=meta,
    )


def load_conversations(source: Path | None = None) -> list[Conversation]:
    """``source``: placeholder YAML file, or a directory of trace JSONL files."""
    if source is None:
        return load_placeholder()
    source = Path(source)
    if source.is_dir():
        return [load_trace(p) for p in sorted(source.rglob("*.jsonl"))]
    return load_placeholder(source)


def split_by_participant(convs: list[Conversation], seed: int = 13) -> tuple[list[Conversation], list[Conversation]]:
    """Half of the participants calibrate, the other half are held out for validation.

    Splitting by participant (not by conversation) keeps a person's style out of
    the held-out set entirely, so the simulator cannot memorize it."""
    participants = sorted({c.participant_id for c in convs})
    rng = random.Random(seed)
    rng.shuffle(participants)
    calib_ids = set(participants[: (len(participants) + 1) // 2])
    calib = [c for c in convs if c.participant_id in calib_ids]
    held = [c for c in convs if c.participant_id not in calib_ids]
    return calib, held


@dataclass
class Excerpt:
    conversation_id: str
    text: str


def make_excerpts(convs: list[Conversation], max_user_turns: int = 2) -> list[Excerpt]:
    out = []
    for c in convs:
        lines, n_user = [], 0
        for auteur, texte in c.turns:
            who = "CLIENT" if auteur == "utilisateur" else "AGENT"
            lines.append(f"{who} : {texte}")
            if auteur == "utilisateur":
                n_user += 1
                if n_user >= max_user_turns:
                    break
        if n_user:
            out.append(Excerpt(c.conversation_id, "\n".join(lines)))
    return out


def select_examples(
    calibration: list[Conversation], task_id: str, k: int = 4, seed: int = 0
) -> list[Excerpt]:
    """Pick ``k`` style excerpts, excluding conversations about the same task
    (the simulator should copy style, not the solution path)."""
    pool = make_excerpts([c for c in calibration if c.task_id != task_id and c.variante == "qc"])
    rng = random.Random(seed)
    rng.shuffle(pool)
    return pool[:k]
