"""Theme and shared figure style."""

import gradio as gr
import plotly.graph_objects as go

from app import style


def test_figure_layout_has_no_title_and_white_background():
    fig = style.figure_layout(go.Figure(), "Succès")
    assert not fig.layout.title.text  # captions are Markdown, numbered, outside the figure
    assert fig.layout.plot_bgcolor == "white" and fig.layout.paper_bgcolor == "white"
    assert fig.layout.legend.orientation == "h"
    assert fig.layout.yaxis.tickformat == ".0%" and tuple(fig.layout.yaxis.range) == (0, 1)
    assert fig.layout.xaxis.showgrid is False


def test_figure_layout_counts_axis():
    fig = style.figure_layout(go.Figure(), "Tours", pct=False)
    assert fig.layout.yaxis.tickformat in (None, "") and fig.layout.yaxis.range is None


def test_step_colors_fixed():
    assert set(style.STEP_COLORS) == set(style.STEP_ORDER) == {"comprehension", "selection", "argument", "aucune"}
    assert len(set(style.STEP_COLORS.values())) == 4
    assert set(style.OUTCOME_COLORS) == {"propagation", "recuperation"}


def test_theme_is_sober_base():
    assert isinstance(style.THEME, gr.themes.Base) and not isinstance(style.THEME, gr.themes.Soft)


def test_results_charts_use_shared_palette():
    from app import results_view

    rows = [{"agent_model": "openai/gpt-4.1-mini", "taux_succes": 0.9, "taux_succes_ic95": [0.8, 1.0],
             "premiere_erreur": {"comprehension": 0.1, "selection": 0, "argument": 0, "aucune": 0.9},
             "propagation": 1.0, "recuperation": 0.0}]
    fig = results_view.first_error_chart(rows)
    assert [t.marker.color for t in fig.data] == [style.STEP_COLORS[s] for s in style.STEP_ORDER]
    assert not results_view.success_chart(rows).layout.title.text
