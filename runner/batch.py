"""Batch runs: tasks × agent models × variants × repetitions.

Example:
    uv run python -m runner.batch --agents openai/gpt-4.1-mini --simulator generic --reps 5
    uv run python -m runner.batch --agents all --simulator calibrated --variants qc ref --reps 3

Writes results/runs/<run_id>/{run.json, episodes.jsonl, traces/*.jsonl}.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from dotenv import load_dotenv

import configs
from agent.models import make_chat_model
from eval.judge import JUDGE_PROMPT_VERSION
from runner.episode import EpisodeMeta, run_episode, write_episode
from runner.factory import calibration_set, episode_seed, make_judge, make_simulated_user
from tasks.schema import load_tasks

ROOT = Path(__file__).resolve().parents[1]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--agents", nargs="+", default=["reference"], help="model ids, 'reference' or 'all'")
    p.add_argument("--tasks", nargs="+", default=["all"], help="task ids or 'all'")
    p.add_argument("--variants", nargs="+", default=["qc"], choices=["qc", "ref"])
    p.add_argument("--simulator", default="generic", choices=["generic", "calibrated"])
    p.add_argument("--conversations", type=Path, default=None,
                   help="human conversations (dir of traces) for calibration; default: placeholders")
    p.add_argument("--heldout-only", action="store_true",
                   help="only run tasks that appear in the held-out half of the human conversations")
    p.add_argument("--reps", type=int, default=5)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--judge", default="rule", choices=["rule", "llm", "none"])
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--run-id", default=None)
    p.add_argument("--out", type=Path, default=ROOT / "results" / "runs")
    return p.parse_args(argv)


def resolve_agents(names: list[str]) -> list[str]:
    cfg = configs.models()
    if names == ["all"]:
        return configs.agent_ids()
    return [cfg["reference_agent"] if n == "reference" else n for n in names]


def main(argv: list[str] | None = None) -> int:
    load_dotenv(ROOT / ".env")
    args = parse_args(argv)
    lim = configs.limits()["episode"]
    all_tasks = load_tasks()
    task_ids = list(all_tasks) if args.tasks == ["all"] else args.tasks
    calib, held = calibration_set(args.conversations)
    if args.heldout_only:
        held_tasks = {c.task_id for c in held}
        task_ids = [t for t in task_ids if t in held_tasks]
    agents = resolve_agents(args.agents)

    run_id = args.run_id or time.strftime("%Y%m%d-%H%M%S") + f"-{args.simulator}"
    run_dir = args.out / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "run.json").write_text(json.dumps({
        "run_id": run_id, "agents": agents, "tasks": task_ids, "variants": args.variants,
        "simulator": args.simulator, "simulator_model": configs.models()["simulator"]["model"],
        "reps": args.reps, "seed": args.seed, "judge": args.judge, "judge_prompt": JUDGE_PROMPT_VERSION,
        "calibration_conversations": [c.conversation_id for c in calib] if args.simulator == "calibrated" else [],
        "limits": lim,
    }, ensure_ascii=False, indent=2))

    judge = make_judge(args.judge)
    lock = threading.Lock()
    jobs = [(a, t, v, r) for a in agents for t in task_ids for v in args.variants for r in range(args.reps)]
    print(f"[{run_id}] {len(jobs)} episodes → {run_dir}")

    def job(agent_id: str, task_id: str, variant: str, rep: int):
        task = all_tasks[task_id]
        seed = episode_seed(args.seed, task_id, rep)
        user, sim_meta = make_simulated_user(task, variant, args.simulator, seed, calib)
        agent = make_chat_model(agent_id, temperature=lim["agent_temperature"], seed=seed)
        meta = EpisodeMeta(
            task_id=task_id, variante=variant, agent_model=agent_id, simulateur=args.simulator,
            simulateur_model=sim_meta["simulateur_model"], seed=seed, run_id=run_id,
            persona=sim_meta["persona"], exemples_calibration=sim_meta["exemples_calibration"],
            prompt_versions={**sim_meta["prompt_versions"], "juge": JUDGE_PROMPT_VERSION},
            extra={"rep": rep},
        )
        return run_episode(task, meta, agent, user, judge, lim["max_agent_steps"], lim["max_user_turns"])

    n_ok = n_fail = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(job, *j): j for j in jobs}
        for fut in as_completed(futures):
            j = futures[fut]
            try:
                res = fut.result()
                with lock:
                    write_episode(res, run_dir)
                n_ok += 1
                s = res.summary
                fe = s["premiere_erreur"]["etape"] if s["premiere_erreur"] else "-"
                print(f"  {'✓' if s['succes'] else '✗'} {j[0]:<42} {j[1]:<28} {j[2]} rep{j[3]}  1re erreur: {fe}")
            except Exception:  # noqa: BLE001 - keep the batch going, log the failure
                n_fail += 1
                with lock, open(run_dir / "errors.log", "a", encoding="utf-8") as f:
                    f.write(f"{j}\n{traceback.format_exc()}\n")
                print(f"  ! {j} failed (see errors.log)", file=sys.stderr)
    print(f"[{run_id}] done: {n_ok} episodes, {n_fail} failures")
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
