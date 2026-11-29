import configs
from agent.models import model_family


def test_simulator_family_differs_from_every_agent():
    cfg = configs.models()
    agents = {model_family(a) for a in configs.agent_ids()} | {model_family(cfg["reference_agent"])}
    agents |= {model_family(a) for a in cfg["app_agents"]}
    assert model_family(cfg["simulator"]["model"]) not in agents
    assert model_family(cfg["judge"]["model"]) not in agents


def test_reference_and_app_agents_are_listed():
    cfg = configs.models()
    ids = configs.agent_ids()
    assert cfg["reference_agent"] in ids
    assert set(cfg["app_agents"]) <= set(ids)


def test_model_family():
    assert model_family("openai/gpt-4.1-mini") == "openai"
    assert model_family("openai:gpt-4.1") == "openai"


def test_limits_and_personas():
    assert configs.limits()["episode"]["max_agent_steps"] == 30
    assert configs.limits()["episode"]["agent_temperature"] == 0.0
    assert 3 <= configs.limits()["calibration"]["n_examples"] <= 5
    assert len(configs.personas()) >= 3
