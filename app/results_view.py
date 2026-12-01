"""'Résultats' tab: precomputed metrics (results/summary/summary.json), not live runs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import gradio as gr
import pandas as pd
import plotly.graph_objects as go

import configs
from app import content
from app.style import ACCENT, OUTCOME_COLORS, STEP_COLORS, STEP_ORDER, figure_layout

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = ROOT / "results" / "summary" / "summary.json"
DEMO_SUMMARY = ROOT / "results" / "demo" / "summary.json"
TRACES_ZIP = SUMMARY.parent / "traces.zip"
DEMO_ZIP = DEMO_SUMMARY.parent / "traces.zip"
RUNS = ROOT / "results" / "runs"

STEP_LABELS = {"comprehension": "Compréhension", "selection": "Sélection d'outil", "argument": "Arguments", "aucune": "Aucune erreur"}
SIM_FR = {"human": "Humains", "generic": "Simulateur générique", "calibrated": "Simulateur calibré", "scripted": "Scripté"}
SIM_SHORT = {"human": "humains", "generic": "générique", "calibrated": "calibré", "scripted": "scripté"}


def model_label(model_id: str) -> str:
    """Readable agent name from configs/models.yaml, else the raw id."""
    return next((a["label"] for a in configs.models()["agents"] if a["id"] == model_id), model_id)


def _run_info(summary: dict[str, Any], runs_dir: Path | None = None) -> dict[str, Any]:
    for run_id in summary.get("runs", []):
        path = (runs_dir or RUNS) / run_id / "run.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    return {}


def simulator_info(summary: dict[str, Any], runs_dir: Path | None = None) -> dict[str, str | None]:
    """Simulator behind the rows actually shown: variant from the summary rows, model and prompt
    version from summary["simulateurs"]; run.json (git-ignored, local only) is a fallback."""
    rows = [r for r in summary.get("par_modele", []) if "simulateur" in r and "variante" in r]
    variant = _pick_rows({"par_modele": rows})[0]["simulateur"] if rows else None
    run = _run_info(summary, runs_dir)
    if variant is None:
        variant = run.get("simulator")
    info = (summary.get("simulateurs") or {}).get(variant or "", {})
    model = info.get("modele") or (run.get("simulator_model") if run.get("simulator") == variant else None)
    return {"variante": variant, "modele": model, "prompt": info.get("prompt")}


def provenance(summary: dict[str, Any]) -> str:
    """One line saying where the numbers come from."""
    n_agents = len({r["agent_model"] for r in summary.get("par_modele", [])})
    sim = simulator_info(summary)
    parts = [f"{summary['n_episodes']} épisodes", f"{n_agents} agent{'s' if n_agents > 1 else ''}"]
    if sim["variante"]:
        details = ", ".join(f"`{v}`" if i == 0 else v for i, v in enumerate(x for x in (sim["modele"], sim["prompt"]) if x))
        name = SIM_FR.get(sim["variante"], sim["variante"]).lower()
        parts.append(f"{name} ({details})" if details else name)
    parts.append(f"généré le {summary.get('genere_le', '–')}")
    return "**Provenance.** " + " · ".join(parts) + " · résultats indicatifs."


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


def success_chart(rows: list[dict[str, Any]]) -> go.Figure:
    x = [model_label(r["agent_model"]) for r in rows]
    y = [r["taux_succes"] for r in rows]
    lo = [r["taux_succes"] - (r["taux_succes_ic95"][0] or 0) for r in rows]
    hi = [(r["taux_succes_ic95"][1] or 0) - r["taux_succes"] for r in rows]
    fig = go.Figure(go.Bar(x=x, y=y, marker_color=ACCENT, error_y=dict(type="data", array=hi, arrayminus=lo, color="#374151"),
                           text=[f"{v:.0%}" for v in y], textposition="outside", cliponaxis=False))
    return figure_layout(fig, "Taux de succès")


def first_error_chart(rows: list[dict[str, Any]], key: str = "agent_model", names: dict | None = None) -> go.Figure:
    fig = go.Figure()
    for step in STEP_ORDER:
        fig.add_bar(name=STEP_LABELS[step], x=[(names or {}).get(r[key], model_label(r[key])) for r in rows],
                    y=[r["premiere_erreur"][step] for r in rows], marker_color=STEP_COLORS[step])
    fig.update_layout(barmode="stack")
    return figure_layout(fig, "Part des épisodes")


def propagation_chart(rows: list[dict[str, Any]]) -> go.Figure:
    fig = go.Figure()
    fig.add_bar(name="Propagation", x=[model_label(r["agent_model"]) for r in rows],
                y=[r["propagation"] for r in rows], marker_color=OUTCOME_COLORS["propagation"])
    fig.add_bar(name="Récupération", x=[model_label(r["agent_model"]) for r in rows],
                y=[r["recuperation"] for r in rows], marker_color=OUTCOME_COLORS["recuperation"])
    fig.update_layout(barmode="group")
    return figure_layout(fig, "Part des épisodes avec erreur")


def models_table(summary: dict[str, Any]) -> pd.DataFrame:
    rows = []
    for r in summary["par_modele"]:
        pk = next((k for k in r if k.startswith("pass^")), None)
        rows.append({
            "Agent": model_label(r["agent_model"]), "Simulateur": SIM_SHORT.get(r["simulateur"], r["simulateur"]),
            "Variante": r["variante"], "Épisodes": r["n_episodes"], "Succès": _pct(r["taux_succes"]),
            pk or "pass^k": _pct(r.get(pk)) if pk else "–", "Propagation": _pct(r["propagation"]),
            "Récupération": _pct(r["recuperation"]), "Tours moyens": _num(r["tours_moyens"]),
        })
    return pd.DataFrame(rows)


def gap_table(summary: dict[str, Any]) -> pd.DataFrame:
    return pd.DataFrame([{
        "Agent": model_label(g["agent_model"]), "Simulateur": SIM_FR.get(g["simulateur"], g["simulateur"]),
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


class _Numbering:
    """Numbers only the figures and tables actually rendered."""

    def __init__(self) -> None:
        self.fig = self.tab = 0

    def figure(self, title: str) -> str:
        self.fig += 1
        return f"**Figure {self.fig} —** {title}"

    def table(self, title: str) -> str:
        self.tab += 1
        return f"**Tableau {self.tab} —** {title}"


def _caption(text: str) -> None:
    gr.Markdown(f"_{text}_")


def build() -> None:
    summary, zip_path = load_summary()
    if summary is None:
        gr.Markdown("Aucun résultat précalculé pour l'instant. Lancez `python -m runner.batch` puis "
                    "`python -m runner.summarize`.")
        return
    gr.Markdown("## Résultats\n\nMesures précalculées à partir des traces enregistrées ; cette page ne lance aucune simulation.")
    if summary.get("demo"):
        gr.Markdown("**Données de démonstration.** Traces scriptées : aucun vrai modèle, aucun vrai participant. "
                    "Elles servent seulement à montrer les mesures ; aucun chiffre de cette page n'est un résultat.")
    gr.Markdown(provenance(summary))
    rows = _pick_rows(summary)
    if rows and rows[0]["simulateur"] == "generic":
        gr.Markdown("**Note méthodologique.** Ces épisodes utilisent le simulateur générique, non calibré sur des "
                    "conversations humaines. D'après l'hypothèse H1, il surestime le succès des agents : ces taux "
                    "sont à lire comme une borne haute.")
    num = _Numbering()
    if rows:
        n = ", ".join(f"{model_label(r['agent_model'])} n = {r['n_episodes']}" for r in rows)
        with gr.Row(equal_height=False):
            with gr.Column():
                gr.Markdown(num.figure("Taux de succès par agent"))
                gr.Plot(success_chart(rows), show_label=False)
                _caption(f"Proportion d'épisodes réussis (état final identique à l'attendu). Barres d'erreur : "
                         f"intervalle de confiance à 95 % par bootstrap. Variante québécoise ; {n}.")
            with gr.Column():
                gr.Markdown(num.figure("Étape d'origine de la première erreur"))
                gr.Plot(first_error_chart(rows), show_label=False)
                _caption("Répartition des épisodes selon l'étape de leur première erreur (compréhension, sélection "
                         "d'outil, arguments) ou son absence.")
        gr.Markdown(num.figure("Après une erreur : propagation ou récupération"))
        gr.Plot(propagation_chart(rows), show_label=False)
        _caption("Parmi les épisodes avec au moins une erreur : part où l'état final reste faux (propagation) "
                 "et part où l'agent se rattrape (récupération). Absence de barre : aucun épisode avec erreur.")
    gr.Markdown(num.table("Synthèse par agent, simulateur et variante"))
    gr.Dataframe(models_table(summary), interactive=False, wrap=True, show_label=False,
                 column_widths=["17%", "12%", "10%", "10%", "8%", "8%", "12%", "14%", "9%"])
    if summary["ecart_dialectal"]:
        gr.Markdown(num.table("Écart dialectal (succès en français de référence − succès en québécois)"))
        gr.Dataframe(gap_table(summary), interactive=False, show_label=False)

    fid = summary["fidelite"]
    gr.Markdown(num.table(f"Fidélité du simulateur (agent de référence : {model_label(fid['reference_agent'])})"))
    if fid["groupes"]:
        gr.Dataframe(fidelity_table(fid), interactive=False, show_label=False)
        _caption("|Δ succès| : écart absolu de taux de succès avec les conversations humaines. JS : divergence de "
                 "Jensen–Shannon entre les distributions de la première erreur (0 = identiques).")
        groups = [{"g": k, "premiere_erreur": v["premiere_erreur"]} for k, v in fid["groupes"].items()]
        gr.Markdown(num.figure("Profil de la première erreur par groupe"))
        gr.Plot(first_error_chart(groups, key="g", names=SIM_FR), show_label=False)
        if "human" not in fid["groupes"]:
            _caption("Comparaison avec les humains à venir : aucune conversation humaine collectée pour l'instant.")
    else:
        _caption("À venir : aucun épisode avec l'agent de référence.")

    with gr.Accordion("Méthodologie", open=False):
        gr.Markdown(content.METHODOLOGIE)
    with gr.Accordion("Définition des métriques", open=False):
        gr.Markdown(content.METRIQUES)
    with gr.Accordion("Limites", open=False):
        gr.Markdown(content.LIMITES)
    if zip_path:
        gr.DownloadButton("Télécharger les traces anonymisées (JSONL)", value=str(zip_path), variant="secondary")
