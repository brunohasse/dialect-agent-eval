import json

import pytest

from agent.models import MissingAPIKey, make_chat_model
from runner.episode import write_episode
from runner.golden import load_golden, run_golden
from runner.summarize import build_summary, load_episodes


def test_openrouter_requires_key(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(MissingAPIKey):
        make_chat_model("openai/gpt-4.1-mini")


def test_openrouter_model_is_configured(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test")
    m = make_chat_model("openai/gpt-4.1-mini", seed=3)
    assert m.model_name == "openai/gpt-4.1-mini"
    assert "openrouter.ai" in str(m.openai_api_base) and m.temperature == 0.0


def test_openrouter_output_is_capped(monkeypatch):
    # Without max_tokens OpenRouter reserves the model's full output (65k for Gemini 2.5 Flash)
    # and refuses with 402 on a key with a small credit limit.
    import configs

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test")
    assert make_chat_model("google/gemini-2.5-flash").max_tokens == configs.limits()["episode"]["max_output_tokens"]
    assert make_chat_model("google/gemini-2.5-flash", max_tokens=99).max_tokens == 99


def test_summary_with_fake_groups(tmp_path):
    for g in load_golden():
        for sim in ("generic", "calibrated", "human"):
            res = run_golden({**g, "simulateur": sim}, agent_label="openai/gpt-4.1-mini", run_id=sim)
            write_episode(res, tmp_path / sim)
    eps = load_episodes([tmp_path / s for s in ("generic", "calibrated", "human")])
    s = build_summary(eps, "openai/gpt-4.1-mini")
    json.dumps(s)  # valid JSON (no NaN objects)
    fid = s["fidelite"]
    assert set(fid["groupes"]) == {"human", "generic", "calibrated"}
    assert fid["comparaisons"]["calibrated"]["ecart_succes_abs"] == 0
    assert len(s["par_modele"]) == 2


def test_app_builds():
    from app.main import build_app

    assert build_app() is not None


def test_openrouter_calls_are_rate_limited_per_model(monkeypatch):
    # New OpenRouter accounts get 20 requests/minute per model; a batch with several workers
    # shares one limiter per model id instead of tripping 429s.
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test")
    a = make_chat_model("google/gemini-3.6-flash")
    b = make_chat_model("google/gemini-3.6-flash", seed=1)
    c = make_chat_model("openai/gpt-4.1-mini")
    assert a.rate_limiter is not None and a.rate_limiter is b.rate_limiter
    assert c.rate_limiter is not a.rate_limiter


def test_summary_records_simulators_itself():
    # results/runs/ is git-ignored: the app must not need run.json to say which simulator was used.
    eps = [
        {"simulateur": "generic", "simulateur_model": "google/gemini-3.6-flash",
         "prompt_versions": {"simulateur": "sim-v2"}, "agent_model": "a/b", "variante": "qc", "task_id": "t1"},
        {"simulateur": "human", "simulateur_model": None, "prompt_versions": {}, "agent_model": "a/b",
         "variante": "qc", "task_id": "t1"},
    ]
    sims = build_summary([dict(e, succes=True, premiere_erreur=None, propagation=None, recuperation=None,
                               n_tours=4, labels={}, rep=0) for e in eps], "a/b")["simulateurs"]
    assert sims == {"generic": {"modele": "google/gemini-3.6-flash", "prompt": "sim-v2"}}
