"""Run one episode end to end and produce its trace + summary.

Used by the batch runner and by the web app, so both share exactly the same
agent, tools and evaluator.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from langchain_core.language_models import BaseChatModel

from agent.graph import UserFn, build_episode_graph, initial_state
from agent.prompts import AGENT_PROMPT_VERSION
from env.store import Store
from eval.evaluate import evaluate_episode
from eval.judge import ComprehensionJudge
from eval.trace import messages_to_events
from tasks.schema import Task


@dataclass
class EpisodeMeta:
    """Everything needed to reproduce an episode; recorded in every trace."""

    task_id: str
    variante: str
    agent_model: str
    simulateur: str  # "generic" | "calibrated" | "human" | "scripted"
    simulateur_model: str | None = None
    seed: int = 0
    run_id: str | None = None
    persona: dict[str, Any] | None = None
    prompt_versions: dict[str, str] = field(default_factory=dict)
    exemples_calibration: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class EpisodeResult:
    episode_id: str
    summary: dict[str, Any]
    events: list[dict[str, Any]]
    final_state: dict[str, Any]


def finalize_episode(
    task: Task,
    meta: EpisodeMeta,
    messages: list[Any],
    store: Store,
    stop_reason: str | None,
    judge: ComprehensionJudge | None,
    started: float,
    episode_id: str | None = None,
) -> EpisodeResult:
    events = messages_to_events(messages)
    evaluation = evaluate_episode(task, store.snapshot(), events, meta.variante, judge)
    episode_id = episode_id or uuid.uuid4().hex[:12]
    versions = {"agent": AGENT_PROMPT_VERSION, **meta.prompt_versions}
    summary = {
        "episode_id": episode_id,
        "run_id": meta.run_id,
        "task_id": task.id,
        "variante": meta.variante,
        "agent_model": meta.agent_model,
        "simulateur": meta.simulateur,
        "simulateur_model": meta.simulateur_model,
        "seed": meta.seed,
        "persona": meta.persona,
        "prompt_versions": versions,
        "exemples_calibration": meta.exemples_calibration,
        "fin": stop_reason or "agent",
        "duree_s": round(time.time() - started, 2),
        **meta.extra,
        **evaluation,
    }
    for e in events:
        e["episode_id"] = episode_id
    return EpisodeResult(episode_id, summary, events, store.snapshot())


def run_episode(
    task: Task,
    meta: EpisodeMeta,
    agent_model: BaseChatModel,
    user_fn: UserFn,
    judge: ComprehensionJudge | None = None,
    max_agent_steps: int = 30,
    max_user_turns: int = 15,
) -> EpisodeResult:
    store = Store()  # fresh store copy: reset at the start of every episode
    graph = build_episode_graph(
        agent_model, store, user_fn, max_agent_steps=max_agent_steps, max_user_turns=max_user_turns
    )
    started = time.time()
    state = graph.invoke(initial_state(), config={"recursion_limit": 4 * (max_agent_steps + max_user_turns) + 10})
    return finalize_episode(task, meta, state["messages"], store, state.get("stop_reason"), judge, started)


def write_episode(result: EpisodeResult, run_dir: Path) -> None:
    traces = run_dir / "traces"
    traces.mkdir(parents=True, exist_ok=True)
    with open(traces / f"{result.episode_id}.jsonl", "w", encoding="utf-8") as f:
        header = {"type": "meta", **{k: v for k, v in result.summary.items() if k not in ("diff_etat",)}}
        f.write(json.dumps(header, ensure_ascii=False, default=str) + "\n")
        for e in result.events:
            f.write(json.dumps({"type": "evenement", **e}, ensure_ascii=False, default=str) + "\n")
    with open(run_dir / "episodes.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(result.summary, ensure_ascii=False, default=str) + "\n")
