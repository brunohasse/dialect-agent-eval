"""Episode-level evaluation: success, step labels, first error, propagation."""

from __future__ import annotations

from typing import Any

from eval.judge import ComprehensionJudge
from eval.steps import ERROR_LABELS, LABEL_TO_STEP, OK, StepLabel, label_tool_calls
from eval.success import compare_final_state
from eval.trace import tool_calls_from_events
from tasks.schema import Task

# when two labels share a trace position, the comprehension error comes first:
# the misreading precedes the tool call that it corrupts.
_PRIORITY = {"comprehension_error": 0, "selection_error": 1, "argument_error": 2, "ok": 3}


def evaluate_episode(
    task: Task,
    final_state: dict[str, Any],
    events: list[dict[str, Any]],
    variant: str = "qc",
    judge: ComprehensionJudge | None = None,
) -> dict[str, Any]:
    """Label ``events`` in place and return the per-episode evaluation fields."""
    success, diffs = compare_final_state(task, final_state)
    call_labels, omissions = label_tool_calls(tool_calls_from_events(events), task.appels_attendus)
    comp_labels = judge.judge(task, events, variant) if judge else []

    by_index = {e["index"]: e for e in events}
    for lab in call_labels:
        by_index[lab.index]["label"] = lab.label
        if lab.raison:
            by_index[lab.index]["raison"] = lab.raison
    for lab in comp_labels:
        ev = by_index.get(lab.index)
        if ev is not None:
            ev["label_comprehension"] = lab.label
            ev["raison_comprehension"] = lab.raison

    all_labels: list[StepLabel] = call_labels + omissions + comp_labels
    errors = sorted(
        (lab for lab in all_labels if lab.label in ERROR_LABELS),
        key=lambda lab: (lab.index, _PRIORITY[lab.label]),
    )
    first = errors[0] if errors else None
    counts = {lab: 0 for lab in (OK, *ERROR_LABELS)}
    for lab in all_labels:
        counts[lab.label] += 1

    return {
        "succes": success,
        "diff_etat": diffs,
        "labels": counts,
        "omissions": [{"outil": o.outil, "attendu": o.details.get("attendu")} for o in omissions],
        "premiere_erreur": (
            {
                "etape": LABEL_TO_STEP[first.label],
                "label": first.label,
                "index": None if first.index == float("inf") else first.index,
                "outil": first.outil,
                "raison": first.raison,
            }
            if first
            else None
        ),
        # an error happened: did it reach the final state (propagated) or did the agent recover?
        "propagation": (not success) if first else None,
        "recuperation": success if first else None,
        "n_tours": sum(1 for e in events if e["auteur"] == "utilisateur"),
        "n_appels_outils": sum(1 for e in events if e.get("outil")),
        "juge": getattr(judge, "name", None),
    }
