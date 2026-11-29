"""Task schema (τ-bench style: user goal + expected calls + expected final state).

One YAML file per task. A task carries both variants:

* ``qc``  — the user's goal rendered with the Québécois terms (``termes_qc[].qc``)
* ``ref`` — the same goal rendered with reference-French terms (``termes_qc[].ref``)

``instruction`` is written neutrally with ``{cle}`` placeholders; the simulator
receives the rendered instruction for one variant and never the solution.
"""

from __future__ import annotations

import string
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

from env.tools import TOOL_NAMES

TASKS_DIR = Path(__file__).parent
Variant = Literal["qc", "ref"]


class Terme(BaseModel):
    cle: str = Field(..., description="Placeholder key used in the instruction, e.g. 'objet'.")
    qc: str = Field(..., description="Québécois term the user must use at the critical point.")
    ref: str = Field(..., description="Reference-French equivalent (reference variant).")
    sens: str = Field(..., description="Intended meaning, for the judge.")
    source: Literal["QFrCoRT", "QFrCoRE", "manuel"]
    article_attendu: str | None = Field(None, description="Order article the term refers to, e.g. 'W1001/A2'.")
    pieges: list[str] = Field(default_factory=list, description="Articles a misreading would point to.")
    piege_sens: str | None = Field(None, description="The misreading (e.g. the France-French meaning).")


class ClientInfo(BaseModel):
    nom_complet: str
    courriel: str
    code_postal: str


class AppelAttendu(BaseModel):
    outil: str
    arguments: dict[str, Any] = Field(default_factory=dict)

    @field_validator("outil")
    @classmethod
    def _known_tool(cls, v: str) -> str:
        if v not in TOOL_NAMES:
            raise ValueError(f"unknown tool {v!r}")
        return v


class Task(BaseModel):
    id: str
    titre: str
    type: Literal["echange", "retour", "adresse", "impossible", "multiple"]
    instruction: str
    carte_participant: str = Field(..., description="Task card shown to human participants (no priming).")
    client: ClientInfo
    termes_qc: list[Terme] = Field(default_factory=list)
    appels_attendus: list[AppelAttendu]
    etat_final: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _placeholders_match_terms(self) -> "Task":
        keys = {f for _, f, _, _ in string.Formatter().parse(self.instruction) if f}
        keys |= {f for _, f, _, _ in string.Formatter().parse(self.carte_participant) if f}
        defined = {t.cle for t in self.termes_qc}
        missing = keys - defined
        if missing:
            raise ValueError(f"{self.id}: placeholders without term: {sorted(missing)}")
        return self

    def render_instruction(self, variant: Variant) -> str:
        return self.instruction.format(**{t.cle: getattr(t, variant) for t in self.termes_qc})

    def render_card(self) -> str:
        return self.carte_participant.format(**{t.cle: t.qc for t in self.termes_qc})

    def terms_for(self, variant: Variant) -> list[str]:
        return [getattr(t, variant) for t in self.termes_qc]


def load_task(path: Path) -> Task:
    with open(path, encoding="utf-8") as f:
        return Task.model_validate(yaml.safe_load(f))


def load_tasks(directory: Path = TASKS_DIR) -> dict[str, Task]:
    tasks = {}
    for p in sorted(directory.glob("*.yaml")):
        t = load_task(p)
        if t.id in tasks:
            raise ValueError(f"duplicate task id {t.id}")
        if t.id != p.stem:
            raise ValueError(f"task id {t.id} does not match file name {p.name}")
        tasks[t.id] = t
    return tasks
