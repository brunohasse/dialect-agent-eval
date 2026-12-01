# Academic UI redesign — design

Date: 2026-12-01 · Status: draft for approval

## Intent

The app currently looks like a generic Gradio demo (Soft theme, emoji warnings, default Plotly
colours, no research context on screen). The audience that matters is the **supervisor and the
thesis committee**. The app must read as a research instrument: a clear question, a controlled
method, results presented with caution. It will be used two ways:

- **presented live** by the author (needs a clean opening screen to talk over), and
- **explored alone** by committee members from a link, before or after the defence (needs the
  method, metric definitions and limits available on screen, without the author).

## Goals

1. A sober, academic visual identity built **only with standard Gradio** (theme API, layout
   components, Markdown, Plotly in Python). **No custom CSS** — the existing `CSS` string is reduced
   to what is strictly needed or removed (see "Left to the builder").
2. A new opening tab **« Présentation »**: abstract, research questions, hypotheses, protocol,
   current state of the data.
3. A persistent **sidebar** with the project identity (title, author, supervisor, institution,
   year) and the "exploratory prototype" status.
4. **« Résultats »** reads like the results section of a paper: data provenance line, numbered
   figures with captions, numbered tables, and collapsible sections for method, metric
   definitions and limits.
5. A **collection mode** so participants never see the hypotheses or the simulation tools.

## Non-goals

- No change to metrics, evaluation, data, simulator or agent logic.
- No framework change (no React/HTML app), no custom CSS, no JavaScript.
- No English UI: user-facing text stays in French (project convention); code/docs in English.

## Anti-goals (failure even if it works)

- **Overselling.** Removing or softening the caution about small samples, demo data or the
  uncalibrated simulator. The redesign makes caution look deliberate, not hidden.
- **Priming participants.** Any hypothesis, research question or "trap" vocabulary visible in
  collection mode.
- **Decoration.** Gradients, emoji, colour for its own sake. A figure uses colour only to encode data.

## Approaches considered

| | Approach | Trade-off |
|---|---|---|
| A | Restyle only (theme, fonts, chart style, wording) | Fast, but the app still never states the research; the committee sees a chat and charts without context. |
| B | A + opening « Présentation » tab, sidebar, paper-style « Résultats » | Serves both live and self-guided use. Creates a risk: participants on the same link read the hypotheses. |
| **C** | **B + a collection mode (`--mode collecte`) that shows only « Participer »** | **Chosen.** Small extra cost over B; answers the committee's predictable question "did participants know what you were testing?" and also stops participants from running paid simulations. |

## Design

### Two modes

`run_app.py --mode complet` (default) and `--mode collecte`; also `APP_MODE` env var, like
`APP_AUTH`. `build_app(mode)`.

| Mode | Tabs | Sidebar |
|---|---|---|
| `complet` (committee, author) | Présentation · Participer · Simuler · Résultats | Full identity + status |
| `collecte` (participants) | Participer only | Title, institution, contact for questions. **No** research questions, hypotheses, term lists or results. |

`main()` prints which mode is running. Existing `--share` / `--auth` warnings stay.

### Project metadata

New `configs/app.yaml` (French values), read by the app:

```yaml
titre: "Évaluer des agents conversationnels avec des locuteurs du français québécois"
sous_titre: "Un simulateur d'utilisateur calibré et validé par étape"
auteur: "À compléter"
direction: "À compléter"          # supervisor
institution: "À compléter"
annee: 2026
contact: "À compléter"            # shown in collection mode
statut: "Prototype exploratoire — pas un benchmark final"
```

Placeholders render visibly as « À compléter » so a missing value is noticed before a defence.

### Visual identity (theme API only)

- Base: `gr.themes.Base` (no Soft gradients/shadows).
- Hues: primary = deep blue/indigo (a single accent for primary buttons and links);
  neutral = slate. Secondary buttons neutral.
- Fonts via `gr.themes.GoogleFont`: headings/body pairing with a **serif for headings**
  (e.g. Source Serif 4) and a readable **sans for body/UI** (e.g. Source Sans 3); monospace
  for ids/model names (e.g. IBM Plex Mono). If the theme API only allows one text font, prefer the
  sans for the UI and keep the serif feel through heading hierarchy — builder's call.
- Radius small, shadows off, spacing slightly larger — via theme constructor and `.set(...)`.
- No emoji anywhere in the UI. Notices become short labelled sentences:
  « Note méthodologique : … », « Données de démonstration : … ».

### Sidebar (complet mode)

```
┌──────────────────────────┐
│ Évaluer des agents …     │  title (bold)
│ Un simulateur calibré …  │  subtitle
│                          │
│ Auteur      À compléter  │
│ Direction   À compléter  │
│ Institution À compléter  │
│ 2026                     │
│ ───────────────────────  │
│ Statut : prototype       │
│ exploratoire. Résultats  │
│ indicatifs (n = 112).    │  n pulled from summary.json
│ ───────────────────────  │
│ Code : MIT · Données :   │
│ voir « Limites »         │
└──────────────────────────┘
```

### Tab « Présentation » (first tab, complet mode)

```
Évaluer des agents conversationnels avec des locuteurs du français québécois
Un simulateur d'utilisateur calibré et validé par étape

Résumé
  4–6 sentences (FR): problem, approach, contribution (per-step instrumentation), status.

Questions de recherche                Hypothèses de travail
  QR1 Fidélité …                         H1 Le simulateur générique surestime …
  QR2 Au-delà du score …                 H2 Les erreurs naissent surtout dans les arguments …
  QR3 Comparaison …                      H3 Même taux de succès, profils d'erreur différents …

Protocole
  1 Collecte  →  2 Calibration  →  3 Validation  →  4 Comparaison
  (one line each; numbered Markdown, side by side in a Row)

État actuel                       (live, from summary.json + results/human)
  Table: épisodes simulés · conversations humaines · modèles évalués · simulateur · date
  Each row has a status word: « disponible », « en cours », « à venir ».

▸ Références (accordion) — Seshadri et al. (ACL 2026), QFrCoRT (arXiv:2510.05026), τ-bench.
```

Text comes from README / IMPLEMENTATION_PLAN §2, translated to French; kept in a Python module
(e.g. `app/content.py`) so wording is reviewed in one place.

### Tab « Participer » (both modes)

Same flow and logic. Presentation only:
- Consent page reworded as a formal information notice (« Information et consentement »), with
  sections: objectif (neutral, no hypothesis), ce qui est enregistré, vos droits, contact.
  It must not mention errors, traps or which terms are studied.
- Task card in a bordered group with a clear label (« Votre mise en situation »).
- Demo banner (no key) as a plain « Mode démonstration » notice, no emoji.

### Tab « Simuler » (complet mode)

- Two columns: left = configuration group (task, agent, variant, simulator, button);
  right = episode transcript.
- Under the transcript, a small legend table of step labels (✓ / sélection / argument /
  compréhension) with one-line definitions, replacing the current inline sentence.
- Episode summary rendered as a compact table rather than bullets where `summary_markdown` allows.

### Tab « Résultats » (complet mode)

```
Provenance : 112 épisodes · 4 agents · simulateur générique (google/gemini-3.6-flash, sim-v2)
             · généré le 2026-12-01 · résultats indicatifs

Note méthodologique : simulateur générique non calibré ; d'après H1, il surestime le succès.

Figure 1 — Taux de succès par modèle (IC 95 %, bootstrap).        [plot]
  Caption: what is measured, n per model, how to read the error bars.
Figure 2 — Étape d'origine de la première erreur.                 [plot]
Figure 3 — Après une erreur : propagation ou récupération.        [plot]
Tableau 1 — Synthèse par agent, simulateur et variante.            [table]
Tableau 2 — Fidélité du simulateur (vs conversations humaines).   [table / "à venir"]
Figure 4 — Profil d'erreur par groupe (humains / générique / calibré).

▸ Méthodologie (accordion)       — protocol, split by participant, reps, seeds, versions
▸ Définition des métriques       — success, pass^k, first error, propagation, recovery, |Δ|, JS
▸ Limites                         — one domain, 14 tasks, small n, LLM judge, demo data, ethics
Télécharger les traces anonymisées (JSONL)
```

- Model ids shown with readable labels from `configs/models.yaml` (`label`), id in monospace in tables.
- Demo-data warning kept, worded as « Données de démonstration », prominent.

### Figures (Plotly, Python only)

- One shared layout helper: white background, light horizontal grid only, no plot title inside
  the figure (the numbered caption is in Markdown above/below), axis titles in sentence case,
  same font family as the theme, legend below.
- Fixed, muted, colour-blind-safe palette. **Step colours are fixed across all figures**
  (comprehension, selection, argument, none), so the reader learns them once.
- Success bars in one neutral accent colour; values labelled; CI whiskers kept.

## Constraints

- Gradio 6.32 (has `gr.Sidebar`, `gr.themes.GoogleFont`, `gr.I18n`). No CSS, no JS.
- Existing behaviour and tests must keep passing (Participer flow, demo mode, consent warning,
  simulation, results loading).
- Collection mode must be impossible to misconfigure silently: the startup line states the mode.

## Left to the builder (my calls, correct me)

- Exact font pairing and hues within the "sober, single accent" rule.
- Whether the current `CSS` (max width, hidden footer) can be dropped entirely; if the page is too
  wide without it, prefer `gr.Blocks(fill_width=False)` / layout components over CSS.
- The browser-language leak (« Gráfico », « Limpar conversa »): try `gr.I18n` / Blocks options to
  pin French; if standard Gradio cannot pin built-in strings, accept it and note it.
- Résumé wording (drafted from README, for the author to review).

## Tests

- `build_app("complet")` has the 4 tabs; `build_app("collecte")` has only « Participer », and its
  rendered text contains none of: « QR1 », « H1 », « hypoth », « piège », « Résultats ».
- `parse_args` accepts `--mode` and `APP_MODE`; rejects unknown modes.
- Metadata loader: missing values render « À compléter ».
- Figure helper: every figure uses the fixed step palette; no in-figure title.
