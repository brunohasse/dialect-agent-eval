"""Golden traces: known scripted episode → known labels (plan §10)."""

import json

import pytest

from runner.episode import write_episode
from runner.golden import load_golden, run_golden

GOLDEN = load_golden()


@pytest.mark.parametrize("scenario", GOLDEN, ids=lambda g: g["id"])
def test_golden_labels(scenario):
    s = run_golden(scenario).summary
    exp = scenario["attendu"]
    assert s["succes"] is exp["succes"]
    assert (s["premiere_erreur"] or {}).get("etape") == exp["premiere_erreur"]
    assert s["labels"] == exp["labels"]
    assert s["propagation"] == exp["propagation"]
    assert s["recuperation"] == exp["recuperation"]


def test_gate1_full_episode_trace_is_written(tmp_path):
    """Gate 1: one full episode runs end to end and is labelled."""
    res = run_golden(GOLDEN[0], run_id="test")
    write_episode(res, tmp_path)
    lines = (tmp_path / "traces" / f"{res.episode_id}.jsonl").read_text(encoding="utf-8").splitlines()
    meta, events = json.loads(lines[0]), [json.loads(x) for x in lines[1:]]
    assert meta["type"] == "meta" and meta["task_id"] == "t01_echange_tuque"
    for key in ("seed", "agent_model", "prompt_versions", "simulateur"):
        assert key in meta
    calls = [e for e in events if e["outil"]]
    assert calls and all(e["label"] for e in calls) and all(e["resultat"] is not None for e in calls)
    assert {"index", "tour", "auteur", "texte", "outil", "arguments", "resultat", "label"} <= set(events[0])
    assert (tmp_path / "episodes.jsonl").exists()
