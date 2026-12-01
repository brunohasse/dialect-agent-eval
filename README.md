# dialect-agent-eval

> **Prototype exploratoire pour discussion — exploratory prototype for discussion.**
> Ce n'est pas un benchmark final. One domain (retail), 14 tasks, small samples:
> results are indicative only.

[Français](#français) · [English](#english)

---

## Français

### Objectif

Mesurer comment **plusieurs agents LLM utilisant des outils** se débrouillent avec une
population précise — des locuteurs du **français québécois** — à l'aide d'un **simulateur
d'utilisateur calibré et validé** sur de vraies conversations humaines.

La boucle :

1. Des locuteurs québécois clavardent avec un agent de référence pour accomplir des tâches (onglet « Participer »).
2. Ces conversations servent d'exemples de style pour calibrer un simulateur.
3. Le simulateur joue contre le même agent ; s'il reproduit les résultats humains, il est jugé valide.
4. Le simulateur validé évalue d'autres LLM, sans nouveaux participants.

Contribution propre au projet : une **instrumentation par étape**. Le simulateur est validé
non seulement sur le taux de succès, mais sur le type d'erreur, l'étape où elle naît
(compréhension, sélection d'outil, arguments) et sa propagation jusqu'au résultat final.

### Démarrage rapide

```bash
uv sync                                  # Python 3.11+
uv run pytest                            # tests (sans clé API)
uv run python run_app.py                 # application Gradio (démo hors ligne sans clé)
uv run python run_app.py --share --auth equipe:mdp   # lien public temporaire
cp .env.example .env                     # puis ajouter OPENROUTER_API_KEY
uv run python -m runner.batch --agents reference --simulator generic --reps 5
uv run python -m runner.summarize        # tableaux précalculés pour l'onglet « Résultats »
```

### Sessions de collecte avec un lien temporaire (gratuit)

Sans hébergement payant, on peut lancer l'application sur son ordinateur et partager un lien
public temporaire (`*.gradio.live`, valide jusqu'à 1 semaine) :

```bash
uv run python run_app.py --mode collecte --share --auth equipe:un-mot-de-passe
```

- `--mode collecte` n'affiche que l'onglet « Participer » : les participants ne voient ni les
  hypothèses ni les résultats, et ne peuvent pas lancer de simulations. Sans cette option
  (`--mode complet`, par défaut), l'application présente le projet, les simulations et les résultats,
  pour l'équipe et le comité.
- Identité du projet (auteur, direction, institution, contact) : `configs/app.yaml`.
- L'ordinateur doit rester allumé (et ne pas se mettre en veille) pendant la session.
- Le lien change à chaque lancement : envoyez-le aux participants avec l'identifiant et le mot de passe.
- `--auth` est fortement recommandé : sans lui, toute personne qui a le lien peut lancer des
  simulations payées avec votre clé OpenRouter.
- Les conversations sont enregistrées dans `results/human/` et, si `HF_TOKEN` et `HF_DATASET_REPO`
  sont définis dans `.env`, dans le dataset privé Hugging Face.

### État actuel

| Élément | État |
| --- | --- |
| Environnement (boutique fictive, 5 outils) | ✅ |
| 14 tâches YAML, variantes québécoise et de référence | ✅ |
| Agent LangGraph (modèle configurable, OpenRouter) | ✅ |
| Évaluateur (succès, étiquettes par étape, juge de compréhension) | ✅ — juge LLM à valider contre des étiquettes manuelles |
| Simulateur générique et calibré | ✅ — calibré sur des **conversations fictives** pour l'instant |
| Application Gradio (3 onglets) | ✅ en local — déploiement sur Hugging Face Spaces à faire |
| Résultats réels | ⏳ — l'onglet « Résultats » affiche des **données de démonstration** scriptées |

> ⚠️ Les conversations de `data/placeholder/conversations.yaml` ont été **écrites à la main
> par l'équipe**. Ce ne sont pas des données de participants. Elles servent uniquement à faire
> tourner le simulateur calibré avant la collecte. À remplacer par les vraies conversations.

Le reste de la documentation est en anglais ci-dessous.

---

## English

### Research questions

- **RQ1 — Fidelity:** can a simulator calibrated on a few human conversations reproduce how Québécois speakers interact with a tool-using agent?
- **RQ2 — Beyond the score:** does fidelity hold for error types and the step where errors originate, not just success rate?
- **RQ3 — Comparison:** with a validated simulator, how do LLMs rank for this population, and where do their errors originate and propagate?

Working hypotheses: **H1** a generic simulator overestimates agent success; **H2** most agent
errors originate in argument filling, not tool selection (cf. Seshadri et al., ACL 2026, for
AAVE); **H3** two simulators can share a success rate yet differ in error profile.

### Architecture

```
Gradio app (Participer · Simuler · Résultats)
        │ human (interrupt/resume)   │ simulator
        ▼                            ▼
LangGraph episode:  user node ⇄ agent node (swappable LLM) ⇄ ToolNode (store tools)
        │ LLM calls via OpenRouter              │ JSONL trace
        ▼                                       ▼
                                   Evaluator: success, step labels, propagation
```

The **same graph** runs a human or a simulated episode: in human mode the user node calls
`interrupt()` and the app resumes it with the participant's message.

| Folder | Content |
| --- | --- |
| `env/` | Store data (`data/store.json`: 6 customers, 39 products, 12 orders) and the 5 tools: `trouver_client`, `consulter_commande`, `modifier_adresse`, `retourner_article`, `echanger_produit`. Deterministic; explicit French errors so the agent can recover. |
| `tasks/` | 14 YAML tasks (τ-bench style) + `schema.py`. Each task holds both variants via `{placeholders}` and `termes_qc` (`qc` / `ref` term, meaning, source, target article, trap articles). |
| `agent/` | Fixed system prompt (`prompts.py`), model factory (`models.py`, OpenRouter or LangChain spec; `ScriptedChatModel` for offline runs), episode graph (`graph.py`). Temperature 0, max 30 agent steps. |
| `simulator/` | Generic / calibrated LLM simulator (`user.py`), prompts (`prompts.py`), human-conversation loading, participant-level split and excerpt selection (`examples.py`), scripted user. |
| `eval/` | Success by final-state diff (`success.py`), step labels (`steps.py`), comprehension judges (`judge.py`), metrics with bootstrap CIs and Jensen–Shannon divergence (`metrics.py`), judge-vs-manual agreement (`judge_agreement.py`). |
| `runner/` | Single episode (`episode.py`), batch CLI (`batch.py`), offline summary for the app (`summarize.py`), golden scenarios (`golden.py`). |
| `app/` | Gradio UI (French). `run_app.py` is the Space entry point. |
| `configs/` | Models (`models.yaml`), limits (`limits.yaml`), personas (`personas.yaml`). |
| `tests/` | 155 tests: tools, task schema and replay, step labels, golden traces, metrics, graph (human interrupt), simulator, configs. |

### Dialect design of the tasks

The catalogue uses reference-French product names; users speak Québécois. Several tasks
contain a **trap**: an order holds both the intended item and the item a France-French reading
would point to.

| Term (QC) | Meaning | Trap (France-French reading) | Task |
| --- | --- | --- | --- |
| mitaines | moufles | fingerless gloves (*mitaines sans doigts*) | t02, t13 |
| bas | chaussettes | tights (*collants*) | t03, t04 |
| espadrilles | running shoes | canvas rope-soled shoes | t07 |
| froc | winter coat (Gaspésie) | trousers (slang) | t10 |
| sécheuse | sèche-linge | the washer in the same order | t09 |
| ça fitte pas / magané / pantoute | size / damaged / not at all | wrong return reason (`motif`) | t04, t09, t08 |

Other terms: tuque, chandail, gougounes, bobettes, carreautée, débarbouillettes, coton ouaté, zipper.
t06 is an impossible request (shipped order) and t14 has two actions (propagation).

### Step labels and metrics

For every tool call (`eval/steps.py`):

- write call that is not expected (or unknown tool) → `selection_error`
- right tool, wrong argument, or call rejected by the tool → `argument_error`
- otherwise → `ok`; an expected write whose tool is never selected → `selection_error` at the end
- the **comprehension judge** adds `comprehension_error` where the agent acted on a misreading.
  `RuleJudge` (offline) flags a write call on a trap article. `LLMJudge` (structured output)
  also catches misreadings that never reach a tool call. **Check it against manual labels
  before trusting it** (`eval/judge_agreement.py`, template in `data/manual_labels_template.csv`).

Per episode: success (normalized final-state diff against the replayed expected calls), first-error
step, propagation (error → wrong final state) or recovery (error → correct final state), number of turns.
Aggregates (`eval/metrics.py`): success rate (bootstrap CI), pass^k, first-error distribution,
propagation rate by step, recovery rate, turns per episode, dialect gap (success ref − success QC),
and for fidelity |Δ success| and Jensen–Shannon divergence between first-error distributions.

### Validation protocol

1. Collect 20–30 human conversations in "Participer" with the reference agent (`configs/models.yaml: reference_agent`).
2. `scripts/pull_human_data.py` downloads them from the private HF dataset into `results/human/`.
3. Split **by participant** (half calibrates, half is held out): `simulator/examples.py`.
4. Run both simulators on the held-out tasks, 5 runs each:
   ```bash
   uv run python -m runner.batch --simulator generic    --conversations results/human/traces --heldout-only --reps 5
   uv run python -m runner.batch --simulator calibrated --conversations results/human/traces --heldout-only --reps 5
   ```
5. `uv run python -m runner.summarize` → fidelity panel (human × generic × calibrated).
6. With the calibrated simulator, compare models: `--agents all --variants qc ref`.

Acceptable fidelity thresholds are an open question.

### Reproducibility

Every trace records seed, agent model id, simulator model id, prompt versions (agent, simulator,
judge), simulator variant, persona and the ids of the calibration excerpts. The store is reset
at the start of every episode. Trace format: one JSONL file per episode, first line `type: meta`,
then one event per user message, agent message and tool call (`index, tour, auteur, texte, outil,
arguments, resultat, label`).

### Models and cost

All models go through **OpenRouter** (one key). Defaults (`configs/models.yaml`, check ids and prices
on openrouter.ai before running): agents GPT-4.1 mini (reference), Mistral Small 3.2, Llama 3.3 70B,
Claude Haiku 4.5. Simulator and judge: Gemini 3.6 Flash (Gemini 2.5 Flash until it left OpenRouter in Dec. 2026), a family different from every agent
(enforced by `tests/test_configs.py`). Set a monthly spend cap on the OpenRouter account. The public
"Simuler" tab only offers cheap models and is limited per visitor and per hour (`configs/limits.yaml`).

### Free option: temporary share link

Gradio and Docker Spaces now require a paid Hugging Face plan; static Spaces stay free.
For collection sessions, run the app on your own computer with a temporary public link
(`*.gradio.live`, valid up to one week, the computer must stay on):

```bash
uv run python run_app.py --mode collecte --share --auth team:a-password   # or APP_MODE / APP_AUTH
```

`--mode collecte` shows participants only the "Participer" tab (no hypotheses, results or paid
simulations). The default `--mode complet` adds a "Présentation" tab, the simulation tab and the
paper-style results, for the team and the committee. Project identity lives in `configs/app.yaml`.

Use `--auth`: without it, anyone with the link can start simulations billed to your OpenRouter key.
Other flags: `--host`, `--port` (also read from `PORT`, for hosts such as Render).

### Deployment (Hugging Face Spaces, paid plan for Gradio)

```bash
HF_TOKEN=... uv run python scripts/deploy_space.py --space <user>/dialect-agent-eval
```
Then add the Space secrets `OPENROUTER_API_KEY`, `HF_TOKEN` and `HF_DATASET_REPO`
(a **private** dataset for the conversations). Keys go only in Space secrets and a local `.env`
(git-ignored).

### Data and licenses

- **Code, tasks, store data:** created for this project, MIT.
- **Québécois terms:** terms marked `source: QFrCoRT` are attested in QFrCoRT
  ([graalul/QFrCoRE_QFrCoRT](https://huggingface.co/datasets/graalul/QFrCoRE_QFrCoRT), arXiv:2510.05026).
  The dataset is **CC BY-NC 4.0**, so it is not copied here: `scripts/fetch_qfrcort.py` downloads it
  to `data/external/` (git-ignored) and checks the tasks' terms against it. Terms marked `manuel`
  (tuque, mitaines, espadrilles, coton ouaté) were chosen by hand.
- **Human conversations:** private HF dataset, random participant id only, no names or emails.
  Published only after review.

### Limits and ethics

- One domain, 14 tasks, small samples. No conclusions should be drawn from demo-scale results.
- Collection here is a prototype test (anonymous, with consent). A collection meant for publication
  would go through a research ethics board.
- The LLM judge can mislabel comprehension. Hand-label a sample and measure agreement first.
- The placeholder conversations and demo results are **not** data. They only exercise the pipeline.
