"""Visual identity: Gradio theme (theme API only, no CSS) and the shared Plotly figure style."""

from __future__ import annotations

import gradio as gr
import plotly.graph_objects as go

FONT = "Source Sans 3"
# Plotly sizes legends with the figure font; a system font avoids truncated entries.
FIGURE_FONT = "Arial, Helvetica, sans-serif"
ACCENT = "#3B4A8C"  # single accent (deep indigo) for bars and primary actions

# Okabe–Ito, colour-blind safe. Fixed across every figure so the reader learns them once.
STEP_ORDER = ("comprehension", "selection", "argument", "aucune")
STEP_COLORS = {"comprehension": "#E69F00", "selection": "#CC79A7", "argument": "#D55E00", "aucune": "#BBBBBB"}
OUTCOME_COLORS = {"propagation": "#D55E00", "recuperation": "#009E73"}

THEME = gr.themes.Base(
    primary_hue=gr.themes.colors.indigo,
    secondary_hue=gr.themes.colors.slate,
    neutral_hue=gr.themes.colors.slate,
    radius_size=gr.themes.sizes.radius_sm,
    spacing_size=gr.themes.sizes.spacing_lg,
    font=[gr.themes.GoogleFont(FONT), "ui-sans-serif", "sans-serif"],
    font_mono=[gr.themes.GoogleFont("IBM Plex Mono"), "ui-monospace", "monospace"],
).set(
    block_shadow="none",
    block_shadow_dark="none",
    button_primary_shadow="none",
    button_primary_shadow_hover="none",
    button_secondary_shadow="none",
    button_secondary_shadow_hover="none",
    input_shadow="none",
    shadow_drop="none",
    shadow_drop_lg="none",
    prose_header_text_weight="600",
    section_header_text_weight="600",
)


def figure_layout(fig: go.Figure, y_title: str, pct: bool = True) -> go.Figure:
    """Paper-style figure: white, light horizontal grid only, no in-figure title, legend below."""
    fig.update_layout(
        template="plotly_white", plot_bgcolor="white", paper_bgcolor="white", height=340,
        margin=dict(l=56, r=16, t=48, b=40), font=dict(family=FIGURE_FONT, size=13, color="#1f2937"),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, xanchor="left", title=None), bargap=0.35,
    )
    fig.update_xaxes(showgrid=False, linecolor="#9ca3af", ticks="", automargin=True)
    fig.update_yaxes(title_text=y_title, gridcolor="#e5e7eb", zeroline=False,
                     tickformat=".0%" if pct else None, range=[0, 1] if pct else None)
    return fig
