"""Golden scenarios: scripted user + scripted agent → known labels.

Used by the evaluator tests (``tests/test_golden.py``) and by the offline demo
(``scripts/make_demo_results.py``), so the whole pipeline runs without an API key.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from langchain_core.messages import AIMessage

from agent.models import ScriptedChatModel
from eval.judge import RuleJudge
from runner.episode import EpisodeMeta, EpisodeResult, run_episode
from simulator.scripted import ScriptedUser
from tasks.schema import load_tasks

GOLDEN_DIR = Path(__file__).resolve().parents[1] / "tests" / "golden"


def load_golden(directory: Path = GOLDEN_DIR) -> list[dict[str, Any]]:
    return [yaml.safe_load(p.read_text(encoding="utf-8")) for p in sorted(directory.glob("*.yaml"))]


def scripted_agent(steps: list[dict[str, Any]]) -> ScriptedChatModel:
    responses, n = [], 0
    for step in steps:
        calls = []
        for c in step.get("appels", []):
            n += 1
            calls.append({"name": c["outil"], "args": c["arguments"], "id": f"call_{n}", "type": "tool_call"})
        responses.append(AIMessage(content=step.get("texte", ""), tool_calls=calls))
    return ScriptedChatModel(responses=responses)


def run_golden(scenario: dict[str, Any], agent_label: str = "scripted", run_id: str | None = None) -> EpisodeResult:
    task = load_tasks()[scenario["task"]]
    meta = EpisodeMeta(
        task_id=task.id,
        variante=scenario.get("variante", "qc"),
        agent_model=agent_label,
        simulateur=scenario.get("simulateur", "scripted"),
        run_id=run_id,
        extra={"golden": scenario["id"]},
    )
    return run_episode(task, meta, scripted_agent(scenario["agent"]), ScriptedUser(scenario["utilisateur"]), RuleJudge())
