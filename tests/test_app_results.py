"""Paper-style « Résultats » section."""

import json
from pathlib import Path

import gradio as gr

from app import results_view


def test_model_label():
    assert results_view.model_label("openai/gpt-4.1-mini") == "GPT-4.1 mini"
    assert results_view.model_label("x/unknown") == "x/unknown"


def _summary(runs):
    return {"n_episodes": 3, "genere_le": "2026-12-01 10:00", "runs": runs, "demo": False,
            "par_modele": [{"agent_model": "openai/gpt-4.1-mini"}, {"agent_model": "a/b"}]}


def test_provenance_with_missing_run_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(results_view, "RUNS", tmp_path)
    line = results_view.provenance(_summary(["gone"]))
    assert "3 épisodes" in line and "2 agents" in line and "2026-12-01" in line


def test_provenance_names_simulator(monkeypatch, tmp_path):
    monkeypatch.setattr(results_view, "RUNS", tmp_path)
    (tmp_path / "r1").mkdir()
    (tmp_path / "r1" / "run.json").write_text(json.dumps(
        {"simulator_model": "google/gemini-3.6-flash", "simulator": "generic"}), encoding="utf-8")
    line = results_view.provenance(_summary(["r1"]))
    assert "gemini-3.6-flash" in line and "générique" in line


def test_results_build_with_repo_summary():
    with gr.Blocks() as demo:
        results_view.build()
    text = " ".join(str(getattr(b, "value", "")) for b in demo.blocks.values())
    assert "Figure 1" in text and "Tableau 1" in text


def test_results_build_without_summary(monkeypatch, tmp_path):
    monkeypatch.setattr(results_view, "SUMMARY", tmp_path / "none.json")
    monkeypatch.setattr(results_view, "DEMO_SUMMARY", tmp_path / "none2.json")
    with gr.Blocks():
        results_view.build()


def test_results_build_demo_summary_is_flagged(monkeypatch):
    monkeypatch.setattr(results_view, "SUMMARY", results_view.DEMO_SUMMARY.parent / "absent.json")
    with gr.Blocks() as demo:
        results_view.build()
    text = " ".join(str(getattr(b, "value", "")) for b in demo.blocks.values())
    assert "Données de démonstration" in text


def test_no_emoji_in_results_copy():
    src = Path(results_view.__file__).read_text(encoding="utf-8")
    for ch in ("⚠", "✅", "❌", "🧪"):
        assert ch not in src


def test_summary_table_has_column_widths():
    # Without widths the 9 numeric headers wrapped mid-word ("Varian/te", "Épisod/es").
    with gr.Blocks() as demo:
        results_view.build()
    tables = [b for b in demo.blocks.values() if isinstance(b, gr.Dataframe)]
    assert tables and tables[0].column_widths and len(tables[0].column_widths) == 9


def test_summary_table_uses_short_simulator_names():
    summary, _ = results_view.load_summary()
    assert "Simulateur générique" not in set(results_view.models_table(summary)["Simulateur"])


def test_provenance_without_run_json_uses_summary_and_shown_rows(monkeypatch, tmp_path):
    monkeypatch.setattr(results_view, "RUNS", tmp_path)  # run.json absent, as in any clone
    summary = {"n_episodes": 4, "genere_le": "2026-12-01 10:00", "runs": ["gone"], "demo": False,
               "par_modele": [{"agent_model": "a/b", "simulateur": "generic", "variante": "qc"},
                              {"agent_model": "a/b", "simulateur": "calibrated", "variante": "qc"}],
               "simulateurs": {"generic": {"modele": "g/gen", "prompt": "sim-v2"},
                               "calibrated": {"modele": "g/cal", "prompt": "sim-v2"}}}
    line = results_view.provenance(summary)
    assert "calibré" in line and "g/cal" in line and "sim-v2" in line  # the variant actually plotted
    assert "g/gen" not in line
