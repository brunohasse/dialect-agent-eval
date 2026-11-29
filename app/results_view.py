"""'Résultats' tab: precomputed metrics (results/summary/summary.json), not live runs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import gradio as gr
import pandas as pd
import plotly.graph_objects as go

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = ROOT / "results" / "summary" / "summary.json"
DEMO_SUMMARY = ROOT / "results" / "demo" / "summary.json"
TRACES_ZIP = SUMMARY.parent / "traces.zip"
DEMO_ZIP = DEMO_SUMMARY.parent / "traces.zip"

STEP_LABELS = {"comprehension": "Compréhension", "selection": "Sélection d'outil", "argument": "Arguments", "aucune": "Aucune erreur"}
STEP_COLORS = {"comprehension": "#d97706", "selection": "#7c3aed", "argument": "#dc2626", "aucune": "#94a3b8"}
SIM_FR = {"human": "Humains", "generic": "Simulateur générique", "calibrated": "Simulateur calibré", "scripted": "Scripté"}


def load_summary() -> tuple[dict[str, Any] | None, Path | None]:
    for path, z in ((SUMMARY, TRACES_ZIP), (DEMO_SUMMARY, DEMO_ZIP)):
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8")), (z if z.exists() else None)
    return None, None


def _pick_rows(summary: dict[str, Any]) -> list[dict[str, Any]]:
    """Comparison rows: QC variant, calibrated simulator when available."""
    rows = [r for r in summary["par_modele"] if r["variante"] == "qc"]
    sims = {r["simulateur"] for r in rows}
    for preferred in ("calibrated", "generic", "scripted"):
        if preferred in sims:
            return [r for r in rows if r["simulateur"] == preferred]
    return rows


def _layout(fig: go.Figure, title: str, y_title: str, pct: bool = True) -> go.Figure:
    fig.update_layout(
        title=title, template="plotly_white", height=360, margin=dict(l=40, r=20, t=60, b=40),
        yaxis=dict(title=y_title, tickformat=".0%" if pct else None, range=[0, 1] if pct else None),
        legend=dict(orientation="h", y=-0.2), font=dict(size=13),
    )
    return fig


def success_chart(rows: list[dict[str, Any]]) -> go.Figure:
    x = [r["agent_model"] for r in rows]
    y = [r["taux_succes"] for r in rows]
    lo = [r["taux_succes"] - (r["taux_succes_ic95"][0] or 0) for r in rows]
    hi = [(r["taux_succes_ic95"][1] or 0) - r["taux_succes"] for r in rows]
    fig = go.Figure(go.Bar(x=x, y=y, marker_color="#2563eb", error_y=dict(type="data", array=hi, arrayminus=lo),
                           text=[f"{v:.0%}" for v in y], textposition="outside"))
    return _layout(fig, "Taux de succès par modèle (IC 95 % bootstrap)", "Succès")


def first_error_chart(rows: list[dict[str, Any]], key: str = "agent_model", names: dict | None = None) -> go.Figure:
    fig = go.Figure()
    for step in ("comprehension", "selection", "argument", "aucune"):
        fig.add_bar(name=STEP_LABELS[step], x=[(names or {}).get(r[key], r[key]) for r in rows],
                    y=[r["premiere_erreur"][step] for r in rows], marker_color=STEP_COLORS[step])
    fig.update_layout(barmode="stack")
    return _layout(fig, "Étape de la première erreur", "Part des épisodes")


def propagation_chart(rows: list[dict[str, Any]]) -> go.Figure:
    fig = go.Figure()
    fig.add_bar(name="Propagation (erreur → échec)", x=[r["agent_model"] for r in rows],
                y=[r["propagation"] for r in rows], marker_color="#dc2626")
    fig.add_bar(name="Récupération (erreur → succès)", x=[r["agent_model"] for r in rows],
                y=[r["recuperation"] for r in rows], marker_color="#16a34a")
    fig.update_layout(barmode="group")
    return _layout(fig, "Après une erreur : propagation ou récupération", "Part des épisodes avec erreur")


def models_table(summary: dict[str, Any]) -> pd.DataFrame:
    rows = []
    for r in summary["par_modele"]:
        pk = next((k for k in r if k.startswith("pass^")), None)
        rows.append({
            "Agent": r["agent_model"], "Simulateur": SIM_FR.get(r["simulateur"], r["simulateur"]),
            "Variante": r["variante"], "Épisodes": r["n_episodes"], "Succès": _pct(r["taux_succes"]),
            pk or "pass^k": _pct(r.get(pk)) if pk else "–", "Propagation": _pct(r["propagation"]),
            "Récupération": _pct(r["recuperation"]), "Tours moyens": _num(r["tours_moyens"]),
        })
    return pd.DataFrame(rows)


def gap_table(summary: dict[str, Any]) -> pd.DataFrame:
    return pd.DataFrame([{
        "Agent": g["agent_model"], "Simulateur": SIM_FR.get(g["simulateur"], g["simulateur"]),
        "Succès (référence)": _pct(g["succes_ref"]), "Succès (québécois)": _pct(g["succes_qc"]),
        "Écart dialectal": _pct(g["ecart_dialectal"]),
    } for g in summary["ecart_dialectal"]])


def fidelity_table(fid: dict[str, Any]) -> pd.DataFrame:
    rows = []
    for name, g in fid["groupes"].items():
        comp = fid["comparaisons"].get(name, {})
        rows.append({
            "Groupe": SIM_FR.get(name, name), "Épisodes": g["n_episodes"], "Succès": _pct(g["taux_succes"]),
            "Tours moyens": _num(g["tours_moyens"]),
            "|Δ succès| vs humains": _pct(comp.get("ecart_succes_abs")) if comp else "–",
            "JS 1re erreur vs humains": _num(comp.get("js_premiere_erreur"), 3) if comp else "–",
        })
    return pd.DataFrame(rows)


def _pct(v: float | None) -> str:
    return "–" if v is None else f"{v:.0%}"


def _num(v: float | None, d: int = 1) -> str:
    return "–" if v is None else f"{v:.{d}f}"


def build() -> None:
    summary, zip_path = load_summary()
    if summary is None:
        gr.Markdown("Aucun résultat précalculé pour l'instant. Lancez `python -m runner.batch` puis "
                    "`python -m runner.summarize`.")
        return
    if summary.get("demo"):
        gr.Markdown("> ⚠️ **Données de démonstration** : traces scriptées (aucun vrai modèle, aucun vrai "
                    "participant). Elles servent seulement à montrer les mesures.")
    gr.Markdown(f"_{summary['n_episodes']} épisodes · généré le {summary['genere_le']}. "
                "Avec si peu de données, les résultats sont indicatifs seulement._")
    rows = _pick_rows(summary)
    if rows:
        with gr.Row():
            gr.Plot(success_chart(rows))
            gr.Plot(first_error_chart(rows))
        gr.Plot(propagation_chart(rows))
    gr.Markdown("### Tous les groupes")
    gr.Dataframe(models_table(summary), interactive=False, wrap=True)
    if summary["ecart_dialectal"]:
        gr.Markdown("### Écart dialectal (succès référence − succès québécois)")
        gr.Dataframe(gap_table(summary), interactive=False)

    fid = summary["fidelite"]
    gr.Markdown(f"### Fidélité du simulateur (modèle de référence : `{fid['reference_agent']}`)")
    if fid["groupes"]:
        gr.Dataframe(fidelity_table(fid), interactive=False)
        groups = [{"g": k, "premiere_erreur": v["premiere_erreur"]} for k, v in fid["groupes"].items()]
        gr.Plot(first_error_chart(groups, key="g", names=SIM_FR))
        if "human" not in fid["groupes"]:
            gr.Markdown("_Pas encore de conversations humaines : la comparaison avec les humains apparaîtra ici._")
    else:
        gr.Markdown("_Pas encore de données pour le modèle de référence._")
    if zip_path:
        gr.DownloadButton("Télécharger les traces anonymisées (JSONL)", value=str(zip_path))
