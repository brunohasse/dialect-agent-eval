import pytest
import yaml
from pydantic import ValidationError

from env.store import Store
from env.tools import call_tool, is_error
from eval.success import check_etat_final, compare_final_state, expected_final_state
from tasks.schema import TASKS_DIR, Task, load_tasks

TASKS = load_tasks()


def test_task_count():
    assert 12 <= len(TASKS) <= 15


@pytest.mark.parametrize("path", sorted(TASKS_DIR.glob("*.yaml")), ids=lambda p: p.stem)
def test_schema_valid(path):
    Task.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


@pytest.mark.parametrize("task", TASKS.values(), ids=lambda t: t.id)
def test_expected_calls_replay_and_match_etat_final(task):
    final = expected_final_state(task)  # raises if an expected call fails
    assert check_etat_final(task, final) == []
    # expected read calls succeed too
    store = Store()
    for call in task.appels_attendus:
        assert not is_error(call_tool(store, call.outil, dict(call.arguments))), call


@pytest.mark.parametrize("task", TASKS.values(), ids=lambda t: t.id)
def test_untouched_store_fails_unless_task_is_impossible(task):
    ok, _ = compare_final_state(task, Store().snapshot())
    assert ok == (task.type == "impossible")


@pytest.mark.parametrize("task", TASKS.values(), ids=lambda t: t.id)
def test_variants_render(task):
    qc, ref = task.render_instruction("qc"), task.render_instruction("ref")
    assert "{" not in qc and "{" not in ref
    if task.termes_qc:
        assert qc != ref
        for t in task.termes_qc:
            assert t.qc in qc and t.ref in ref


@pytest.mark.parametrize("task", TASKS.values(), ids=lambda t: t.id)
def test_terms_point_to_real_articles(task):
    store = Store()
    for t in task.termes_qc:
        for ref in filter(None, [t.article_attendu, *t.pieges]):
            oid, aid = ref.split("/")
            assert aid in store.commandes[oid]["articles"], ref


@pytest.mark.parametrize("task", TASKS.values(), ids=lambda t: t.id)
def test_participant_card_does_not_prime_reference_terms(task):
    """The participant card must not show the reference-French word for a term."""
    card = task.render_card().casefold()
    for t in task.termes_qc:
        if t.article_attendu:  # product names
            assert t.ref.casefold() not in card, (task.id, t.ref)


def test_formatting_variants_still_succeed():
    task = TASKS["t03_adresse_chandail"]
    store = Store()
    call_tool(store, "modifier_adresse", {"commande_id": "w1002", "rue": "1580 boul. Talbot", "appartement": "6",
                                          "ville": "SAGUENAY", "province": "QC", "code_postal": "G7H4C3"})
    ok, diffs = compare_final_state(task, store.snapshot())
    assert ok, diffs


def test_placeholder_without_term_is_rejected():
    data = yaml.safe_load((TASKS_DIR / "t01_echange_tuque.yaml").read_text(encoding="utf-8"))
    data["instruction"] += " {inconnu}"
    with pytest.raises(ValidationError):
        Task.model_validate(data)
