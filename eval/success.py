"""Deterministic success: compare the final store with the expected final store.

The expected final store is obtained by replaying the task's expected write
calls on a fresh store (as in τ-bench). The task's ``etat_final`` field is a
human-readable subset of that state; tests check both agree.
"""

from __future__ import annotations

from typing import Any

from env.store import Store, diff_states, get_path
from env.tools import WRITE_TOOLS, call_tool, is_error
from eval.normalize import normalize_state
from tasks.schema import Task


def expected_final_state(task: Task) -> dict[str, Any]:
    store = Store()
    for call in task.appels_attendus:
        if call.outil in WRITE_TOOLS:
            res = call_tool(store, call.outil, dict(call.arguments))
            if is_error(res):
                raise ValueError(f"{task.id}: expected call {call.outil} fails: {res['erreur']}")
    return store.snapshot()


def check_etat_final(task: Task, state: dict[str, Any]) -> list[str]:
    """Return the ``etat_final`` paths that do not hold in ``state``."""
    bad = []
    for path, value in task.etat_final.items():
        try:
            if get_path(state, path) != value:
                bad.append(path)
        except KeyError:
            bad.append(path)
    return bad


def compare_final_state(task: Task, actual: dict[str, Any]) -> tuple[bool, list[dict[str, Any]]]:
    diffs = diff_states(normalize_state(actual), normalize_state(expected_final_state(task)))
    return (not diffs), diffs
