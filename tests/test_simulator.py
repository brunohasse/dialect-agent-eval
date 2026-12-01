from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

import configs
from agent.models import ScriptedChatModel
from eval.trace import STOP_TOKEN
from simulator.examples import load_conversations, select_examples, split_by_participant
from simulator.scripted import ScriptedUser
from simulator.user import SimulatedUser, build_system_prompt, flip_roles, pick_persona
from tasks.schema import load_tasks

TASKS = load_tasks()
PERSONA = configs.personas()[0]


def test_qc_prompt_forces_qc_terms_and_forbids_reference_terms():
    p = build_system_prompt(TASKS["t02_retour_mitaines"], "qc", PERSONA)
    assert "« mitaines »" in p and "« moufles »" in p and "JAMAIS" in p
    assert "W1001" in p and "###STOP###" in p
    assert "A2" not in p and "change_d_avis" not in p  # the simulator never sees the solution


def test_ref_prompt_uses_reference_terms():
    p = build_system_prompt(TASKS["t02_retour_mitaines"], "ref", PERSONA)
    assert "moufles" in p and "JAMAIS" not in p


def test_calibrated_prompt_contains_examples_generic_does_not():
    calib, _ = split_by_participant(load_conversations())
    ex = select_examples(calib, "t01_echange_tuque", k=3)
    assert 0 < len(ex) <= 3
    assert all(not e.conversation_id.endswith("t01_echange_tuque") for e in ex)
    cal = build_system_prompt(TASKS["t01_echange_tuque"], "qc", PERSONA, ex)
    gen = build_system_prompt(TASKS["t01_echange_tuque"], "qc", PERSONA)
    assert "## Style" in cal and "## Style" not in gen
    assert ex[0].text.splitlines()[0] in cal


def test_split_by_participant_is_disjoint_and_deterministic():
    convs = load_conversations()
    c1, h1 = split_by_participant(convs, seed=1)
    c2, h2 = split_by_participant(convs, seed=1)
    assert [c.conversation_id for c in c1] == [c.conversation_id for c in c2]
    assert not ({c.participant_id for c in c1} & {c.participant_id for c in h1})
    assert len(c1) + len(h1) == len(convs)


def test_placeholders_are_marked():
    assert all(c.placeholder for c in load_conversations())


def test_flip_roles_hides_tools():
    msgs = [AIMessage(content="Bonjour"), HumanMessage(content="allo"),
            AIMessage(content="", tool_calls=[{"name": "trouver_client", "args": {}, "id": "1"}]),
            ToolMessage(content="{}", tool_call_id="1"), AIMessage(content="Voilà")]
    flipped = flip_roles(msgs)
    assert [type(m).__name__ for m in flipped] == ["HumanMessage", "AIMessage", "HumanMessage"]
    assert flipped[-1].content == "Voilà"


def test_simulated_user_calls_model_with_flipped_history():
    model = ScriptedChatModel(responses=[AIMessage(content="allo, ma tuque est pas belle")])
    user = SimulatedUser(model, TASKS["t01_echange_tuque"], "qc", PERSONA)
    assert user.sim_variant == "generic"
    assert user([AIMessage(content="Bonjour !")]) == "allo, ma tuque est pas belle"
    assert user([AIMessage(content="Autre chose ?")]) == "Merci, bonne journée !"  # scripted fallback


def test_persona_is_deterministic():
    assert pick_persona(configs.personas(), 5) == pick_persona(configs.personas(), 5)


def test_scripted_user_stops():
    u = ScriptedUser(["a"])
    assert u([]) == "a" and u([]) == STOP_TOKEN


def test_stop_rule_waits_for_the_agent_to_act():
    # Gemini 3.6 Flash ended the chat in the same message that accepted the agent's proposal,
    # so the agent never got to run the write call and the episode counted as an agent failure.
    from simulator.prompts import SIM_PROMPT_VERSION

    p = build_system_prompt(TASKS["t01_echange_tuque"], "qc", PERSONA)
    assert "confirmé que c'est fait" in p
    assert "jamais dans le même message" in p
    assert SIM_PROMPT_VERSION == "sim-v2"
