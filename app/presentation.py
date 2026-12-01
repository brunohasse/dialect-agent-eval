"""Sidebar (both modes) and the « Présentation » tab (complet mode)."""

from __future__ import annotations

import json
from pathlib import Path

import gradio as gr
import pandas as pd

from app import content, results_view

RESULTS = Path(__file__).resolve().parents[1] / "results"
NONE = "–"
SIM_STATUS = {"generic": "générique (non calibré)", "calibrated": "calibré"}


def project_stats() -> dict[str, str]:
    """Live state of the data, as strings. Demo summaries are not results."""
    stats = {"episodes_simules": NONE, "conversations_humaines": "0", "modeles": NONE,
             "simulateur": NONE, "simulateur_variante": NONE, "genere_le": NONE}
    summary, _ = results_view.load_summary()
    if summary and not summary.get("demo"):
        stats["episodes_simules"] = str(summary["n_episodes"])
        stats["modeles"] = str(len({r["agent_model"] for r in summary.get("par_modele", [])}))
        stats["genere_le"] = summary.get("genere_le", NONE)
        for run_id in summary.get("runs", []):
            run = RESULTS / "runs" / run_id / "run.json"
            if run.exists():
                info = json.loads(run.read_text(encoding="utf-8"))
                stats["simulateur"] = info.get("simulator_model") or NONE
                stats["simulateur_variante"] = info.get("simulator") or NONE
                break
    human = RESULTS / "human" / "episodes.jsonl"
    if human.exists():
        stats["conversations_humaines"] = str(sum(1 for line in human.read_text(encoding="utf-8").splitlines() if line.strip()))
    return stats


def sidebar_markdown(meta: dict[str, str], mode: str, stats: dict[str, str]) -> str:
    if mode == "collecte":  # participants: identity and contact only, nothing about the study design
        return (f"**{meta['titre']}**\n\n"
                f"{meta['institution']} · {meta['annee']}\n\n"
                "---\n\n"
                f"Questions sur l'étude : {meta['contact']}")
    n = stats["episodes_simules"]
    status = f"{meta['statut']}. Résultats indicatifs" + (f" (n = {n} épisodes simulés)." if n != NONE else ".")
    return (f"**{meta['titre']}**\n\n"
            f"_{meta['sous_titre']}_\n\n"
            f"**Auteur** · {meta['auteur']}  \n"
            f"**Direction** · {meta['direction']}  \n"
            f"**Institution** · {meta['institution']}  \n"
            f"**Année** · {meta['annee']}\n\n"
            "---\n\n"
            f"**Statut.** {status}\n\n"
            "---\n\n"
            "Code sous licence MIT. Données et limites : voir l'onglet « Résultats ».")


def build_sidebar(meta: dict[str, str], mode: str, stats: dict[str, str]) -> None:
    # Closed for participants: it only holds the title and contact, and the chat needs the width.
    with gr.Sidebar(open=mode != "collecte"):
        gr.Markdown(sidebar_markdown(meta, mode, stats))


def _status(value: str, pending: str = "à venir") -> str:
    return pending if value in (NONE, "0") else "disponible"


def state_table(stats: dict[str, str]) -> pd.DataFrame:
    return pd.DataFrame([
        {"Élément": "Épisodes simulés", "Valeur": stats["episodes_simules"], "Statut": _status(stats["episodes_simules"])},
        {"Élément": "Modèles évalués", "Valeur": stats["modeles"], "Statut": _status(stats["modeles"])},
        {"Élément": "Simulateur", "Valeur": stats["simulateur"], "Statut": SIM_STATUS.get(stats.get("simulateur_variante", NONE), "à venir")},
        {"Élément": "Conversations humaines", "Valeur": stats["conversations_humaines"],
         "Statut": "collecte en cours" if stats["conversations_humaines"] != "0" else "à venir"},
        {"Élément": "Dernière mise à jour", "Valeur": stats["genere_le"], "Statut": ""},
    ])


def build_presentation(meta: dict[str, str], stats: dict[str, str]) -> None:
    gr.Markdown(f"# {meta['titre']}\n\n_{meta['sous_titre']}_")
    gr.Markdown(f"## Résumé\n\n{content.RESUME}")
    with gr.Row(equal_height=False):
        with gr.Column():
            gr.Markdown("## Questions de recherche\n\n" + "\n\n".join(
                f"**{code} — {name}.** {text}" for code, name, text in content.QUESTIONS))
        with gr.Column():
            gr.Markdown("## Hypothèses de travail\n\n" + "\n\n".join(
                f"**{code}.** {text}" for code, text in content.HYPOTHESES))
    gr.Markdown("## Protocole\n\nQuatre étapes ; la collecte humaine conditionne les trois suivantes.")
    with gr.Row(equal_height=True):
        for i, (step, line) in enumerate(content.PROTOCOLE, start=1):
            with gr.Group():
                gr.Markdown(f"**{i} · {step}**\n\n{line}", padding=True)
    gr.Markdown("## État actuel\n\nCalculé à partir des fichiers de résultats présents au lancement de l'application.")
    gr.Dataframe(state_table(stats), interactive=False, wrap=True)
    with gr.Accordion("Références", open=False):
        gr.Markdown(content.REFERENCES)
