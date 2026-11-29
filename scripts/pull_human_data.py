"""Download human conversations from the private HF dataset into results/human/.

Needs HF_TOKEN and HF_DATASET_REPO (in .env). Rebuilds results/human/episodes.jsonl
from the trace headers so runner.summarize and the calibrated simulator can use them.

    uv run python scripts/pull_human_data.py
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from dotenv import load_dotenv
from huggingface_hub import snapshot_download

ROOT = Path(__file__).resolve().parents[1]
HUMAN = ROOT / "results" / "human"


def main() -> None:
    load_dotenv(ROOT / ".env")
    repo, token = os.environ["HF_DATASET_REPO"], os.environ["HF_TOKEN"]
    local = Path(snapshot_download(repo, repo_type="dataset", token=token, allow_patterns=["conversations/*.jsonl"]))
    traces = HUMAN / "traces"
    traces.mkdir(parents=True, exist_ok=True)
    rows = []
    for f in sorted((local / "conversations").glob("*.jsonl")):
        shutil.copy(f, traces / f.name)
        header = json.loads(f.read_text(encoding="utf-8").splitlines()[0])
        rows.append({k: v for k, v in header.items() if k != "type"})
    with open(HUMAN / "episodes.jsonl", "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(rows)} conversations → {HUMAN}")


if __name__ == "__main__":
    main()
