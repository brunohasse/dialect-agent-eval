"""Deploy the Gradio app to a Hugging Face Space.

    HF_TOKEN=... uv run python scripts/deploy_space.py --space <user>/dialect-agent-eval

Uploads the code (no results except the precomputed summary) with a Space
README (YAML front matter) generated here, so the GitHub README stays clean.
Set the Space secrets OPENROUTER_API_KEY, HF_TOKEN and HF_DATASET_REPO in the
Space settings.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import tempfile
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parents[1]
SPACE_README = """---
title: dialect-agent-eval
emoji: 🛍️
colorFrom: blue
colorTo: gray
sdk: gradio
sdk_version: "{gradio_version}"
app_file: run_app.py
pinned: false
license: mit
short_description: Évaluer des agents LLM en français québécois
---

Prototype exploratoire pour discussion — exploratory prototype for discussion.
Code : voir le dépôt du projet.
"""
INCLUDE = ["run_app.py", "requirements.txt", "LICENSE", "agent/**", "app/**", "configs/**", "env/**",
           "eval/**", "runner/**", "simulator/**", "tasks/**", "data/placeholder/**", "tests/golden/**",
           "results/summary/**", "results/demo/**"]
UNPINNED = ("pydantic==", "pydantic-core==")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--space", required=True, help="<user>/<space-name>")
    p.add_argument("--private", action="store_true")
    args = p.parse_args()
    from importlib.metadata import version

    api = HfApi(token=os.environ["HF_TOKEN"])
    api.create_repo(args.space, repo_type="space", space_sdk="gradio", private=args.private, exist_ok=True)
    subprocess.run(["uv", "export", "--no-hashes", "--no-dev", "--format", "requirements-txt",
                    "--output-file", "requirements.txt"], cwd=ROOT, check=True)
    # The Space image installs gradio[mcp], which caps pydantic; let pip pick a compatible one.
    req = ROOT / "requirements.txt"
    lines = req.read_text(encoding="utf-8").splitlines()
    req.write_text("\n".join(l for l in lines if not l.startswith(UNPINNED)) + "\n", encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        readme = Path(tmp) / "README.md"
        readme.write_text(SPACE_README.format(gradio_version=version("gradio")), encoding="utf-8")
        api.upload_file(path_or_fileobj=str(readme), path_in_repo="README.md", repo_id=args.space, repo_type="space")
    api.upload_folder(folder_path=str(ROOT), repo_id=args.space, repo_type="space", allow_patterns=INCLUDE,
                      ignore_patterns=["**/__pycache__/**", "**/*.pyc"], commit_message="deploy")
    print(f"https://huggingface.co/spaces/{args.space}")


if __name__ == "__main__":
    main()
