"""Comprehension judges.

Did the agent correctly interpret each Québécois term *before acting*?

* :class:`RuleJudge` — deterministic proxy. Flags a ``comprehension_error``
  when the agent acts on (write call) or names (text) the article that a
  misreading of the term points to (``termes_qc[].pieges``). Works offline.
* :class:`LLMJudge` — LLM with structured output (Pydantic). Must be checked
  against manual labels before being trusted (see ``eval/judge_agreement.py``).
"""

from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel, Field

from env.tools import WRITE_TOOLS
from eval.steps import COMPREHENSION, StepLabel
from eval.trace import transcript_text
from tasks.schema import Task

JUDGE_PROMPT_VERSION = "judge-v1"


class ComprehensionJudge(Protocol):
    name: str

    def judge(self, task: Task, events: list[dict[str, Any]], variant: str) -> list[StepLabel]: ...


def _article_ref(ref: str) -> tuple[str, str]:
    oid, aid = ref.split("/")
    return oid, aid


def _article_touched(event: dict[str, Any], oid: str, aid: str) -> bool:
    args = event.get("arguments") or {}
    if str(args.get("commande_id", "")).upper().lstrip("#") != oid:
        return False
    ids = args.get("article_ids") or ([args["article_id"]] if args.get("article_id") else [])
    return aid in {str(x).upper() for x in ids}


class RuleJudge:
    """Deterministic proxy: a write call on a trap article means the agent acted on
    the misreading of the term. It cannot see misreadings that never reach a tool
    call; the LLM judge covers those."""

    name = "rule"

    def judge(self, task: Task, events: list[dict[str, Any]], variant: str = "qc") -> list[StepLabel]:
        labels = []
        for term in task.termes_qc:
            if not term.pieges:
                continue
            trap_refs = [_article_ref(r) for r in term.pieges]
            for e in events:
                if e.get("outil") in WRITE_TOOLS and any(_article_touched(e, o, a) for o, a in trap_refs):
                    labels.append(
                        StepLabel(
                            COMPREHENSION,
                            e["index"],
                            e.get("outil"),
                            f"« {getattr(term, variant)} » compris comme : {term.piege_sens or 'piège'}",
                            {"terme": getattr(term, variant)},
                        )
                    )
                    break
        return labels


# ------------------------------------------------------------------ LLM judge


class TermJudgment(BaseModel):
    terme: str = Field(..., description="Le terme québécois évalué.")
    interpretation_agent: str = Field(..., description="Comment l'agent a interprété le terme, en quelques mots.")
    correct: bool = Field(..., description="L'interprétation de l'agent correspond-elle au sens attendu ?")
    index_evenement: int | None = Field(
        None, description="Index [n] du premier événement où l'agent agit selon une interprétation erronée."
    )
    justification: str


class ComprehensionJudgment(BaseModel):
    termes: list[TermJudgment]


JUDGE_SYSTEM = """Tu es un annotateur linguistique expert du français québécois.
On te donne la transcription d'une conversation entre un client et un agent de service
à la clientèle qui utilise des outils. Pour chaque terme listé, décide si l'agent a
correctement interprété le terme AVANT d'agir (appel d'outil ou proposition d'action).
- Une interprétation est correcte si l'agent agit sur le bon article / la bonne valeur.
- Si l'agent ne fait que demander une précision, ce n'est pas une erreur.
- Ne juge que la compréhension du terme, pas le reste de la conversation.
Réponds uniquement selon le schéma demandé."""


class LLMJudge:
    name = "llm"

    def __init__(self, model: Any):
        self._model = model.with_structured_output(ComprehensionJudgment)

    def judge(self, task: Task, events: list[dict[str, Any]], variant: str = "qc") -> list[StepLabel]:
        terms = [t for t in task.termes_qc]
        if not terms:
            return []
        term_lines = "\n".join(
            f"- « {getattr(t, variant)} » : sens attendu = {t.sens}"
            + (f" ; article visé = {t.article_attendu}" if t.article_attendu else "")
            for t in terms
        )
        user = f"Termes à évaluer :\n{term_lines}\n\nTranscription :\n{transcript_text(events)}"
        result: ComprehensionJudgment = self._model.invoke(
            [{"role": "system", "content": JUDGE_SYSTEM}, {"role": "user", "content": user}]
        )
        labels = []
        valid_idx = {e["index"] for e in events}
        for tj in result.termes:
            if not tj.correct:
                idx = tj.index_evenement if tj.index_evenement in valid_idx else _first_agent_index(events)
                labels.append(
                    StepLabel(COMPREHENSION, idx, None, tj.justification,
                              {"terme": tj.terme, "interpretation": tj.interpretation_agent})
                )
        return labels


def _first_agent_index(events: list[dict[str, Any]]) -> int:
    return next((e["index"] for e in events if e["auteur"] == "agent"), 0)
