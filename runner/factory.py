"""Build agents, simulated users and judges from the YAML configs."""

from __future__ import annotations

import zlib
from pathlib import Path
from typing import Any

import configs
from agent.models import make_chat_model
from eval.judge import ComprehensionJudge, LLMJudge, RuleJudge
from simulator.examples import Conversation, load_conversations, select_examples, split_by_participant
from simulator.user import SimulatedUser, pick_persona
from tasks.schema import Task


def episode_seed(base_seed: int, task_id: str, rep: int) -> int:
    return (base_seed * 1_000_003 + zlib.crc32(task_id.encode()) + rep) % (2**31)


def make_judge(kind: str) -> ComprehensionJudge | None:
    if kind == "none":
        return None
    if kind == "rule":
        return RuleJudge()
    if kind == "llm":
        cfg = configs.models()["judge"]
        return LLMJudge(make_chat_model(cfg["model"], temperature=cfg.get("temperature", 0.0)))
    raise ValueError(f"unknown judge {kind!r}")


def calibration_set(source: Path | None = None) -> tuple[list[Conversation], list[Conversation]]:
    seed = configs.limits()["calibration"]["split_seed"]
    return split_by_participant(load_conversations(source), seed=seed)


def make_simulated_user(
    task: Task,
    variant: str,
    sim_variant: str,
    seed: int,
    calibration: list[Conversation] | None = None,
    sim_model: Any = None,
) -> tuple[SimulatedUser, dict[str, Any]]:
    """Return the simulator and the metadata to record in the trace."""
    cfg = configs.models()["simulator"]
    model = sim_model or make_chat_model(cfg["model"], temperature=cfg.get("temperature", 0.7), seed=seed)
    persona = pick_persona(configs.personas(), seed)
    examples = []
    if sim_variant == "calibrated":
        k = configs.limits()["calibration"]["n_examples"]
        examples = select_examples(calibration or [], task.id, k=k, seed=seed)
        if not examples:
            raise ValueError("calibrated simulator requested but no calibration conversations are available")
    user = SimulatedUser(model, task, variant, persona, examples)
    meta = {
        "simulateur_model": cfg["model"],
        "persona": persona,
        "exemples_calibration": [e.conversation_id for e in examples],
        "prompt_versions": {"simulateur": user.prompt_version},
    }
    return user, meta
