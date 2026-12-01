# Academic UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the Gradio app read as a research instrument for a thesis committee, with a participant-safe collection mode.

**Architecture:** Split presentation concerns out of `app/main.py` into small modules: `app/content.py` (metadata + French academic copy), `app/style.py` (theme + Plotly figure style), `app/presentation.py` (sidebar + « Présentation » tab). `results_view.py` is rewritten as a paper-style results section. `build_app(mode)` assembles tabs per mode. No logic in evaluation/agent/simulator changes.

**Tech Stack:** Python 3.11+, Gradio 6.32 (theme API, `gr.Sidebar`, `gr.Accordion`, `gr.Group`), Plotly, pytest.

**Spec:** `docs/superpowers/specs/2026-12-01-academic-ui-design.md`

## Global Constraints

- Standard Gradio only: **no custom CSS, no JavaScript**. `CSS` in `app/main.py` is removed.
- User-facing text in French; code/comments/docs in English.
- **No emoji anywhere in the UI** (app/*.py strings rendered to the page). ✓ is allowed only as the step label "ok" in transcripts/legend.
- Missing metadata renders exactly `À compléter`.
- Modes: `complet` (default) and `collecte`; CLI `--mode`, env `APP_MODE`.
- Collection mode text must contain none of: `QR1`, `H1`, `hypoth`, `piège`, `Résultats`, `Simuler`.
- Step colours fixed across all figures; figures have no in-figure title (captions are Markdown).
- Existing tests keep passing (`uv run pytest -q`).

## Review Focus

1. Unknown `--mode`/`APP_MODE` value → startup fails with a clear message (not silently `complet`). Test in Task 1.
2. `configs/app.yaml` missing or a key empty/null → `À compléter`, no crash. Test in Task 1.
3. No `results/summary/summary.json` (fresh clone) → Présentation « État actuel » and Résultats still build (demo or "à venir"). Test in Tasks 3 and 4.
4. `summary.json` lists a run whose `results/runs/<id>/run.json` is gone (archived) → provenance shows what it can, no crash. Test in Task 4.
5. Model id absent from `configs/models.yaml` labels → raw id shown. Test in Task 4.

---

### Task 1: Metadata, copy and mode parsing

**Files:**
- Create: `configs/app.yaml`, `app/content.py`
- Modify: `app/main.py` (`parse_args`, `main`)
- Test: `tests/test_app_content.py`, `tests/test_app_cli.py`

**Interfaces:**
- Produces: `content.MISSING = "À compléter"`; `content.load_meta(path: Path | None = None) -> dict[str, str]` with keys `titre, sous_titre, auteur, direction, institution, annee, contact, statut` (all `str`, missing/empty → `MISSING`); copy constants `RESUME: str`, `QUESTIONS: list[tuple[str, str, str]]` (code, short name, text, e.g. `("QR1", "Fidélité", "…")`), `HYPOTHESES: list[tuple[str, str]]`, `PROTOCOLE: list[tuple[str, str]]` (step name, one line), `REFERENCES: str`, `METHODOLOGIE: str`, `METRIQUES: str`, `LIMITES: str`, `CONSENTEMENT: str`; `main.MODES = ("complet", "collecte")`; `parse_args` returns `.mode`.

- [ ] **Step 1: Write failing tests** — `test_load_meta_defaults_missing_keys(tmp_path)`: yaml with only `titre: X` → `meta["titre"] == "X"`, `meta["auteur"] == "À compléter"`, `meta["annee"]` is str. `test_load_meta_missing_file(tmp_path)` → every value `== "À compléter"`. `test_consent_does_not_prime()`: `CONSENTEMENT` lowercased contains none of `hypoth`, `piège`, `erreur`, `mitaines`, `tuque`. `test_mode_default_and_env(monkeypatch)`: `parse_args([]).mode == "complet"`; with `APP_MODE=collecte` → `"collecte"`. `test_bad_mode_rejected()`: `parse_args(["--mode", "x"])` raises `SystemExit`.
- [ ] **Step 2: Run** `uv run pytest -q tests/test_app_content.py tests/test_app_cli.py` → FAIL (module missing / no `mode`).
- [ ] **Step 3: Implement.** `configs/app.yaml` exactly as in the spec ("Project metadata"). `app/content.py`: `load_meta` reads `configs/app.yaml` with `yaml.safe_load`, tolerates missing file. Copy translated to French from `IMPLEMENTATION_PLAN.md` §2 (QR1–3, H1–3) and README (protocol, metrics, limits); `CONSENTEMENT` reworded from `CONSENT_MD` as « Information et consentement » with sections Objectif (neutral: "comprendre comment des agents conversationnels servent des clients qui écrivent en français québécois"), Ce qui est enregistré, Vos droits, Contact (`{contact}` placeholder filled from meta). `parse_args`: `--mode` with `choices=MODES`, default `os.environ.get("APP_MODE", "complet")`; an invalid `APP_MODE` must also fail (validate after parsing, `p.error(...)`).
- [ ] **Step 4: Run** the same command → PASS; then `uv run pytest -q` → all pass.
- [ ] **Step 5: Commit** `feat(app): project metadata, academic copy and --mode option`.

### Task 2: Theme and figure style

**Files:**
- Create: `app/style.py`
- Modify: `app/main.py` (drop `THEME`, `CSS`; import theme), `app/results_view.py` (use style helpers)
- Test: `tests/test_app_style.py`

**Interfaces:**
- Produces: `style.THEME: gr.themes.Base`; `style.STEP_ORDER = ("comprehension", "selection", "argument", "aucune")`; `style.STEP_COLORS: dict[str, str]` (colour-blind-safe, fixed); `style.ACCENT: str`; `style.OUTCOME_COLORS = {"propagation": …, "recuperation": …}`; `style.figure_layout(fig: go.Figure, y_title: str, pct: bool = True) -> go.Figure`.

- [ ] **Step 1: Write failing tests** — `test_figure_layout_has_no_title()`: `figure_layout(go.Figure(), "Succès").layout.title.text` is `None` or `""`; `.layout.plot_bgcolor` is white; legend orientation `"h"`. `test_step_colors_fixed()`: keys == `set(STEP_ORDER)`, 4 distinct values. `test_theme_is_base()`: `isinstance(THEME, gr.themes.Base)` and not `gr.themes.Soft`.
- [ ] **Step 2: Run** `uv run pytest -q tests/test_app_style.py` → FAIL.
- [ ] **Step 3: Implement.** Theme: `gr.themes.Base(primary_hue=indigo, neutral_hue=slate, radius_size=sm, font=[GoogleFont("Source Sans 3"), "sans-serif"], font_mono=[GoogleFont("IBM Plex Mono"), "monospace"])` plus `.set(...)` turning shadows off; serif for headings only if the theme API exposes a heading font variable (else skip — spec allows). Palette (Okabe–Ito): comprehension `#E69F00`, selection `#CC79A7`, argument `#D55E00`, aucune `#BBBBBB`; propagation `#D55E00`, recuperation `#009E73`; ACCENT `#3B4A8C`. `figure_layout`: white bg, y-grid only light grey, font family Source Sans 3, legend below, height 340, margins tight, percent axis 0–1 when `pct`. In `results_view.py` replace `_layout`, `STEP_COLORS`, hard-coded colours with style imports; remove `title=` from figures.
- [ ] **Step 4: Run** `uv run pytest -q` → all pass.
- [ ] **Step 5: Commit** `feat(app): sober theme and shared figure style`.

### Task 3: Sidebar and « Présentation » tab

**Files:**
- Create: `app/presentation.py`
- Test: `tests/test_app_presentation.py`

**Interfaces:**
- Consumes: `content.load_meta`, copy constants (Task 1); `results_view.load_summary()` (existing).
- Produces: `presentation.project_stats() -> dict[str, str]` keys `episodes_simules, conversations_humaines, modeles, simulateur, genere_le` (strings; `"–"`/« à venir » when absent); `presentation.sidebar_markdown(meta: dict, mode: str, stats: dict) -> str`; `presentation.build_sidebar(meta, mode, stats) -> None`; `presentation.build_presentation(meta, stats) -> None` (inside a `gr.Tab` context).

- [ ] **Step 1: Write failing tests** — `test_sidebar_collecte_has_no_research_content()`: `sidebar_markdown(meta, "collecte", stats)` contains `meta["titre"]`, `meta["contact"]`, none of the forbidden strings (Global Constraints). `test_sidebar_complet_shows_identity()`: contains `Auteur`, `Direction`, `Institution`, `À compléter`, and the episode count. `test_project_stats_without_summary(monkeypatch, tmp_path)`: point `results_view.SUMMARY`/`DEMO_SUMMARY` and the human dir at empty `tmp_path` → returns dict, `episodes_simules == "–"`. `test_presentation_builds()`: inside `gr.Blocks()`, `build_presentation(load_meta(), project_stats())` runs without error.
- [ ] **Step 2: Run** `uv run pytest -q tests/test_app_presentation.py` → FAIL.
- [ ] **Step 3: Implement.** `project_stats`: episodes and models from summary (`n_episodes`, distinct `agent_model` in `par_modele` excluding demo); human count from `results/human/episodes.jsonl` line count; simulator from first run's `results/runs/<id>/run.json` `simulator_model` if present. Présentation layout per spec sketch: title/subtitle (Markdown `#`/`###`), Résumé, `gr.Row` with QR column and H column, Protocole as 4 columns in a `gr.Row` ("1 · Collecte" …), « État actuel » as `gr.Dataframe` (Élément · Valeur · Statut), `gr.Accordion("Références", open=False)`.
- [ ] **Step 4: Run** `uv run pytest -q` → all pass.
- [ ] **Step 5: Commit** `feat(app): sidebar and presentation tab`.

### Task 4: Paper-style « Résultats »

**Files:**
- Modify: `app/results_view.py`
- Test: `tests/test_app_results.py`

**Interfaces:**
- Consumes: `style.*` (Task 2), `content.METHODOLOGIE/METRIQUES/LIMITES` (Task 1).
- Produces: `results_view.model_label(model_id: str) -> str` (label from `configs/models.yaml` agents, else id); `results_view.provenance(summary: dict) -> str` (one Markdown line); `results_view.build() -> None` (same entry point).

- [ ] **Step 1: Write failing tests** — `test_model_label()`: `model_label("openai/gpt-4.1-mini") == "GPT-4.1 mini"`, `model_label("x/unknown") == "x/unknown"`. `test_provenance_with_missing_run_dir()`: summary with `runs=["gone"]`, `n_episodes=3`, `genere_le="2026-12-01 10:00"` → contains `3 épisodes` and `2026-12-01`, no exception. `test_provenance_names_simulator(tmp_path, monkeypatch)`: a run dir with `run.json` `{"simulator_model": "google/gemini-3.6-flash", "simulator": "generic"}` → string contains `gemini-3.6-flash`. `test_results_build_real_and_empty(monkeypatch, tmp_path)`: `build()` inside `gr.Blocks()` succeeds with the repo summary and with no summary files. `test_no_emoji_in_results_copy()`: source of `results_view.py` contains no `⚠`, `✅`, `❌`, `🧪`.
- [ ] **Step 2: Run** `uv run pytest -q tests/test_app_results.py` → FAIL.
- [ ] **Step 3: Implement** layout per spec sketch: provenance line; « Note méthodologique » when the shown simulator is `generic` (cite H1) and « Données de démonstration » when `summary["demo"]`; Figure 1–3, Tableau 1, optional Tableau (écart dialectal) only when data, Tableau 2 + Figure 4 for fidelity (or « à venir »); each figure/table preceded by `**Figure N —** title` and followed by a one-sentence italic caption with n; x-axis uses `model_label`; three `gr.Accordion(open=False)`: Méthodologie, Définition des métriques, Limites; download button last. Number figures/tables sequentially only over those actually rendered.
- [ ] **Step 4: Run** `uv run pytest -q` → all pass.
- [ ] **Step 5: Commit** `feat(app): paper-style results section`.

### Task 5: « Participer » and « Simuler » presentation

**Files:**
- Modify: `app/main.py` (Participer/Simuler layout, `DEMO_BANNER`, consent), `app/render.py` (`summary_markdown`)
- Test: `tests/test_app_participer.py` (extend), `tests/test_app_render.py`

**Interfaces:**
- Consumes: `content.CONSENTEMENT`, `content.load_meta` (Task 1).
- Produces: `main.build_participer(meta) -> None`, `main.build_simuler() -> None` (tab bodies, used by Task 6); `render.summary_markdown(s) -> str` returns a Markdown table, no emoji; `render.STEP_LEGEND: str` (Markdown table: label, définition).

- [ ] **Step 1: Write failing tests** — `test_summary_markdown_no_emoji()`: for a success and a failure summary, output contains `Réussie`/`Non réussie`, a `|` table, and none of `✅❌`. `test_demo_banner_no_emoji()`: `"🧪" not in main.DEMO_BANNER` and `"Mode démonstration" in main.DEMO_BANNER`. Existing Participer tests still pass unchanged (`"démo" in card.lower()` must stay true).
- [ ] **Step 2: Run** `uv run pytest -q tests/test_app_render.py tests/test_app_participer.py` → FAIL.
- [ ] **Step 3: Implement.** Participer: consent in a `gr.Group` from `CONSENTEMENT` (formatted with meta contact); task card under « Votre mise en situation » in a `gr.Group`; same handlers and output lists (do not change `start_participation` outputs order). Simuler: `gr.Row` with left `gr.Column(scale=1)` (`gr.Group`: task, agent, variant, simulator, button, missing-key notice as plain text) and right `gr.Column(scale=2)` (info, transcript, `gr.Accordion("Légende des étiquettes", open=False)` with `STEP_LEGEND`). Move the tab bodies into `build_participer` / `build_simuler`.
- [ ] **Step 4: Run** `uv run pytest -q` → all pass.
- [ ] **Step 5: Commit** `feat(app): academic layout for participer and simuler`.

### Task 6: Assemble modes

**Files:**
- Modify: `app/main.py` (`build_app`, `main`)
- Test: `tests/test_app_modes.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `build_app(mode: str = "complet") -> gr.Blocks`.

- [ ] **Step 1: Write failing tests** — helper `_tab_labels(demo)` collecting `gr.Tab` labels from `demo.blocks.values()`, helper `_page_text(demo)` joining `value` of all `gr.Markdown` blocks plus sidebar text. `test_complet_tabs()`: labels == `["Présentation", "Participer", "Simuler", "Résultats"]`. `test_collecte_only_participer()`: labels == `["Participer"]`; `_page_text` lower-cased contains none of the forbidden strings. `test_main_prints_mode(monkeypatch, capsys)`: stub `build_app` to return an object whose `.queue().launch()` is a no-op; `main(["--mode", "collecte"])` prints a line containing `collecte`.
- [ ] **Step 2: Run** `uv run pytest -q tests/test_app_modes.py` → FAIL.
- [ ] **Step 3: Implement.** `build_app(mode)`: `gr.Blocks(title=meta["titre"], theme=THEME)` (theme in Blocks or launch, whichever Gradio 6.32 expects — keep it working), `build_sidebar(meta, mode, stats)`, tabs per mode. Try pinning French built-in strings (`gr.Blocks`/`launch` language or `gr.I18n`); if not possible in standard Gradio, leave a one-line comment saying so. `main`: print `Mode : complet` / `Mode : collecte (participants : onglet Participer seulement)` before launch; pass `args.mode`. Update `run_app.py` docstring and README « Sessions de collecte » command to use `--mode collecte`.
- [ ] **Step 4: Run** `uv run pytest -q` → all pass; launch `uv run python run_app.py` and `--mode collecte`, open both in the browser, check every tab renders and no emoji / Portuguese labels remain (note any left by Gradio).
- [ ] **Step 5: Commit** `feat(app): complet and collecte modes`.
