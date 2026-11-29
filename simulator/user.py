"""LLM user simulator (generic or calibrated).

The simulator sees the conversation from the customer's side: the agent's
messages become the "user" turns of the simulator's own chat, its previous
messages become its "assistant" turns. It never sees tool calls or results.
"""

from __future__ import annotations

import random
from typing import Any, Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage

from eval.trace import STOP_TOKEN, _text
from simulator.examples import Excerpt
from simulator.prompts import (
    LEXIQUE_QC,
    LEXIQUE_REF,
    SIM_PROMPT_VERSION,
    SIM_SYSTEM_TEMPLATE,
    STYLE_CALIBRATED,
    STYLE_GENERIC,
    format_persona,
)
from tasks.schema import Task

SimVariant = Literal["generic", "calibrated"]


def pick_persona(personas: list[dict[str, Any]], seed: int) -> dict[str, Any]:
    return random.Random(seed).choice(personas)


def build_system_prompt(
    task: Task,
    variant: str,
    persona: dict[str, Any],
    examples: list[Excerpt] | None = None,
) -> str:
    if variant == "qc":
        uses = [f"« {t.qc} » ({t.sens})" for t in task.termes_qc]
        forbidden = sorted({t.ref for t in task.termes_qc})
        lexique = LEXIQUE_QC.format(
            termes_qc=", ".join(uses) if uses else "(aucun)",
            termes_interdits=", ".join(f"« {w} »" for w in forbidden) if forbidden else "(aucun)",
        )
    else:
        lexique = LEXIQUE_REF.format(termes_ref=", ".join(f"« {t.ref} »" for t in task.termes_qc) or "(aucun)")
    style = (
        STYLE_CALIBRATED.format(exemples="\n\n---\n\n".join(e.text for e in examples)) if examples else STYLE_GENERIC
    )
    return SIM_SYSTEM_TEMPLATE.format(
        persona=format_persona(persona),
        instruction=task.render_instruction(variant),  # type: ignore[arg-type]
        nom_complet=task.client.nom_complet,
        courriel=task.client.courriel,
        code_postal=task.client.code_postal,
        lexique=lexique,
        style=style,
    )


def flip_roles(messages: list[AnyMessage]) -> list[AnyMessage]:
    """Agent text → HumanMessage, customer text → AIMessage; tool traffic dropped."""
    out: list[AnyMessage] = []
    for m in messages:
        if isinstance(m, AIMessage):
            text = _text(m.content).strip()
            if text:
                out.append(HumanMessage(content=text))
        elif isinstance(m, HumanMessage):
            out.append(AIMessage(content=_text(m.content)))
    return out


class SimulatedUser:
    prompt_version = SIM_PROMPT_VERSION

    def __init__(
        self,
        model: BaseChatModel,
        task: Task,
        variant: str,
        persona: dict[str, Any],
        examples: list[Excerpt] | None = None,
    ):
        self.model = model
        self.task = task
        self.variant = variant
        self.persona = persona
        self.examples = examples or []
        self.sim_variant: SimVariant = "calibrated" if self.examples else "generic"
        self.system_prompt = build_system_prompt(task, variant, persona, self.examples)

    def __call__(self, messages: list[AnyMessage]) -> str:
        convo = flip_roles(messages)
        if not convo or not isinstance(convo[0], HumanMessage):
            convo.insert(0, HumanMessage(content="(Le clavardage commence.)"))
        resp = self.model.invoke([SystemMessage(content=self.system_prompt), *convo])
        text = _text(resp.content).strip()
        return text or STOP_TOKEN
