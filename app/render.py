"""Render episode events as Gradio chat messages (messages format)."""

from __future__ import annotations

import json
from typing import Any

LABEL_FR = {
    "ok": "✓",
    "selection_error": "✗ erreur de sélection",
    "argument_error": "✗ erreur d'argument",
    "comprehension_error": "✗ erreur de compréhension",
    None: "…",
}
STEP_FR = {"comprehension": "compréhension", "selection": "sélection d'outil", "argument": "arguments", None: "aucune"}
STEP_LEGEND = """| Étiquette | Définition |
|---|---|
| ✓ | Appel attendu, bons arguments, accepté par l'outil. |
| ✗ erreur de sélection | Outil inattendu, ou action attendue jamais effectuée. |
| ✗ erreur d'argument | Bon outil, mais argument faux ou appel refusé par l'outil. |
| ✗ erreur de compréhension | Action fondée sur une mauvaise lecture du message (p. ex. article piège). |"""


def _short(obj: Any, n: int = 400) -> str:
    s = json.dumps(obj, ensure_ascii=False, indent=1)
    return s if len(s) <= n else s[:n] + "…"


def events_to_chat(events: list[dict[str, Any]], show_tools: bool = True, show_labels: bool = True) -> list[dict[str, Any]]:
    chat: list[dict[str, Any]] = []
    for e in events:
        if e.get("outil"):
            if not show_tools:
                continue
            label = LABEL_FR.get(e.get("label"), e.get("label"))
            comp = e.get("label_comprehension")
            title = f"Outil · {e['outil']}"
            if show_labels:
                title += f"  ·  {label}"
                if comp:
                    title += f"  ·  {LABEL_FR[comp]}"
            body = f"**Arguments**\n```json\n{_short(e.get('arguments'))}\n```"
            if e.get("resultat") is not None:
                body += f"\n**Résultat**\n```json\n{_short(e['resultat'])}\n```"
            if show_labels and e.get("raison"):
                body += f"\n_{e['raison']}_"
            if show_labels and e.get("raison_comprehension"):
                body += f"\n_{e['raison_comprehension']}_"
            chat.append({"role": "assistant", "content": body, "metadata": {"title": title, "status": "done"}})
        elif e["auteur"] == "utilisateur":
            chat.append({"role": "user", "content": e["texte"]})
        else:
            chat.append({"role": "assistant", "content": e["texte"]})
    return chat


def summary_markdown(s: dict[str, Any]) -> str:
    fe = s.get("premiere_erreur")
    lab = s["labels"]
    first = STEP_FR[fe["etape"]] if fe else "aucune"
    if fe and fe.get("raison"):
        first += f" ({fe['outil']}) — {fe['raison']}"
    rows = [
        ("Résultat", "Réussie" if s["succes"] else "Non réussie"),
        ("Première erreur", first),
    ]
    if fe:
        rows.append(("Après l'erreur", "propagée jusqu'à l'état final" if s["propagation"] else "l'agent s'est rattrapé"))
    rows += [
        ("Étapes", f"{lab['ok']} ✓ · {lab['comprehension_error']} compréhension · "
                   f"{lab['selection_error']} sélection · {lab['argument_error']} arguments"),
        ("Tours · appels d'outils", f"{s['n_tours']} · {s['n_appels_outils']}"),
        ("Fin", s["fin"]),
    ]
    if s.get("omissions"):
        rows.append(("Actions attendues jamais faites", ", ".join(o["outil"] for o in s["omissions"])))
    return "| | |\n|---|---|\n" + "\n".join(f"| {k} | {v} |" for k, v in rows)
