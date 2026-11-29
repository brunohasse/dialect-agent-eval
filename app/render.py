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
            title = f"🔧 {e['outil']}"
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
    lines = [
        f"### {'✅ Tâche réussie' if s['succes'] else '❌ Tâche non réussie'}",
        f"- Première erreur : **{STEP_FR[fe['etape']] if fe else 'aucune'}**"
        + (f" ({fe['outil']}) — {fe['raison']}" if fe and fe.get("raison") else ""),
    ]
    if fe:
        lines.append(f"- {'Erreur propagée jusqu’à l’état final' if s['propagation'] else 'L’agent s’est rattrapé'}")
    lab = s["labels"]
    lines.append(
        f"- Étapes : {lab['ok']} ✓ · {lab['comprehension_error']} compréhension · "
        f"{lab['selection_error']} sélection · {lab['argument_error']} arguments"
    )
    lines.append(f"- Tours : {s['n_tours']} · appels d’outils : {s['n_appels_outils']} · fin : {s['fin']}")
    if s.get("omissions"):
        lines.append("- Actions attendues jamais faites : " + ", ".join(o["outil"] for o in s["omissions"]))
    return "\n".join(lines)
