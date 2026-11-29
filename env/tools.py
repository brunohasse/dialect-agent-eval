"""The five tools of the La Boutique environment.

Tools are plain functions over a :class:`Store`. They validate every argument
and return an explicit French error (``{"erreur": ...}``) instead of raising,
so the agent can read the error and recover. They are deterministic and only
mutate the episode's store copy.

``make_langchain_tools`` wraps them as LangChain tools bound to one store.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Literal

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from env.store import Store

PROVINCES = {"AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT"}
MOTIFS_RETOUR = ("defectueux", "mauvaise_taille", "non_conforme", "change_d_avis")
POSTAL_RE = re.compile(r"^([A-Z]\d[A-Z])\s?(\d[A-Z]\d)$")

READ_TOOLS = {"trouver_client", "consulter_commande"}
WRITE_TOOLS = {"modifier_adresse", "retourner_article", "echanger_produit"}
TOOL_NAMES = READ_TOOLS | WRITE_TOOLS


class ToolError(Exception):
    pass


def _norm_text(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.strip().casefold())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s)


def normalize_postal_code(code: str) -> str:
    m = POSTAL_RE.match(code.strip().upper())
    if not m:
        raise ToolError(f"Code postal invalide : « {code} ». Format attendu : A1A 1A1.")
    return f"{m.group(1)} {m.group(2)}"


def _normalize_order_id(commande_id: str) -> str:
    cid = commande_id.strip().upper().lstrip("#")
    return cid


def _get_order(store: Store, commande_id: str) -> tuple[str, dict[str, Any]]:
    oid = _normalize_order_id(commande_id)
    if oid not in store.commandes:
        raise ToolError(f"Commande introuvable : « {commande_id} ».")
    return oid, store.commandes[oid]


def _describe_order(store: Store, oid: str) -> dict[str, Any]:
    order = store.commandes[oid]
    articles = []
    for aid, art in order["articles"].items():
        prod = store.produits[art["produit_id"]]
        articles.append(
            {
                "article_id": aid,
                "produit_id": art["produit_id"],
                "nom": prod["nom"],
                "variante": prod["variante"],
                "famille": prod["famille"],
                "prix": art["prix"],
                "quantite": art["quantite"],
                "statut": art["statut"],
                "motif_retour": art["motif_retour"],
                "echange_vers": art["echange_vers"],
                "variantes_disponibles": [
                    v for v in lister_variantes(store, prod["famille"]) if v["produit_id"] != art["produit_id"]
                ],
            }
        )
    return {
        "commande_id": oid,
        "client_id": order["client_id"],
        "date": order["date"],
        "statut": order["statut"],
        "adresse_livraison": order["adresse_livraison"],
        "articles": articles,
    }


# --------------------------------------------------------------------------- tools


def trouver_client(
    store: Store,
    courriel: str | None = None,
    nom_complet: str | None = None,
    code_postal: str | None = None,
) -> dict[str, Any]:
    if courriel:
        target = courriel.strip().casefold()
        for cid, c in store.clients.items():
            if c["courriel"].casefold() == target:
                return _client_summary(store, cid)
        raise ToolError(f"Aucun client avec le courriel « {courriel} ».")
    if nom_complet and code_postal:
        cp = normalize_postal_code(code_postal)
        target = _norm_text(nom_complet)
        for cid, c in store.clients.items():
            if _norm_text(c["nom_complet"]) == target and c["code_postal"] == cp:
                return _client_summary(store, cid)
        raise ToolError("Aucun client avec ce nom et ce code postal.")
    raise ToolError("Fournir soit le courriel, soit le nom complet et le code postal.")


def _client_summary(store: Store, cid: str) -> dict[str, Any]:
    c = store.clients[cid]
    return {"client_id": cid, "nom_complet": c["nom_complet"], "commandes": list(c["commandes"])}


def consulter_commande(store: Store, commande_id: str) -> dict[str, Any]:
    oid, _ = _get_order(store, commande_id)
    return _describe_order(store, oid)


def modifier_adresse(
    store: Store,
    commande_id: str,
    rue: str,
    ville: str,
    province: str,
    code_postal: str,
    appartement: str | None = None,
) -> dict[str, Any]:
    oid, order = _get_order(store, commande_id)
    if order["statut"] != "en traitement":
        raise ToolError(
            f"Impossible de modifier l'adresse : la commande {oid} est « {order['statut']} ». "
            "Seules les commandes « en traitement » peuvent être modifiées."
        )
    prov = province.strip().upper()
    if prov not in PROVINCES:
        raise ToolError(f"Province invalide : « {province} ». Utiliser le code à deux lettres (ex. QC).")
    if not rue.strip() or not ville.strip():
        raise ToolError("La rue et la ville sont obligatoires.")
    cp = normalize_postal_code(code_postal)
    order["adresse_livraison"] = {
        "rue": rue.strip(),
        "appartement": appartement.strip() if appartement and appartement.strip() else None,
        "ville": ville.strip(),
        "province": prov,
        "code_postal": cp,
    }
    return {"succes": True, "commande_id": oid, "adresse_livraison": order["adresse_livraison"]}


def retourner_article(
    store: Store, commande_id: str, article_ids: list[str], motif: str
) -> dict[str, Any]:
    oid, order = _get_order(store, commande_id)
    if order["statut"] != "livrée":
        raise ToolError(f"Retour impossible : la commande {oid} n'est pas livrée (« {order['statut']} »).")
    if motif not in MOTIFS_RETOUR:
        raise ToolError(f"Motif invalide : « {motif} ». Valeurs permises : {', '.join(MOTIFS_RETOUR)}.")
    if not article_ids:
        raise ToolError("Indiquer au moins un article à retourner.")
    ids = [a.strip().upper() for a in article_ids]
    for aid in ids:
        if aid not in order["articles"]:
            raise ToolError(f"Article « {aid} » introuvable dans la commande {oid}.")
        if order["articles"][aid]["statut"] != "livré":
            raise ToolError(f"L'article {aid} ne peut pas être retourné (statut « {order['articles'][aid]['statut']} »).")
    for aid in ids:
        order["articles"][aid]["statut"] = "retour demandé"
        order["articles"][aid]["motif_retour"] = motif
    return {"succes": True, "commande_id": oid, "articles_retournes": ids, "motif": motif}


def echanger_produit(
    store: Store, commande_id: str, article_id: str, nouveau_produit_id: str
) -> dict[str, Any]:
    oid, order = _get_order(store, commande_id)
    if order["statut"] != "livrée":
        raise ToolError(f"Échange impossible : la commande {oid} n'est pas livrée (« {order['statut']} »).")
    aid = article_id.strip().upper()
    if aid not in order["articles"]:
        raise ToolError(f"Article « {article_id} » introuvable dans la commande {oid}.")
    art = order["articles"][aid]
    if art["statut"] != "livré":
        raise ToolError(f"L'article {aid} ne peut pas être échangé (statut « {art['statut']} »).")
    pid = nouveau_produit_id.strip().upper()
    if pid not in store.produits:
        raise ToolError(f"Produit introuvable : « {nouveau_produit_id} ».")
    old, new = store.produits[art["produit_id"]], store.produits[pid]
    if pid == art["produit_id"]:
        raise ToolError("Le nouveau produit est identique à l'article actuel.")
    if new["famille"] != old["famille"]:
        raise ToolError(
            f"Échange refusé : {pid} ({new['nom']}) n'est pas une variante de {old['nom']}. "
            "Un échange doit rester dans la même famille de produits."
        )
    if new["stock"] <= 0:
        raise ToolError(f"Le produit {pid} ({new['nom']}, {new['variante']}) est en rupture de stock.")
    new["stock"] -= 1
    art["statut"] = "échange demandé"
    art["echange_vers"] = pid
    return {"succes": True, "commande_id": oid, "article_id": aid, "nouveau_produit_id": pid}


def lister_variantes(store: Store, famille: str) -> list[dict[str, Any]]:
    """Other variants (size, colour) of a product family, used for exchanges."""
    return [
        {"produit_id": pid, "nom": p["nom"], "variante": p["variante"], "prix": p["prix"], "en_stock": p["stock"] > 0}
        for pid, p in store.produits.items()
        if p["famille"] == famille
    ]


TOOL_FUNCS = {
    "trouver_client": trouver_client,
    "consulter_commande": consulter_commande,
    "modifier_adresse": modifier_adresse,
    "retourner_article": retourner_article,
    "echanger_produit": echanger_produit,
}


def call_tool(store: Store, name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Execute a tool by name and always return a JSON-able dict."""
    if name not in TOOL_FUNCS:
        return {"erreur": f"Outil inconnu : « {name} »."}
    try:
        return TOOL_FUNCS[name](store, **args)
    except ToolError as e:
        return {"erreur": str(e)}
    except TypeError as e:  # wrong / missing argument names
        return {"erreur": f"Arguments invalides pour {name} : {e}"}


def is_error(result: Any) -> bool:
    return isinstance(result, dict) and "erreur" in result


# ------------------------------------------------------------ LangChain wrappers


class TrouverClientArgs(BaseModel):
    courriel: str | None = Field(None, description="Adresse courriel du client.")
    nom_complet: str | None = Field(None, description="Prénom et nom du client (avec code_postal).")
    code_postal: str | None = Field(None, description="Code postal du client, format A1A 1A1 (avec nom_complet).")


class ConsulterCommandeArgs(BaseModel):
    commande_id: str = Field(..., description="Numéro de commande, ex. W1001.")


class ModifierAdresseArgs(BaseModel):
    commande_id: str = Field(..., description="Numéro de commande, ex. W1001.")
    rue: str = Field(..., description="Numéro civique et rue, ex. « 12, rue Principale ».")
    ville: str
    province: str = Field(..., description="Code de province à deux lettres, ex. QC.")
    code_postal: str = Field(..., description="Format A1A 1A1.")
    appartement: str | None = Field(None, description="Numéro d'appartement, le cas échéant.")


class RetournerArticleArgs(BaseModel):
    commande_id: str
    article_ids: list[str] = Field(..., description="Identifiants des articles de la commande, ex. [\"A1\"].")
    motif: Literal["defectueux", "mauvaise_taille", "non_conforme", "change_d_avis"] = Field(
        ..., description="Motif du retour."
    )


class EchangerProduitArgs(BaseModel):
    commande_id: str
    article_id: str = Field(..., description="Identifiant de l'article à échanger, ex. A1.")
    nouveau_produit_id: str = Field(
        ..., description="Identifiant du produit de remplacement (même famille de produits), ex. P102."
    )


TOOL_SPECS: dict[str, tuple[type[BaseModel], str]] = {
    "trouver_client": (
        TrouverClientArgs,
        "Retrouver un client par courriel, ou par nom complet et code postal. Renvoie son identifiant et ses commandes.",
    ),
    "consulter_commande": (
        ConsulterCommandeArgs,
        "Consulter le détail d'une commande : statut, adresse, articles (avec famille de produits) et variantes "
        "disponibles pour un échange.",
    ),
    "modifier_adresse": (
        ModifierAdresseArgs,
        "Modifier l'adresse de livraison d'une commande « en traitement ».",
    ),
    "retourner_article": (
        RetournerArticleArgs,
        "Créer une demande de retour pour un ou plusieurs articles d'une commande livrée.",
    ),
    "echanger_produit": (
        EchangerProduitArgs,
        "Échanger un article d'une commande livrée contre une autre variante (taille, couleur) du même produit.",
    ),
}


def make_langchain_tools(store: Store) -> list[StructuredTool]:
    tools = []
    for name, (schema, description) in TOOL_SPECS.items():

        def _run(_name: str = name, **kwargs: Any) -> dict[str, Any]:
            return call_tool(store, _name, kwargs)

        tools.append(
            StructuredTool.from_function(
                func=_run, name=name, description=description, args_schema=schema
            )
        )
    return tools
