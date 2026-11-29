"""The same graph runs with a human (interrupt/resume) or a simulator."""

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from agent.graph import build_episode_graph, initial_state
from env.store import Store
from runner.golden import scripted_agent


def _agent():
    return scripted_agent([
        {"appels": [{"outil": "trouver_client", "arguments": {"courriel": "genevieve.tremblay@exemple.ca"}}]},
        {"texte": "Bonjour Geneviève, que puis-je faire ?"},
    ])


def test_human_mode_interrupt_and_resume():
    store = Store()
    graph = build_episode_graph(_agent(), store, user_fn=None, checkpointer=InMemorySaver())
    cfg = {"configurable": {"thread_id": "t"}, "recursion_limit": 100}
    out = graph.invoke(initial_state(), cfg)
    assert "__interrupt__" in out  # waiting for the person
    out = graph.invoke(Command(resume="genevieve.tremblay@exemple.ca"), cfg)
    assert "__interrupt__" in out
    assert isinstance(out["messages"][-1], AIMessage) and "Geneviève" in out["messages"][-1].content
    out = graph.invoke(Command(resume="merci ###STOP###"), cfg)
    assert out["stop_reason"] == "utilisateur_stop"
    assert out["messages"][-1].content == "merci"


def test_max_agent_steps():
    looping = scripted_agent([{"appels": [{"outil": "consulter_commande", "arguments": {"commande_id": "W1001"}}]}] * 10)
    graph = build_episode_graph(looping, Store(), user_fn=lambda m: "allo", max_agent_steps=3)
    out = graph.invoke(initial_state(), {"recursion_limit": 100})
    assert out["stop_reason"] == "max_etapes_agent" and out["agent_steps"] == 3


def test_max_user_turns():
    talker = scripted_agent([{"texte": "Pardon ?"}] * 10)
    graph = build_episode_graph(talker, Store(), user_fn=lambda m: "hein", max_user_turns=2)
    out = graph.invoke(initial_state(), {"recursion_limit": 100})
    assert out["stop_reason"] == "max_tours_utilisateur" and out["user_turns"] == 2
