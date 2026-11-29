"""Persist human conversations.

Always written locally (results/human/); also pushed to a PRIVATE Hugging Face
dataset when HF_TOKEN and HF_DATASET_REPO are set (e.g. as Space secrets).
No names or emails of participants are stored: only a random participant id.
"""

from __future__ import annotations

import io
import logging
import os
from pathlib import Path

from runner.episode import EpisodeResult, write_episode

log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
HUMAN_DIR = ROOT / "results" / "human"


def save_human_episode(result: EpisodeResult, directory: Path = HUMAN_DIR) -> str:
    write_episode(result, directory)
    trace_path = directory / "traces" / f"{result.episode_id}.jsonl"
    repo = os.environ.get("HF_DATASET_REPO")
    token = os.environ.get("HF_TOKEN")
    if not (repo and token):
        return f"local:{trace_path.relative_to(ROOT)}"
    try:
        from huggingface_hub import HfApi

        api = HfApi(token=token)
        api.create_repo(repo, repo_type="dataset", private=True, exist_ok=True)
        api.upload_file(
            path_or_fileobj=io.BytesIO(trace_path.read_bytes()),
            path_in_repo=f"conversations/{result.episode_id}.jsonl",
            repo_id=repo,
            repo_type="dataset",
            commit_message=f"conversation {result.episode_id}",
        )
        return f"hf:{repo}"
    except Exception as e:  # noqa: BLE001 - never lose the local copy because of the upload
        log.exception("upload to HF dataset failed")
        return f"local:{trace_path.relative_to(ROOT)} (envoi HF échoué : {type(e).__name__})"

