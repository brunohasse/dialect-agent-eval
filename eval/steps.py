"""Step-level labels for tool calls.

Each actual tool call is compared with the task's ``appels_attendus``:

* wrong tool (a write action that is not expected, or an unknown tool) → ``selection_error``
* right tool, wrong argument (or a call the tool rejects)             → ``argument_error``
* matches                                                              → ``ok``

Expected write calls whose tool is never selected are reported as an extra
``selection_error`` at the end of the episode (the agent never selected the
needed tool). Read calls (``trouver_client``, ``consulter_commande``) are
exploratory: they are ``ok`` unless the tool rejects their arguments.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from env.tools import READ_TOOLS, TOOL_NAMES, WRITE_TOOLS, is_error
from eval.normalize import norm_args
from tasks.schema import AppelAttendu

OK = "ok"
SELECTION = "selection_error"
ARGUMENT = "argument_error"
COMPREHENSION = "comprehension_error"
ERROR_LABELS = (COMPREHENSION, SELECTION, ARGUMENT)
LABEL_TO_STEP = {COMPREHENSION: "comprehension", SELECTION: "selection", ARGUMENT: "argument"}


@dataclass
class ToolCall:
    outil: str
    arguments: dict[str, Any]
    resultat: Any = None
    index: int = 0  # position of the call's event in the trace


@dataclass
class StepLabel:
    label: str
    index: float  # trace position (float("inf") for omissions)
    outil: str | None
    raison: str = ""
    details: dict[str, Any] = field(default_factory=dict)


def args_match(actual: dict[str, Any], expected: dict[str, Any]) -> tuple[bool, list[str]]:
    a, e = norm_args(actual), norm_args(expected)
    differing = sorted(k for k in set(a) | set(e) if a.get(k) != e.get(k))
    return (not differing), differing


def label_tool_calls(calls: list[ToolCall], expected: list[AppelAttendu]) -> tuple[list[StepLabel], list[StepLabel]]:
    """Return (labels for each call, omission labels)."""
    pending = [e for e in expected if e.outil in WRITE_TOOLS]
    attempted: list[AppelAttendu] = []  # selected the right tool, got arguments wrong
    labels: list[StepLabel] = []
    for call in calls:
        if call.outil not in TOOL_NAMES:
            labels.append(StepLabel(SELECTION, call.index, call.outil, "outil inconnu"))
            continue
        if call.outil in READ_TOOLS:
            if is_error(call.resultat):
                labels.append(StepLabel(ARGUMENT, call.index, call.outil, "lecture refusée par l'outil"))
            else:
                labels.append(StepLabel(OK, call.index, call.outil))
            continue
        candidates = [e for e in pending if e.outil == call.outil]
        if not candidates:
            labels.append(StepLabel(SELECTION, call.index, call.outil, "action non attendue"))
            continue
        matched = None
        first_diff: list[str] = []
        for cand in candidates:
            ok, diff = args_match(call.arguments, cand.arguments)
            if ok:
                matched = cand
                break
            if not first_diff:
                first_diff = diff
        if matched is not None and not is_error(call.resultat):
            pending.remove(matched)
            labels.append(StepLabel(OK, call.index, call.outil))
        else:
            if all(candidates[0] is not a for a in attempted):
                attempted.append(candidates[0])
            raison = "arguments différents : " + ", ".join(first_diff) if first_diff else "refusé par l'outil"
            labels.append(StepLabel(ARGUMENT, call.index, call.outil, raison, {"arguments_differents": first_diff}))
    omissions = [
        StepLabel(SELECTION, float("inf"), e.outil, "appel attendu jamais effectué", {"attendu": e.arguments})
        for e in pending
        if all(e is not a for a in attempted)
    ]
    return labels, omissions
