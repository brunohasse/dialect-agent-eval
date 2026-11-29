# dialect-agent-eval — Implementation Plan

> Exploratory prototype for discussion. Not a final benchmark.

## 1. Context and goal

Build an end-to-end demo of the following evaluation loop: measure how **several LLM agents perform with one population** (speakers of Québécois French), using a user simulator that is calibrated and validated against real human conversations.

The loop has four steps:

1. Québécois speakers talk to a tool-using agent (reference model) to complete tasks.
2. Those conversations become style examples used to calibrate a user simulator.
3. The simulator runs against the same reference model. If it reproduces the human results, it is considered valid.
4. The validated simulator then evaluates several other LLMs, with no new human participants.

The project's own contribution is **step-level instrumentation**: the simulator is validated not only on success rate, but on the type of error, the step where it originates (comprehension, tool selection, arguments), and whether it propagates to the final outcome.

Target effort: about 4 weeks, part time.

## 2. Research questions and hypotheses

The demo does not answer these questions. It shows that the loop works and that the measurements are feasible.

- **RQ1 — Fidelity:** Can a simulator calibrated on a few human conversations reproduce how Québécois speakers interact with a tool-using agent?
- **RQ2 — Beyond the score:** Does fidelity hold when comparing error types and the step where errors originate, not just success rate?
- **RQ3 — Comparison:** With a validated simulator, how do different LLMs rank for this population, and where do their errors originate and propagate?

Working hypotheses:

- **H1:** A generic simulator (no human examples) overestimates agent success, because it speaks more standard French than real users.
- **H2:** With Québécois speakers, most agent errors originate in argument filling, not tool selection (consistent with Seshadri et al., ACL 2026, for AAVE).
- **H3:** Two simulators can have the same success rate and different error profiles; only the error profile separates a faithful simulator from an unfaithful one.

## 3. Architecture and stack

Everything is Python. The same LangGraph graph runs an episode whether the user is a human in the browser or the simulator.

```
┌──────────────── Gradio app · Hugging Face Spaces ────────────────┐
│   [Participer]            [Simuler]               [Résultats] ◄──┼──┐
└───────┬──────────────────────┬────────────────────────────────────┘  │
        │ human                │ simulator                             │
┌───────▼──────────────────────▼──── Episode · LangGraph ────────┐     │
│   ┌──────────┐      ┌────────────────┐      ┌──────────────┐   │     │
│   │  User    │ ◄──► │  Agent under   │ ◄──► │  Tools +     │   │     │
│   │ (human / │      │  test          │      │  store DB    │   │     │
│   │ simulator)│     │ (swappable LLM)│      │              │   │     │
│   └──────────┘      └────────────────┘      └──────────────┘   │     │
└───────┬───────────────────────────────────────────┬────────────┘     │
        │ LLM calls                                  │ JSONL trace      │
┌───────▼─────────────────┐            ┌─────────────▼────────────┐     │
│ Models via OpenRouter   │            │ Evaluator                │─────┘
│ (one key, many vendors) │            │ success, error step,     │ precomputed
└─────────────────────────┘            │ propagation              │ metrics
                                       └──────────────────────────┘
```

The only difference between the "Participer" and "Simuler" tabs is who occupies the user node. Agent, tools, and evaluator are identical.

| Layer | Technology | Why |
| --- | --- | --- |
| Episode orchestration | LangGraph (`StateGraph`, `ToolNode`, conditional edges) | Standard user × agent simulation pattern |
| Model switching | LangChain `init_chat_model` + OpenRouter | One LLM per config line |
| Simulator | Custom LangGraph node, fixed model from a different family | Calibration with human data is the research point |
| Comprehension judge | LLM with structured output (Pydantic) | Consistent, auditable labels |
| Web UI | Gradio | Ready-made chat, standard in NLP research |
| Hosting | Hugging Face Spaces | Free tier, deploy via `git push`, secrets for keys |
| Human conversations | Private Hugging Face dataset | Next to the app, access-controlled |
| Traces and analysis | JSONL + pandas + Plotly; LangSmith optional | Reproducible and easy to share |

Tooling: Python 3.11+, `uv` for dependencies, `pytest`, MIT license.

## 4. Components

Six parts, each testable in isolation. Task format follows τ-bench (tasks with an expected final state) so researchers recognize and can compare it.

### 4.1 Environment: fictional store

- Domain: customer service for a Québec online store ("La Boutique"). All content in French.
- In-memory store (JSON): customers, orders, products, addresses. Reset at the start of every episode.
- 5 tools: `trouver_client`, `consulter_commande`, `modifier_adresse`, `retourner_article`, `echanger_produit`.
- Each tool validates its arguments and returns an explicit error on invalid values, so the agent can recover.
- Tools must be deterministic and side-effect free outside the episode's store copy.

### 4.2 Tasks

- Start with 12–15 tasks, one YAML file each, with these fields:
    - `id`
    - `instruction`: the user's goal in neutral language (the simulator never sees the solution).
    - `termes_qc`: Québécois expressions to use at the critical point (e.g., the product name), sourced from QFrCoRT.
    - `appels_attendus`: expected sequence of tool calls and arguments.
    - `etat_final`: expected store state at the end.
- Each task has a **reference-French variant** (no Québécois terms) to measure the dialect gap.
- A schema validator runs in tests for every task file.

### 4.3 Agent under test

- LangGraph graph: model node ⇄ `ToolNode`, with a conditional edge.
- Model chosen by config (`init_chat_model` or OpenRouter model id), no code changes.
- Fixed system prompt, identical for all models; temperature 0; max 30 steps.

### 4.4 User simulator

- LLM node receiving: persona (age, region, register), task goal, Québécois terms to use, and 3–5 excerpts from human conversations as style examples.
- Rules: reveal information gradually, like a real customer; never correct the agent using standard French terms; end the conversation with `###STOP###`.
- Two variants to compare: **generic** (no human examples) and **calibrated** (with human examples).
- The simulator model is fixed across all runs and must come from a different model family than every agent under test.

### 4.5 Evaluator

- **Success:** deterministic comparison of the final store state with `etat_final`.
- **Step labels:** compare actual tool calls with `appels_attendus`.
    - Wrong tool → `selection_error`.
    - Right tool, wrong argument → `argument_error`.
    - Matches → `ok`.
- **Comprehension:** an LLM judge (structured output) checks whether the agent correctly interpreted the Québécois term before acting → `comprehension_error` or `ok`. Must be validated against manual labels on a sample before trusting it.

### 4.6 Instrumentation

- Each episode writes a JSONL trace: turn, author, text, tool, arguments, result, step label.
- Per-episode derived fields: step of first error; whether it propagated (wrong final state) or the agent recovered (error mid-episode, correct final state).
- Optional LangSmith tracing for visual inspection.

## 5. Web application

A single **Gradio** app hosted on **Hugging Face Spaces**, UI in French, with three tabs. Anyone can test it in a browser without installing anything. The "Participer" tab is also how human conversations are collected.

### 5.1 Tab "Participer" (human mode)

- Short consent screen first (purpose, what is stored, anonymity).
- Participant gets a task card (e.g., exchange a product) and chats with the reference agent in their own words.
- At the end: show whether the task was completed, and ask one quick rating (did the agent understand you? 1–5).
- Conversations saved without personal data (random participant id only) to a **private** Hugging Face dataset.

### 5.2 Tab "Simuler" (simulation mode)

- Visitor picks a task, an agent model, and a simulator variant (generic or calibrated).
- The conversation streams turn by turn, showing tool calls and each step's label (✓, selection error, argument error, comprehension error).
- Model list limited to 3–4 inexpensive models, with a per-visitor run limit to control cost.

### 5.3 Tab "Résultats"

- Results are **precomputed offline**, not run live: success rate per model, distribution of first-error step, propagation rate.
- Fidelity panel: human vs. generic simulator vs. calibrated simulator, on the reference model.
- Download of anonymized JSONL traces.

## 6. Validation protocol and metrics

The simulator is valid only if it reproduces human behavior on the reference model across all metrics below, not just success rate.

### 6.1 Procedure

1. Collect human conversations in "Participer", all with the same reference model. Demo target: 5–8 participants × 3–4 tasks (20–30 conversations).
2. Split conversations in two halves: one to calibrate the simulator (style examples), one held out for validation only. This prevents the simulator from memorizing the conversations used for comparison.
3. Run the generic and calibrated simulators on the held-out tasks, 5 runs per task.
4. Compare human × generic × calibrated on the metrics below, with bootstrap confidence intervals.
5. Using the calibrated simulator, run the other models (3–4 for the demo) and compare.

### 6.2 Metrics

| Metric | Definition | Purpose |
| --- | --- | --- |
| Success rate | Episodes with correct final state / total | Baseline comparison, as in τ-bench |
| pass^k | Probability of solving the same task in all k runs | Agent consistency |
| First-error step | Distribution over comprehension, selection, argument | Where errors originate |
| Propagation rate | P(wrong final state \| error at step k) | How much an early error contaminates the rest |
| Recovery rate | Episodes with a mid-episode error and a correct final state | Whether the agent asks for clarification or self-corrects |
| Turns per episode | Number of exchanges until the end | Whether the simulator talks like a human |
| Dialect gap | Success on reference variant − success on Québécois variant | Cost of the dialect for each model |

### 6.3 Fidelity criterion

- Absolute difference in success rate, and divergence between first-error-step distributions (e.g., Jensen–Shannon).
- Acceptable thresholds are an open question, to be agreed later.
- With 20–30 conversations, demo results are indicative only. The goal is to show the measurement works, not to draw conclusions.

## 7. Repository structure and data

```text
dialect-agent-eval/
├── README.md            # French + English; states "exploratory prototype"
├── IMPLEMENTATION_PLAN.md
├── configs/             # agent models, simulator, limits
├── env/                 # store data + 5 tools
├── tasks/               # YAML tasks (QC variant + reference variant)
├── agent/               # LangGraph graph for the agent under test
├── simulator/           # generic and calibrated simulator
├── eval/                # step labels, judge, metrics
├── runner/              # batch runs: tasks × models × repetitions
├── app/                 # Gradio app (3 tabs) — deployed to the Space
├── results/             # JSONL traces and precomputed tables
└── tests/               # tools, task schema, evaluator
```

### 7.1 Data

- **Québécois terms:** QFrCoRT and QFrCoRE. Check the license before copying into the repo; if unclear, add a script that downloads from the original source instead.
- **Human conversations:** private Hugging Face dataset, no names or emails, random id only. Publish only after review.
- **Tasks and store data:** created for this project, published in the repo.

### 7.2 Keys and cost

- **OpenRouter** as the model gateway: one key covers GPT, Claude, Mistral, Llama, and others with the same call format. Monthly spend cap set on the account.
- Keys stored as Space secrets and in a local `.env` (never committed; `.env` in `.gitignore`).

## 8. Phases and milestones

Four phases, each ending with a verifiable gate.

### Phase 1 — Core (week 1)

- Repo scaffold, `uv`, `pytest`, license check for QFrCoRT/QFrCoRE, OpenRouter key.
- Store, 5 tools, 12 tasks with schema validation, LangGraph agent.
- Deterministic evaluator (success + step labels) and tests.
- **Gate 1:** one full episode runs end to end and is labeled (scripted user is fine).

### Phase 2 — Simulator and app (week 2)

- Generic simulator; batch runner writing JSONL traces.
- Gradio app with the 3 tabs, deployed to Hugging Face Spaces.
- First results with the generic simulator on 2 models.
- **Gate 2:** app is live with working simulations; link ready to share.

### Phase 3 — Collection and calibration (weeks 3–4)

- 5–8 Québécois participants, 20–30 conversations via "Participer".
- Calibrated simulator using half of the conversations.
- Validation against the held-out half; comprehension judge checked against manual labels.
- **Gate 3:** simulator validated, or the reason it failed documented.

### Phase 4 — Comparison (week 4)

- 3–4 models evaluated with the calibrated simulator.
- "Résultats" tab with precomputed charts.
- Final README and a short summary of findings.

Suggested build order: environment and tools → YAML tasks → agent → evaluator → batch runner → simulator → app → Space deployment.

## 9. Risks, limits, and ethics

| Risk | Effect | Mitigation |
| --- | --- | --- |
| Few Québécois participants | Poorly calibrated simulator, weak validation | Start with hand-written conversations, clearly marked as placeholders in the README |
| Human-subjects data without ethics approval | Data not publishable in a paper | Treat collection as a prototype test, anonymous and with consent; a collection for publication would go through a research ethics board |
| LLM judge mislabels comprehension | Biased step metrics | Hand-label a sample and measure agreement before relying on the judge |
| Simulator and agent from the same model family | Agent "understands" a user who talks like itself | Simulator from a family different from every model under test |
| API cost in "Simuler" | High bill if the link circulates | Cheap models, per-visitor limit, monthly cap on OpenRouter |
| QFrCoRE/QFrCoRT licensing | Problems when publishing | Check first; download script instead of copying |

Accepted limits: one domain (retail), few tasks, small sample. The README must state this up front, with the phrase "exploratory prototype for discussion".

## 10. Conventions for implementation

- No proprietary or employer material (code, prompts, data) in this repository.
- All user-facing text (tasks, store data, app UI) in French; code, comments, and docs in English.
- Every component has unit tests; the evaluator has golden-trace tests (known trace → known labels).
- Runs are reproducible: seed, model id, prompt version, and simulator variant are recorded in every trace.

## 11. Implementation status

| Phase | Status |
| --- | --- |
| 1 — Core | Done. Gate 1 met offline (`tests/test_golden.py::test_gate1_full_episode_trace_is_written`). QFrCoRT/QFrCoRE license checked: CC BY-NC 4.0 → download script, not copied. |
| 2 — Simulator and app | Code done (generic + calibrated simulator, batch runner, 3-tab app). Pending: OpenRouter key, first real runs on 2 models, Space deployment (`scripts/deploy_space.py`). |
| 3 — Collection and calibration | Pipeline ready (participant-level split, judge agreement script). Calibration currently uses hand-written placeholder conversations. |
| 4 — Comparison | Summary + charts ready; "Résultats" shows scripted demo data until real runs exist. |

Deviations from the plan, with reasons:

- **14 tasks** (within 12–15). Some `termes_qc` are hand-picked (`source: manuel`: tuque, mitaines, espadrilles, coton ouaté) because QFrCoRT has no entry for them; the others are attested in QFrCoRT.
- **Success** compares the full final store (normalized for address formatting) with the store obtained by replaying the expected write calls, as in τ-bench. `etat_final` is kept as a readable subset and tests check it agrees with the replay.
- **Calibration split** is by participant rather than by conversation, so a person's style never appears in both halves.
- **Omissions:** an expected write action whose tool is never selected counts as a `selection_error` at the end of the episode.
- **Comprehension:** an offline `RuleJudge` (write call on a "trap" article) complements the `LLMJudge`; both are pluggable.
