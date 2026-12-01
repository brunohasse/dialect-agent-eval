"""complet (committee) and collecte (participants) modes."""

import gradio as gr

from app import main as m

FORBIDDEN_IN_COLLECTION = ("qr1", "h1 ", "hypoth", "piège", "résultats", "simuler", "simulateur")


def _tab_labels(demo):
    return [b.label for b in demo.blocks.values() if isinstance(b, gr.Tab)]


def _page_text(demo):
    parts = []
    for b in demo.blocks.values():
        for attr in ("value", "label"):
            v = getattr(b, attr, None)
            if isinstance(v, str):
                parts.append(v)
    return "\n".join(parts)


def test_complet_tabs():
    assert _tab_labels(m.build_app("complet")) == ["Présentation", "Participer", "Simuler", "Résultats"]


def test_collecte_only_participer_and_no_priming():
    demo = m.build_app("collecte")
    assert _tab_labels(demo) == ["Participer"]
    text = _page_text(demo).lower()
    for word in FORBIDDEN_IN_COLLECTION:
        assert word not in text, word


def test_both_modes_have_sidebar():
    for mode in m.MODES:
        assert any(isinstance(b, gr.Sidebar) for b in m.build_app(mode).blocks.values())


def test_main_prints_mode(monkeypatch, capsys):
    launched = {}

    class Fake:
        def queue(self, **kw):
            return self

        def launch(self, **kw):
            launched.update(kw)

    monkeypatch.setattr(m, "build_app", lambda mode="complet": launched.setdefault("mode", mode) and Fake())
    m.main(["--mode", "collecte"])
    out = capsys.readouterr().out
    assert "collecte" in out.lower() and launched["mode"] == "collecte"


def test_main_hides_gradio_footer_links(monkeypatch):
    # The footer links ("Use via API", "Settings") follow the browser language, not the app's French.
    launched = {}

    class Fake:
        def queue(self, **kw):
            return self

        def launch(self, **kw):
            launched.update(kw)

    monkeypatch.setattr(m, "build_app", lambda mode="complet": Fake())
    m.main([])
    assert launched["footer_links"] == []


def test_no_markdown_block_ends_with_a_heading():
    # A Markdown block whose last line is a heading overflows its container by 1px and shows a scrollbar.
    for mode in m.MODES:
        for b in m.build_app(mode).blocks.values():
            if isinstance(b, gr.Markdown) and isinstance(b.value, str) and b.value.strip():
                last = [ln for ln in b.value.strip().splitlines() if ln.strip()][-1]
                assert not last.lstrip().startswith("#"), b.value[:60]


def test_sidebar_closed_in_collection_mode():
    for mode, is_open in (("complet", True), ("collecte", False)):
        side = next(b for b in m.build_app(mode).blocks.values() if isinstance(b, gr.Sidebar))
        assert side.open is is_open


def test_participer_receives_the_app_mode():
    for mode in m.MODES:
        states = [b.value for b in m.build_app(mode).blocks.values() if isinstance(b, gr.State)]
        assert mode in states
