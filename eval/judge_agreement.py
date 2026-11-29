"""Check a comprehension judge against manual labels before trusting it.

Manual labels: a CSV with columns ``episode_id,terme,correct`` (correct = 1 if
the agent interpreted the term correctly before acting, 0 otherwise). Template:
``data/manual_labels_template.csv``.

    uv run python -m eval.judge_agreement --traces results/runs/<run>/traces \
        --labels data/manual_labels.csv --judge llm
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from tasks.schema import load_tasks


def cohen_kappa(a: list[int], b: list[int]) -> float:
    n = len(a)
    if n == 0:
        return float("nan")
    po = sum(x == y for x, y in zip(a, b)) / n
    pa1, pb1 = sum(a) / n, sum(b) / n
    pe = pa1 * pb1 + (1 - pa1) * (1 - pb1)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def load_trace(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    meta, events = {}, []
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row.get("type") == "meta":
            meta = row
        else:
            events.append({k: v for k, v in row.items() if k != "type"})
    return meta, events


def agreement(judge: Any, traces_dir: Path, labels_csv: Path) -> dict[str, Any]:
    tasks = load_tasks()
    with open(labels_csv, encoding="utf-8") as f:
        manual = list(csv.DictReader(f))
    by_episode: dict[str, list[dict[str, str]]] = {}
    for row in manual:
        by_episode.setdefault(row["episode_id"], []).append(row)
    human, model, rows = [], [], []
    for ep_id, ep_rows in by_episode.items():
        meta, events = load_trace(traces_dir / f"{ep_id}.jsonl")
        task = tasks[meta["task_id"]]
        flagged = {lab.details.get("terme", "").casefold() for lab in judge.judge(task, events, meta["variante"])}
        for r in ep_rows:
            h = int(r["correct"])
            m = 0 if r["terme"].casefold() in flagged else 1
            human.append(h)
            model.append(m)
            rows.append({"episode_id": ep_id, "terme": r["terme"], "manuel": h, "juge": m})
    n = len(human)
    return {
        "n": n,
        "accord": sum(h == m for h, m in zip(human, model)) / n if n else float("nan"),
        "kappa": cohen_kappa(human, model),
        "desaccords": [r for r in rows if r["manuel"] != r["juge"]],
    }


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--traces", type=Path, required=True)
    p.add_argument("--labels", type=Path, required=True)
    p.add_argument("--judge", default="llm", choices=["llm", "rule"])
    args = p.parse_args(argv)
    from runner.factory import make_judge

    res = agreement(make_judge(args.judge), args.traces, args.labels)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
