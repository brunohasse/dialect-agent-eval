"""Episode rendering: summaries, transcript titles and the step legend."""

from app import render

EMOJI = ("✅", "❌", "🔧", "⚠", "🧪")


def _summary(ok: bool) -> dict:
    fe = None if ok else {"etape": "argument", "outil": "retourner_article", "raison": "motif faux"}
    return {"succes": ok, "premiere_erreur": fe, "propagation": not ok,
            "labels": {"ok": 2, "comprehension_error": 0, "selection_error": 0, "argument_error": 0 if ok else 1},
            "n_tours": 4, "n_appels_outils": 3, "fin": "utilisateur_stop", "omissions": []}


def test_summary_markdown_is_a_table_without_emoji():
    for ok, word in ((True, "Réussie"), (False, "Non réussie")):
        md = render.summary_markdown(_summary(ok))
        assert word in md and "|" in md
        assert not any(e in md for e in EMOJI)
    assert "arguments (retourner_article)" in render.summary_markdown(_summary(False))


def test_tool_title_has_no_emoji():
    chat = render.events_to_chat([{"outil": "trouver_client", "arguments": {}, "resultat": {}, "label": "ok"}])
    assert chat[0]["metadata"]["title"].startswith("Outil · trouver_client")


def test_step_legend_defines_every_label():
    for word in ("✓", "sélection", "argument", "compréhension"):
        assert word in render.STEP_LEGEND
