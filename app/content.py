"""Project metadata and the French academic copy shown in the app.

Kept in one module so the wording can be reviewed in one place. Sources: README and
IMPLEMENTATION_PLAN.md §2 (research questions and hypotheses).
"""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
META_PATH = ROOT / "configs" / "app.yaml"
MISSING = "À compléter"
META_KEYS = ("titre", "sous_titre", "auteur", "direction", "institution", "annee", "contact", "statut")


def load_meta(path: Path | None = None) -> dict[str, str]:
    """Project identity; any missing or empty value becomes « À compléter »."""
    path = path or META_PATH
    data = {}
    if path.exists():
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    meta = {}
    for key in META_KEYS:
        value = data.get(key)
        meta[key] = MISSING if value is None or str(value).strip() == "" else str(value).strip()
    return meta


RESUME = (
    "Les agents conversationnels qui utilisent des outils (consulter une commande, effectuer un "
    "retour) sont évalués presque toujours avec des utilisateurs simulés qui parlent un français ou "
    "un anglais standard. Ce projet étudie une population précise, les locuteurs du français "
    "québécois, dans un domaine contrôlé : le service à la clientèle d'une boutique fictive. "
    "Un simulateur d'utilisateur est calibré sur quelques conversations humaines réelles, puis validé "
    "en comparant ses résultats à ceux des humains face au même agent. La contribution propre est une "
    "instrumentation par étape : chaque appel d'outil est étiqueté (compréhension, sélection d'outil, "
    "arguments), ce qui permet de valider le simulateur sur l'origine et la propagation des erreurs, "
    "et pas seulement sur le taux de succès. Il s'agit d'un prototype exploratoire."
)

QUESTIONS: list[tuple[str, str, str]] = [
    ("QR1", "Fidélité", "Un simulateur calibré sur quelques conversations humaines reproduit-il la façon "
     "dont des locuteurs québécois interagissent avec un agent qui utilise des outils ?"),
    ("QR2", "Au-delà du score", "La fidélité tient-elle lorsqu'on compare les types d'erreur et l'étape où "
     "elles naissent, et pas seulement le taux de succès ?"),
    ("QR3", "Comparaison", "Avec un simulateur validé, comment différents modèles de langue se classent-ils "
     "pour cette population, et où leurs erreurs naissent-elles et se propagent-elles ?"),
]

HYPOTHESES: list[tuple[str, str]] = [
    ("H1", "Un simulateur générique, sans exemples humains, surestime le succès de l'agent, parce qu'il "
     "écrit dans un français plus standard que les vrais utilisateurs."),
    ("H2", "Avec des locuteurs québécois, la plupart des erreurs de l'agent naissent dans le remplissage des "
     "arguments, et non dans la sélection de l'outil (cf. Seshadri et al., ACL 2026, pour l'AAVE)."),
    ("H3", "Deux simulateurs peuvent avoir le même taux de succès et des profils d'erreur différents ; seul "
     "le profil d'erreur distingue un simulateur fidèle d'un simulateur qui ne l'est pas."),
]

PROTOCOLE: list[tuple[str, str]] = [
    ("Collecte", "Des locuteurs québécois accomplissent des tâches avec l'agent de référence."),
    ("Calibration", "La moitié des participants fournit les exemples de style du simulateur."),
    ("Validation", "Le simulateur joue contre le même agent ; ses résultats sont comparés à ceux de l'autre moitié."),
    ("Comparaison", "Le simulateur validé évalue d'autres modèles, sans nouveaux participants."),
]

REFERENCES = """- Seshadri et al. (ACL 2026) — erreurs d'agents avec des locuteurs de l'anglais afro-américain (AAVE).
- QFrCoRT / QFrCoRE — corpus de termes du français québécois (arXiv:2510.05026), licence CC BY-NC 4.0 ;
  téléchargé par script, non copié dans le dépôt.
- τ-bench — évaluation d'agents à outils par comparaison de l'état final de l'environnement."""

METHODOLOGIE = """**Environnement.** Boutique fictive déterministe : 6 clients, 39 produits, 12 commandes et
5 outils (`trouver_client`, `consulter_commande`, `modifier_adresse`, `retourner_article`,
`echanger_produit`). L'état est réinitialisé au début de chaque épisode.

**Tâches.** 14 tâches, chacune en variante québécoise et en français de référence. Plusieurs
contiennent un article piège : la commande contient à la fois l'article visé et celui qu'une
lecture en français de France désignerait.

**Agent.** Invite système fixe, température 0, au plus 30 étapes par épisode ; le modèle est
interchangeable (OpenRouter).

**Simulateur.** Modèle d'une famille différente de tous les agents évalués. Le simulateur
calibré reçoit 3 à 5 extraits de conversations humaines ; la séparation calibration/validation
se fait **par participant**, pour qu'un même style n'apparaisse jamais des deux côtés.

**Reproductibilité.** Chaque trace enregistre la graine, les identifiants des modèles, les
versions des invites, la persona et les extraits de calibration utilisés."""

METRIQUES = """- **Succès** : l'état final de la boutique est identique à celui obtenu en rejouant les appels
  attendus (comparaison normalisée, comme dans τ-bench).
- **pass^k** : proportion des tâches réussies aux *k* répétitions.
- **Étiquettes par étape** : chaque appel d'outil est `ok`, `selection_error` (outil inattendu ou
  action attendue jamais faite), `argument_error` (bon outil, mauvais argument ou appel refusé) ou
  `comprehension_error` (action fondée sur une mauvaise lecture du message).
- **Première erreur** : étape de la première erreur de l'épisode.
- **Propagation / récupération** : après une erreur, l'état final est faux (propagation) ou juste
  (récupération).
- **Fidélité** : |Δ succès| entre simulateur et humains, et divergence de Jensen–Shannon entre
  les distributions de la première erreur.
- **Intervalles de confiance** : bootstrap à 95 %."""

LIMITES = """- Un seul domaine (commerce de détail), 14 tâches, petits échantillons : aucune conclusion
  générale ne doit être tirée des résultats actuels.
- Le simulateur générique n'est pas calibré ; d'après H1, il surestime le succès.
- Le juge de compréhension par LLM peut se tromper ; il doit être validé contre un échantillon
  étiqueté à la main avant d'être utilisé.
- Les conversations de calibration actuelles sont fictives, écrites par l'équipe, en attendant
  la collecte.
- La collecte est un essai anonyme et consenti ; une collecte destinée à la publication passerait
  par un comité d'éthique de la recherche."""

CONSENTEMENT = """## Information et consentement

**Objectif.** Ce projet de recherche cherche à comprendre comment des agents conversationnels
automatisés servent des clients qui écrivent en français québécois. Vous jouerez le rôle d'un
client de « La Boutique », une boutique en ligne **fictive**, et vous clavarderez avec un agent
automatisé pour régler une demande décrite sur une carte.

**Ce qui est enregistré.** Le texte de la conversation, la tâche, la note que vous donnez à la fin
et un identifiant aléatoire. Aucun nom, courriel ni adresse IP n'est conservé. N'écrivez pas
d'informations personnelles réelles : utilisez celles de la carte.

**Comment participer.** Écrivez comme vous le faites d'habitude, avec vos propres mots.

**Vos droits.** La participation est volontaire. Vous pouvez arrêter à tout moment, sans avoir à
vous justifier.

**Contact.** {contact}"""
