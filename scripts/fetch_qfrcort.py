"""Download QFrCoRT / QFrCoRE from the original source (not copied into the repo).

The datasets are published on Hugging Face (graalul/QFrCoRE_QFrCoRT) under
CC BY-NC 4.0, which differs from this repository's MIT license, so the data is
downloaded locally (data/external/, git-ignored) instead of being committed.

The script also reports which of the tasks' Québécois terms marked
``source: QFrCoRT`` are attested in the downloaded QFrCoRT file.

    uv run python scripts/fetch_qfrcort.py
"""

from __future__ import annotations

import json
import sys
import unicodedata
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tasks.schema import load_tasks  # noqa: E402

BASE = "https://huggingface.co/datasets/graalul/QFrCoRE_QFrCoRT/resolve/main/"
FILES = {"qfrcort.jsonl": "qfrcort/qfrcort_test.jsonl", "qfrcore.jsonl": "qfrcore/QFrCoRE_test.jsonl"}
OUT = ROOT / "data" / "external"


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.casefold())
    return "".join(c for c in s if not unicodedata.combining(c))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, remote in FILES.items():
        dest = OUT / name
        if not dest.exists():
            print(f"downloading {remote} …")
            urllib.request.urlretrieve(BASE + remote, dest)
    entries = [json.loads(line) for line in (OUT / "qfrcort.jsonl").read_text(encoding="utf-8").splitlines()]
    headwords = set()
    for e in entries:
        for w in e["terme"].split("/"):
            headwords.add(_norm(w.strip()))
    print(f"QFrCoRT: {len(entries)} entries (license CC BY-NC 4.0)")
    for task in load_tasks().values():
        for t in task.termes_qc:
            if t.source != "QFrCoRT":
                continue
            words = _norm(t.qc).split()
            found = any(_norm(h).startswith(w[:5]) for w in words for h in headwords if len(w) >= 3)
            print(f"  {'✓' if found else '?'} {task.id:<28} {t.qc}")


if __name__ == "__main__":
    main()
