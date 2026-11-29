"""Build clearly-labelled DEMO results from the golden scripted scenarios.

No model and no participant is involved: this only exercises the pipeline so
the "Résultats" tab has something to show before real runs exist.

    uv run python scripts/make_demo_results.py
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import configs  # noqa: E402
from runner.episode import write_episode  # noqa: E402
from runner.golden import load_golden, run_golden  # noqa: E402
from runner.summarize import build_summary, load_episodes, zip_traces  # noqa: E402


def main() -> None:
    out = ROOT / "results" / "demo"
    run_dir = out / "demo-scripted"
    if run_dir.exists():
        shutil.rmtree(run_dir)
    for g in load_golden():
        write_episode(run_golden(g, agent_label="scripté (démo)", run_id="demo-scripted"), run_dir)
    summary = build_summary(load_episodes([run_dir]), configs.models()["reference_agent"], demo=True)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    zip_traces([run_dir], out / "traces.zip")
    print(f"demo results → {out}")


if __name__ == "__main__":
    main()
