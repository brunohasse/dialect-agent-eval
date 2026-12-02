"""Participer tab: consent handling and the offline demo mode (no API key)."""

import gradio as gr
import pytest

from app import main as m
from app import storage


@pytest.fixture
def no_key(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)


@pytest.fixture
def warnings(monkeypatch):
    seen: list[str] = []
    monkeypatch.setattr(m.gr, "Warning", lambda msg, *a, **k: seen.append(msg))
    return seen


def _is_skip(x) -> bool:
    return isinstance(x, dict) and x.get("__type__") == "update" and len(x) == 1


def test_missing_consent_warns_without_raising(no_key, warnings):
    out = m.start_participation(False, None)
    assert len(out) == 9 and all(_is_skip(x) for x in out)  # consent box stays usable
    assert warnings and "consentement" in warnings[0]


def test_no_key_starts_a_demo_session(no_key):
    sess, consent_box, chat_box, card, chat, _next, _outcome, task_col, saved = m.start_participation(True, None)
    assert sess["demo"] is True
    assert sess["task_id"] in m.DEMO_TASKS
    assert consent_box["visible"] is False and chat_box["visible"] is True
    assert "démo" in card.lower()
    assert chat  # agent greeting shown
    assert task_col["visible"] is True  # card back after a previous task
    assert saved == ""  # the previous task's « enregistrée » note would push the page down


def test_with_key_is_not_demo(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    monkeypatch.setattr(m, "_new_human_session",
                        lambda pid, done, demo: {"participant_id": pid, "task_id": "t01_echange_tuque",
                                                 "messages": [], "demo": demo})
    sess, *_ = m.start_participation(True, None)
    assert sess["demo"] is False


def test_demo_flow_end_to_end_is_saved_apart(no_key, monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DEMO_DIR", tmp_path / "human_demo")
    monkeypatch.setattr(storage, "HUMAN_DIR", tmp_path / "human")
    monkeypatch.setenv("HF_TOKEN", "x")  # must NOT be used in demo mode
    monkeypatch.setenv("HF_DATASET_REPO", "x/y")
    monkeypatch.setattr(m.random, "choice", lambda seq: "t01_echange_tuque" if "t01_echange_tuque" in seq else seq[0])

    sess, *_ = m.start_participation(True, None)
    for text in ["Allô! Je voudrais changer ma tuque rouge pour une bleu marine",
                 "genevieve.tremblay@exemple.ca", "Oui c'est ça"]:
        sess, chat, cleared = m.send_human(text, sess)
        assert cleared == ""
    sess, outcome, rating_box, task_col = m.finish_human(sess)
    assert "Tâche complétée" in outcome and "✅" not in outcome and rating_box["visible"] is True
    # The rating takes the card's place, so the left column does not grow and the page does not scroll.
    assert task_col["visible"] is False
    assert sess["result"].summary["agent_model"].startswith("scripted")

    sess, _box, saved_md, next_btn = m.rate_and_save(4, sess)
    assert sess["result_saved"].startswith("local:")
    assert list((tmp_path / "human_demo" / "traces").glob("*.jsonl"))
    assert not (tmp_path / "human").exists()
    assert "démo" in saved_md.lower() and next_btn["visible"] is True


def test_demo_banner_is_plain_text():
    assert "🧪" not in m.DEMO_BANNER and "Mode démonstration" in m.DEMO_BANNER


def test_tab_bodies_build():
    with gr.Blocks():
        with gr.Tab("Participer"):
            m.build_participer(m.content.load_meta())
        with gr.Tab("Simuler"):
            m.build_simuler()


def _ancestors(block):
    while block is not None:
        yield block
        block = getattr(block, "parent", None)


def test_task_card_sits_beside_the_chat():
    # Stacked card + chat pushed the message box below the fold; side by side, no page scroll.
    with gr.Blocks() as demo:
        m.build_participer(m.content.load_meta())
    chat = next(b for b in demo.blocks.values() if isinstance(b, gr.Chatbot))
    card_col = next(b for b in demo.blocks.values() if isinstance(b, gr.Markdown) and b.elem_id == "carte-tache")
    shared_row = next(a for a in _ancestors(chat) if isinstance(a, gr.Row))
    assert shared_row in list(_ancestors(card_col))
    assert isinstance(chat.height, str) and chat.height.endswith("vh")


def test_card_names_the_real_finish_button(no_key):
    _sess, _cb, _chat_box, card, *_ = m.start_participation(True, None)
    assert "Terminer la conversation" in card


def _fake_session(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    monkeypatch.setattr(m, "_new_human_session",
                        lambda pid, done, demo=False: {"participant_id": pid, "task_id": "t01_echange_tuque",
                                                       "messages": [], "demo": demo, "done_tasks": done})


def test_complet_mode_participation_is_flagged_as_test(monkeypatch):
    # The committee tries « Participer » in complet mode: that must never become participant data.
    _fake_session(monkeypatch)
    sess, _cb, _chat_box, card, *_ = m.start_participation(True, None, "complet")
    assert sess["mode"] == "complet" and "Mode test" in card
    assert not m.is_research_data(sess)
    sess, _cb, _chat_box, card, *_ = m.start_participation(True, None, "collecte")
    assert m.is_research_data(sess) and "Mode test" not in card


def test_test_conversations_are_saved_apart_and_tagged(monkeypatch, tmp_path):
    from runner.golden import load_golden, run_golden

    monkeypatch.setattr(storage, "DEMO_DIR", tmp_path / "human_demo")
    monkeypatch.setattr(storage, "HUMAN_DIR", tmp_path / "human")
    res = run_golden(load_golden()[0])
    sess = {"result": res, "demo": False, "mode": "complet", "done_tasks": [], "task_id": "t01_echange_tuque"}
    sess, _box, saved_md, _next = m.rate_and_save(4, sess)
    assert list((tmp_path / "human_demo" / "traces").glob("*.jsonl"))
    assert not (tmp_path / "human").exists()
    assert "test" in saved_md.lower()


def test_finish_records_mode(monkeypatch, no_key):
    sess, *_ = m.start_participation(True, None, "complet")
    sess, _msg, _box, _col = m.finish_human(sess)
    assert sess["result"].summary["mode"] == "complet"


def test_rating_replaces_the_task_card_in_the_layout():
    with gr.Blocks() as demo:
        m.build_participer(m.content.load_meta())
    card = next(b for b in demo.blocks.values() if isinstance(b, gr.Markdown) and b.elem_id == "carte-tache")
    finish = next(b for b in demo.blocks.values() if isinstance(b, gr.Button) and b.value == "Terminer la conversation")
    radio = next(b for b in demo.blocks.values() if isinstance(b, gr.Radio))
    task_col = next(b for b in demo.blocks.values() if getattr(b, "elem_id", None) == "colonne-tache")
    assert task_col in list(_ancestors(card)) and task_col in list(_ancestors(finish))
    assert task_col not in list(_ancestors(radio))
