"""Sidebar and « Présentation » tab."""

import json

import gradio as gr

from app import content, presentation, results_view

FORBIDDEN_IN_COLLECTION = ("qr1", "h1", "hypoth", "piège", "résultats", "simuler")


def _stats():
    return {"episodes_simules": "112", "conversations_humaines": "0", "modeles": "4",
            "simulateur": "google/gemini-3.6-flash", "simulateur_variante": "generic",
            "genere_le": "2026-12-01 11:01"}


def test_sidebar_collecte_has_no_research_content():
    meta = content.load_meta()
    md = presentation.sidebar_markdown(meta, "collecte", _stats())
    assert meta["titre"] in md and meta["contact"] in md
    low = md.lower()
    for word in FORBIDDEN_IN_COLLECTION:
        assert word not in low, word
    assert "112" not in md  # no results in collection mode


def test_sidebar_complet_shows_identity_and_status():
    md = presentation.sidebar_markdown(content.load_meta(), "complet", _stats())
    for label in ("Auteur", "Direction", "Institution", "À compléter", "n = 112"):
        assert label in md, label


def _point_results_at(monkeypatch, root):
    monkeypatch.setattr(results_view, "SUMMARY", root / "summary" / "summary.json")
    monkeypatch.setattr(results_view, "DEMO_SUMMARY", root / "demo" / "summary.json")
    monkeypatch.setattr(presentation, "RESULTS", root)


def test_project_stats_without_any_data(monkeypatch, tmp_path):
    _point_results_at(monkeypatch, tmp_path)
    s = presentation.project_stats()
    assert s["episodes_simules"] == "–" and s["conversations_humaines"] == "0" and s["simulateur"] == "–"


def test_project_stats_reads_summary_runs_and_humans(monkeypatch, tmp_path):
    _point_results_at(monkeypatch, tmp_path)
    (tmp_path / "summary").mkdir()
    (tmp_path / "summary" / "summary.json").write_text(json.dumps({
        "demo": False, "n_episodes": 56, "genere_le": "2026-12-01 10:00", "runs": ["r1"],
        "par_modele": [{"agent_model": "a/x"}, {"agent_model": "b/y"}, {"agent_model": "a/x"}],
    }), encoding="utf-8")
    (tmp_path / "runs" / "r1").mkdir(parents=True)
    (tmp_path / "runs" / "r1" / "run.json").write_text('{"simulator_model": "google/gemini-3.6-flash", "simulator": "calibrated"}', encoding="utf-8")
    (tmp_path / "human").mkdir()
    (tmp_path / "human" / "episodes.jsonl").write_text("{}\n{}\n", encoding="utf-8")
    s = presentation.project_stats()
    assert s == {"episodes_simules": "56", "conversations_humaines": "2", "modeles": "2",
                 "simulateur": "google/gemini-3.6-flash", "simulateur_variante": "calibrated",
                 "genere_le": "2026-12-01 10:00"}
    assert presentation.state_table(s).iloc[2]["Statut"] == "calibré"


def test_demo_summary_does_not_count_as_results(monkeypatch, tmp_path):
    _point_results_at(monkeypatch, tmp_path)
    (tmp_path / "demo").mkdir()
    (tmp_path / "demo" / "summary.json").write_text(json.dumps({
        "demo": True, "n_episodes": 7, "genere_le": "x", "runs": [], "par_modele": [{"agent_model": "scripted"}],
    }), encoding="utf-8")
    assert presentation.project_stats()["episodes_simules"] == "–"


def test_presentation_and_sidebar_build():
    meta, stats = content.load_meta(), presentation.project_stats()
    with gr.Blocks():
        presentation.build_sidebar(meta, "complet", stats)
        with gr.Tab("Présentation"):
            presentation.build_presentation(meta, stats)


def test_sidebar_identity_is_not_a_headerless_table():
    md = presentation.sidebar_markdown(content.load_meta(), "complet", _stats())
    assert "| |" not in md and "**Auteur**" in md


def test_project_stats_without_run_json(monkeypatch, tmp_path):
    _point_results_at(monkeypatch, tmp_path)
    (tmp_path / "summary").mkdir()
    (tmp_path / "summary" / "summary.json").write_text(json.dumps({
        "demo": False, "n_episodes": 8, "genere_le": "x", "runs": ["gone"],
        "par_modele": [{"agent_model": "a/x", "simulateur": "generic", "variante": "qc"}],
        "simulateurs": {"generic": {"modele": "google/gemini-3.6-flash", "prompt": "sim-v2"}},
    }), encoding="utf-8")
    s = presentation.project_stats()
    assert s["simulateur"] == "google/gemini-3.6-flash" and s["simulateur_variante"] == "generic"
