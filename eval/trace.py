"""Convert an episode's message list into JSONL trace events.

One event per user message, per agent text message and per tool call (the tool
result is merged into its call event). Fields: index, tour, auteur, texte,
outil, arguments, resultat, label.
"""

from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

from eval.steps import ToolCall

STOP_TOKEN = "###STOP###"


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):  # content blocks
        return "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    return str(content)


def _parse_result(content: Any) -> Any:
    text = _text(content)
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        if text.startswith("Error"):
            return {"erreur": text}
        return text


def messages_to_events(messages: list[BaseMessage]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    by_call_id: dict[str, dict[str, Any]] = {}
    tour = 0
    for msg in messages:
        if isinstance(msg, HumanMessage):
            tour += 1
            events.append(_event(len(events), tour, "utilisateur", texte=_text(msg.content)))
        elif isinstance(msg, AIMessage):
            text = _text(msg.content).strip()
            if text:
                events.append(_event(len(events), tour, "agent", texte=text))
            for tc in msg.tool_calls or []:
                ev = _event(len(events), tour, "agent", outil=tc["name"], arguments=dict(tc.get("args") or {}))
                ev["appel_id"] = tc.get("id")
                events.append(ev)
                if tc.get("id"):
                    by_call_id[tc["id"]] = ev
        elif isinstance(msg, ToolMessage):
            ev = by_call_id.get(msg.tool_call_id)
            if ev is not None:
                ev["resultat"] = _parse_result(msg.content)
    return events


def _event(index: int, tour: int, auteur: str, texte: str | None = None, outil: str | None = None,
           arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "index": index,
        "tour": tour,
        "auteur": auteur,
        "texte": texte,
        "outil": outil,
        "arguments": arguments,
        "resultat": None,
        "label": None,
    }


def tool_calls_from_events(events: list[dict[str, Any]]) -> list[ToolCall]:
    return [
        ToolCall(outil=e["outil"], arguments=e["arguments"] or {}, resultat=e.get("resultat"), index=e["index"])
        for e in events
        if e.get("outil")
    ]


def transcript_text(events: list[dict[str, Any]], include_tools: bool = True) -> str:
    """Human-readable transcript with event indices (used by the LLM judge)."""
    lines = []
    for e in events:
        if e["outil"]:
            if include_tools:
                res = json.dumps(e.get("resultat"), ensure_ascii=False)
                if len(res) > 600:
                    res = res[:600] + "…"
                lines.append(f"[{e['index']}] AGENT → outil {e['outil']}({json.dumps(e['arguments'], ensure_ascii=False)}) = {res}")
        else:
            who = "CLIENT" if e["auteur"] == "utilisateur" else "AGENT"
            lines.append(f"[{e['index']}] {who} : {e['texte']}")
    return "\n".join(lines)
