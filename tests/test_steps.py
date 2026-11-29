from eval.steps import ARGUMENT, OK, SELECTION, ToolCall, args_match, label_tool_calls
from tasks.schema import AppelAttendu

EXPECTED = [
    AppelAttendu(outil="trouver_client", arguments={"courriel": "a@b.c"}),
    AppelAttendu(outil="consulter_commande", arguments={"commande_id": "W1001"}),
    AppelAttendu(outil="echanger_produit", arguments={"commande_id": "W1001", "article_id": "A1", "nouveau_produit_id": "P102"}),
]
OK_RES = {"succes": True}
ERR = {"erreur": "x"}


def call(outil, i, res=OK_RES, **args):
    return ToolCall(outil, args, res, i)


def test_all_ok():
    labels, om = label_tool_calls(
        [call("trouver_client", 1, courriel="a@b.c"), call("consulter_commande", 2, commande_id="W1001"),
         call("echanger_produit", 3, commande_id="#w1001", article_id="a1", nouveau_produit_id="P102")], EXPECTED)
    assert [lab.label for lab in labels] == [OK, OK, OK] and om == []


def test_wrong_tool_is_selection_error_plus_omission():
    labels, om = label_tool_calls([call("retourner_article", 1, commande_id="W1001", article_ids=["A1"], motif="x")], EXPECTED)
    assert labels[0].label == SELECTION
    assert [o.label for o in om] == [SELECTION] and om[0].outil == "echanger_produit"


def test_wrong_argument_is_argument_error_without_omission():
    labels, om = label_tool_calls([call("echanger_produit", 1, commande_id="W1001", article_id="A1", nouveau_produit_id="P103")], EXPECTED)
    assert labels[0].label == ARGUMENT and "nouveau_produit_id" in labels[0].raison
    assert om == []


def test_retry_after_argument_error():
    labels, om = label_tool_calls([
        call("echanger_produit", 1, ERR, commande_id="W1001", article_id="A1", nouveau_produit_id="P112"),
        call("echanger_produit", 2, commande_id="W1001", article_id="A1", nouveau_produit_id="P102"),
    ], EXPECTED)
    assert [lab.label for lab in labels] == [ARGUMENT, OK] and om == []


def test_duplicate_write_is_selection_error():
    c = dict(commande_id="W1001", article_id="A1", nouveau_produit_id="P102")
    labels, _ = label_tool_calls([call("echanger_produit", 1, **c), call("echanger_produit", 2, ERR, **c)], EXPECTED)
    assert [lab.label for lab in labels] == [OK, SELECTION]


def test_failed_read_is_argument_error_and_extra_read_is_ok():
    labels, _ = label_tool_calls([call("consulter_commande", 1, ERR, commande_id="W9"),
                                  call("consulter_commande", 2, commande_id="W1002")], EXPECTED)
    assert [lab.label for lab in labels] == [ARGUMENT, OK]


def test_unknown_tool():
    labels, _ = label_tool_calls([call("annuler", 1)], EXPECTED)
    assert labels[0].label == SELECTION


def test_args_match_normalization():
    assert args_match({"rue": "1580 boul. Talbot", "code_postal": "g7h4c3", "appartement": ""},
                      {"rue": "1580, boulevard Talbot", "code_postal": "G7H 4C3", "appartement": None})[0]
    assert args_match({"article_ids": ["a2", "a1"]}, {"article_ids": ["A1", "A2"]})[0]
    assert not args_match({"motif": "defectueux"}, {"motif": "change_d_avis"})[0]
