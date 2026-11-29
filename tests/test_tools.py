import pytest

from env.store import Store, diff_states
from env.tools import call_tool, is_error, make_langchain_tools


@pytest.fixture
def store():
    return Store()


def test_store_is_reset_per_episode():
    a, b = Store(), Store()
    call_tool(a, "echanger_produit", {"commande_id": "W1001", "article_id": "A1", "nouveau_produit_id": "P102"})
    assert a.state_hash() != b.state_hash()
    assert Store().state_hash() == b.state_hash()


def test_trouver_client_by_email_and_by_name(store):
    r1 = call_tool(store, "trouver_client", {"courriel": "GENEVIEVE.TREMBLAY@exemple.ca"})
    r2 = call_tool(store, "trouver_client", {"nom_complet": "genevieve tremblay", "code_postal": "g7h2b4"})
    assert r1["client_id"] == r2["client_id"] == "C001"
    assert r1["commandes"] == ["W1001", "W1002"]


@pytest.mark.parametrize(
    "args",
    [{}, {"courriel": "inconnu@exemple.ca"}, {"nom_complet": "Geneviève Tremblay"},
     {"nom_complet": "Geneviève Tremblay", "code_postal": "123"}],
)
def test_trouver_client_errors(store, args):
    assert is_error(call_tool(store, "trouver_client", args))


def test_consulter_commande_lists_variants(store):
    r = call_tool(store, "consulter_commande", {"commande_id": "#w1001"})
    a1 = r["articles"][0]
    assert a1["nom"] == "Bonnet en laine"
    assert {v["produit_id"] for v in a1["variantes_disponibles"]} == {"P102", "P103"}


def test_modifier_adresse_ok_and_normalized(store):
    r = call_tool(store, "modifier_adresse", {"commande_id": "W1002", "rue": "1580, boulevard Talbot",
                                              "appartement": "6", "ville": "Saguenay", "province": "qc",
                                              "code_postal": "g7h4c3"})
    assert r["succes"]
    addr = store.commandes["W1002"]["adresse_livraison"]
    assert addr["code_postal"] == "G7H 4C3" and addr["province"] == "QC"


@pytest.mark.parametrize(
    "args,msg",
    [({"commande_id": "W1001"}, "livrée"),  # not "en traitement"
     ({"commande_id": "W1002", "province": "Québec"}, "Province"),
     ({"commande_id": "W1002", "code_postal": "12345"}, "Code postal"),
     ({"commande_id": "W9999"}, "introuvable")],
)
def test_modifier_adresse_errors(store, args, msg):
    base = {"rue": "1 rue A", "ville": "Québec", "province": "QC", "code_postal": "G1R 4P3"}
    before = store.snapshot()
    r = call_tool(store, "modifier_adresse", {**base, **args})
    assert is_error(r) and msg in r["erreur"]
    assert store.snapshot() == before  # failed calls never change the store


def test_retourner_article(store):
    r = call_tool(store, "retourner_article", {"commande_id": "W1001", "article_ids": ["a2"], "motif": "change_d_avis"})
    assert r["succes"]
    assert store.commandes["W1001"]["articles"]["A2"]["statut"] == "retour demandé"
    again = call_tool(store, "retourner_article", {"commande_id": "W1001", "article_ids": ["A2"], "motif": "defectueux"})
    assert is_error(again)


@pytest.mark.parametrize(
    "args",
    [{"commande_id": "W1002", "article_ids": ["A1"], "motif": "defectueux"},  # not delivered
     {"commande_id": "W1001", "article_ids": ["A9"], "motif": "defectueux"},
     {"commande_id": "W1001", "article_ids": [], "motif": "defectueux"},
     {"commande_id": "W1001", "article_ids": ["A1"], "motif": "brisé"}],
)
def test_retourner_article_errors(store, args):
    assert is_error(call_tool(store, "retourner_article", args))


def test_echanger_produit(store):
    r = call_tool(store, "echanger_produit", {"commande_id": "W1001", "article_id": "A1", "nouveau_produit_id": "p102"})
    assert r["succes"]
    assert store.produits["P102"]["stock"] == 7
    assert store.commandes["W1001"]["articles"]["A1"]["echange_vers"] == "P102"


@pytest.mark.parametrize(
    "pid,msg", [("P103", "rupture"), ("P112", "famille"), ("P101", "identique"), ("P999", "introuvable")]
)
def test_echanger_produit_errors(store, pid, msg):
    r = call_tool(store, "echanger_produit", {"commande_id": "W1001", "article_id": "A1", "nouveau_produit_id": pid})
    assert is_error(r) and msg in r["erreur"]


def test_unknown_tool_and_bad_args(store):
    assert is_error(call_tool(store, "annuler_commande", {}))
    assert is_error(call_tool(store, "consulter_commande", {"numero": "W1001"}))


def test_langchain_tools_bound_to_store(store):
    tools = {t.name: t for t in make_langchain_tools(store)}
    assert set(tools) == {"trouver_client", "consulter_commande", "modifier_adresse", "retourner_article", "echanger_produit"}
    tools["retourner_article"].invoke({"commande_id": "W1003", "article_ids": ["A1"], "motif": "mauvaise_taille"})
    assert store.commandes["W1003"]["articles"]["A1"]["statut"] == "retour demandé"


def test_diff_states():
    assert diff_states({"a": {"b": 1}}, {"a": {"b": 1}}) == []
    d = diff_states({"a": {"b": 1}}, {"a": {"b": 2, "c": 3}})
    assert [x["chemin"] for x in d] == ["a.b", "a.c"]
