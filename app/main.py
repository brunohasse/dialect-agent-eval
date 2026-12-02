"""Gradio app (French UI): Participer · Simuler · Résultats.

Run locally:  uv run python app.py
"""

from __future__ import annotations

import argparse
import os
import random
import threading
import time
import uuid
from collections import deque
from pathlib import Path
from typing import Any

import gradio as gr
from dotenv import load_dotenv
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

import configs
from agent.graph import build_episode_graph, initial_state
from agent.models import MissingAPIKey, make_chat_model
from app import presentation, results_view
from app.render import STEP_LEGEND, events_to_chat, summary_markdown
from app import content, storage
from app.style import THEME
from env.store import Store
from eval.judge import RuleJudge
from eval.steps import label_tool_calls
from eval.trace import STOP_TOKEN, messages_to_events, tool_calls_from_events
from runner.episode import EpisodeMeta, finalize_episode
from runner.factory import calibration_set, make_simulated_user
from runner.golden import load_golden, scripted_agent
from simulator.scripted import ScriptedUser
from tasks.schema import load_tasks

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

TASKS = load_tasks()
MODELS = configs.models()
LIMITS = configs.limits()
REFERENCE = MODELS["reference_agent"]
DEMO_MODEL = "démo hors ligne (scriptée)"
GOLDEN_BY_TASK: dict[str, dict] = {}
for _g in load_golden():
    GOLDEN_BY_TASK.setdefault(_g["task"], _g)
# Participer demo (no API key): tasks whose golden scenario is in Québécois, so the scripted agent fits the card.
DEMO_TASKS = sorted(t for t, g in GOLDEN_BY_TASK.items() if g.get("variante", "qc") == "qc")
DEMO_AGENT = "scripted (démo participer)"
CONSENT_VERSION = "consent-v2"  # v2: formal notice (rights, contact), Dec. 2026
MODES = ("complet", "collecte")
JUDGE = RuleJudge()


def has_key() -> bool:
    return bool(os.environ.get("OPENROUTER_API_KEY"))


# ---------------------------------------------------------------- rate limiting
_global_runs: deque[float] = deque()
_lock = threading.Lock()


def _take_global_slot() -> bool:
    now = time.time()
    with _lock:
        while _global_runs and now - _global_runs[0] > 3600:
            _global_runs.popleft()
        if len(_global_runs) >= LIMITS["app"]["runs_per_hour_global"]:
            return False
        _global_runs.append(now)
        return True


# ===================================================================== Participer
def _card(task_id: str) -> str:
    t = TASKS[task_id]
    c = t.client
    return (
        f"### Votre mise en situation\n{t.render_card()}\n\n"
        f"**Vos informations (fictives)** — nom : {c.nom_complet} · courriel : {c.courriel} · "
        f"code postal : {c.code_postal}\n\n"
        "Quand c'est réglé (ou impossible), cliquez sur **Terminer la conversation**."
    )


DEMO_BANNER = (
    "> **Mode démonstration hors ligne** (clé API absente). L'agent suit un script fixe et ne réagit pas "
    "vraiment à vos messages. La conversation n'est pas une donnée de recherche et reste sur cet ordinateur.\n\n"
)


def _new_human_session(participant_id: str, done_tasks: list[str], demo: bool = False) -> dict[str, Any]:
    pool = DEMO_TASKS if demo else list(TASKS)
    remaining = [t for t in pool if t not in done_tasks] or pool
    task_id = random.choice(remaining)
    store = Store()
    if demo:
        agent = scripted_agent(GOLDEN_BY_TASK[task_id]["agent"])
    else:
        agent = make_chat_model(REFERENCE, temperature=LIMITS["episode"]["agent_temperature"])
    graph = build_episode_graph(
        agent, store, user_fn=None, checkpointer=InMemorySaver(),
        max_agent_steps=LIMITS["episode"]["max_agent_steps"], max_user_turns=LIMITS["app"]["human_max_turns"],
    )
    cfg = {"configurable": {"thread_id": uuid.uuid4().hex}, "recursion_limit": 400}
    out = graph.invoke(initial_state(), cfg)
    return {"participant_id": participant_id, "task_id": task_id, "graph": graph, "cfg": cfg, "store": store,
            "messages": out["messages"], "started": time.time(), "result": None, "done_tasks": done_tasks,
            "demo": demo}


TEST_BANNER = (
    "> **Mode test.** Cette conversation sert à essayer l'application avec le vrai agent ; elle n'est pas "
    "enregistrée comme donnée de recherche.\n\n"
)
_START_OUTPUTS = 9  # h_sess, consent_box, chat_box, card, h_chat, next_btn, h_outcome, task_col, saved_md


def is_research_data(s: dict) -> bool:
    """Only real participants in collection mode produce research data. Demo runs (scripted agent) and
    complet-mode tries (supervisor, committee, team) are saved apart and never uploaded."""
    return not s.get("demo", False) and s.get("mode", "collecte") == "collecte"


def start_participation(consent: bool, sess: dict | None, mode: str = "collecte"):
    if not consent:
        # gr.Error would cover the consent box (an output) with an error overlay and lock the page.
        gr.Warning("Veuillez cocher la case de consentement pour continuer.")
        return (gr.skip(),) * _START_OUTPUTS
    demo = not has_key()
    pid = (sess or {}).get("participant_id") or "p-" + uuid.uuid4().hex[:10]
    done = (sess or {}).get("done_tasks", [])
    s = _new_human_session(pid, done, demo=demo)
    s["mode"] = mode
    chat = events_to_chat(messages_to_events(s["messages"]), show_tools=False, show_labels=False)
    banner = DEMO_BANNER if demo else ("" if is_research_data(s) else TEST_BANNER)
    card = banner + _card(s["task_id"])
    return (s, gr.update(visible=False), gr.update(visible=True), card, chat,
            gr.update(visible=False), "", gr.update(visible=True), "")


def send_human(text: str, s: dict | None):
    if not s or s.get("result"):
        return s, gr.skip(), ""
    text = (text or "").strip()
    if not text:
        return s, gr.skip(), ""
    if not s["graph"].get_state(s["cfg"]).next:  # episode already over (limits reached)
        gr.Info("La conversation est terminée : cliquez sur « Terminer la conversation ».")
        return s, gr.skip(), ""
    out = s["graph"].invoke(Command(resume=text.replace(STOP_TOKEN, "")), s["cfg"])
    s["messages"] = out["messages"]
    chat = events_to_chat(messages_to_events(s["messages"]), show_tools=False, show_labels=False)
    if out.get("stop_reason"):
        gr.Info("Limite de la conversation atteinte : cliquez sur « Terminer la conversation ».")
    return s, chat, ""


def finish_human(s: dict | None):
    if not s:
        return s, gr.skip(), gr.skip(), gr.skip()
    if not s.get("result"):
        state = s["graph"].get_state(s["cfg"]).values
        if state.get("stop_reason") is None:
            out = s["graph"].invoke(Command(resume=STOP_TOKEN), s["cfg"])
            state = out
        demo = s.get("demo", False)
        meta = EpisodeMeta(task_id=s["task_id"], variante="qc", agent_model=DEMO_AGENT if demo else REFERENCE,
                           simulateur="human",
                           extra={"participant_id": s["participant_id"], "consentement": CONSENT_VERSION,
                                  "demo": demo, "mode": s.get("mode", "collecte")})
        s["result"] = finalize_episode(TASKS[s["task_id"]], meta, state["messages"], s["store"],
                                       state.get("stop_reason"), JUDGE, s["started"])
    ok = s["result"].summary["succes"]
    msg = "**Tâche complétée.** Merci !" if ok else "**La tâche n'a pas été complétée.** Merci quand même !"
    # The rating takes the task card's place: the left column keeps its height, no page scroll.
    return s, msg, gr.update(visible=True), gr.update(visible=False)


def rate_and_save(rating: int | None, s: dict | None):
    if not s or not s.get("result"):
        raise gr.Error("Aucune conversation à enregistrer.")
    res = s["result"]
    res.summary["note_comprehension"] = rating
    demo = s.get("demo", False)
    where = storage.save_human_episode(res) if is_research_data(s) else storage.save_demo_episode(res)
    s["done_tasks"] = [*s["done_tasks"], s["task_id"]]
    s["result_saved"] = where
    n = len(s["done_tasks"])
    if demo:
        saved = f"Conversation de démo enregistrée localement ({where.removeprefix('local:')})"
    elif not is_research_data(s):
        saved = "Conversation de test enregistrée à part (pas une donnée de recherche)"
    else:
        saved = "Conversation enregistrée"
    return (s, gr.update(visible=False),
            f"{saved} ({n} tâche{'s' if n > 1 else ''} faite{'s' if n > 1 else ''}). "
            "Vous pouvez faire une autre tâche ci-dessous.", gr.update(visible=True))


# ======================================================================= Simuler
def run_simulation(task_label: str, model_id: str, variant: str, sim_variant: str, runs: int):
    task_id = task_label.split(" — ")[0]
    task = TASKS[task_id]
    demo = model_id == DEMO_MODEL
    if not demo:
        if not has_key():
            raise gr.Error("Clé API absente : choisissez « démo hors ligne ».")
        if runs >= LIMITS["app"]["runs_per_visitor"]:
            raise gr.Error(f"Limite de {LIMITS['app']['runs_per_visitor']} simulations par visiteur atteinte.")
        if not _take_global_slot():
            raise gr.Error("Limite horaire globale atteinte. Réessayez plus tard.")
        runs += 1
    seed = random.randrange(10**6)
    store = Store()
    if demo:
        g = GOLDEN_BY_TASK.get(task_id)
        if g is None:
            raise gr.Error("Pas de scénario de démo pour cette tâche. Tâches disponibles : "
                           + ", ".join(sorted(GOLDEN_BY_TASK)))
        agent, user = scripted_agent(g["agent"]), ScriptedUser(g["utilisateur"])
        sim_meta = {"simulateur_model": None, "persona": None, "exemples_calibration": [], "prompt_versions": {}}
        sim_name, variant = "scripted", g.get("variante", "qc")
    else:
        calib, _ = calibration_set()
        try:
            user, sim_meta = make_simulated_user(task, variant, sim_variant, seed, calib)
            agent = make_chat_model(model_id, temperature=0.0, seed=seed)
        except MissingAPIKey as e:
            raise gr.Error(str(e)) from e
        sim_name = sim_variant
    graph = build_episode_graph(agent, store, user, max_agent_steps=LIMITS["episode"]["max_agent_steps"],
                                max_user_turns=LIMITS["episode"]["max_user_turns"])
    started = time.time()
    info = (f"**{task.titre}** · variante **{variant}** · agent `{'scripté' if demo else model_id}` · "
            f"simulateur **{sim_name}**" + (f" · persona {sim_meta['persona']['region']}" if sim_meta.get("persona") else ""))
    final = None
    for state in graph.stream(initial_state(), {"recursion_limit": 400}, stream_mode="values"):
        final = state
        events = messages_to_events(state["messages"])
        labels, _ = label_tool_calls(tool_calls_from_events(events), task.appels_attendus)
        by_idx = {e["index"]: e for e in events}
        for lab in labels:
            by_idx[lab.index]["label"] = lab.label
            by_idx[lab.index]["raison"] = lab.raison
        for lab in JUDGE.judge(task, events, variant):
            by_idx[lab.index]["label_comprehension"] = lab.label
        yield events_to_chat(events), info + "\n\n_Simulation en cours…_", runs
    meta = EpisodeMeta(task_id=task.id, variante=variant, agent_model="scripted" if demo else model_id,
                       simulateur=sim_name, simulateur_model=sim_meta["simulateur_model"], seed=seed,
                       persona=sim_meta["persona"], prompt_versions=sim_meta["prompt_versions"],
                       exemples_calibration=sim_meta["exemples_calibration"], extra={"source": "app"})
    res = finalize_episode(task, meta, final["messages"], store, final.get("stop_reason"), JUDGE, started)
    yield events_to_chat(res.events), info + "\n\n" + summary_markdown(res.summary), runs


# ======================================================================= layout
def build_participer(meta: dict[str, str], mode: str = "collecte") -> None:
    h_sess = gr.State(None)
    h_mode = gr.State(mode)
    with gr.Column(visible=True) as consent_box:
        with gr.Group():
            gr.Markdown(content.CONSENTEMENT.format(contact=meta["contact"]), padding=True)
        consent = gr.Checkbox(label="J'ai lu l'information ci-dessus et j'accepte de participer.")
        start_btn = gr.Button("Commencer", variant="primary")
    # Task card beside the chat (not above it): the participant rereads the card's details while
    # typing, and the message box stays on screen without scrolling the page.
    with gr.Row(visible=False, equal_height=False) as chat_box:
        with gr.Column(scale=2, min_width=300):
            with gr.Column(elem_id="colonne-tache") as task_col:
                with gr.Group():
                    card = gr.Markdown(padding=True, elem_id="carte-tache")
                h_finish = gr.Button("Terminer la conversation", variant="secondary")
            h_outcome = gr.Markdown()
            with gr.Column(visible=False) as rating_box:
                rating = gr.Radio([1, 2, 3, 4, 5], label="L'agent vous a-t-il bien compris ? (1 = pas du tout, 5 = parfaitement)")
                save_btn = gr.Button("Envoyer ma réponse", variant="primary")
            saved_md = gr.Markdown()
            next_btn = gr.Button("Faire une autre tâche", visible=False)
        with gr.Column(scale=3):
            h_chat = gr.Chatbot(height="62vh", label="Conversation")
            with gr.Row():
                h_text = gr.Textbox(placeholder="Écrivez votre message…", show_label=False, scale=5)
                h_send = gr.Button("Envoyer", scale=1)

    start_outputs = [h_sess, consent_box, chat_box, card, h_chat, next_btn, h_outcome, task_col, saved_md]
    start_btn.click(start_participation, [consent, h_sess, h_mode], start_outputs)
    next_btn.click(start_participation, [consent, h_sess, h_mode], start_outputs)
    h_send.click(send_human, [h_text, h_sess], [h_sess, h_chat, h_text])
    h_text.submit(send_human, [h_text, h_sess], [h_sess, h_chat, h_text])
    h_finish.click(finish_human, [h_sess], [h_sess, h_outcome, rating_box, task_col])
    save_btn.click(rate_and_save, [rating, h_sess], [h_sess, rating_box, saved_md, next_btn])


def build_simuler() -> None:
    task_choices = [f"{t.id} — {t.titre}" for t in TASKS.values()]
    model_choices = [(results_view.model_label(m), m) for m in MODELS["app_agents"]] + [(DEMO_MODEL, DEMO_MODEL)]
    runs = gr.State(0)
    gr.Markdown("## Simulation contrôlée\n\nUn épisode complet entre un agent et le simulateur d'utilisateur, "
                "sur une tâche choisie. Chaque appel d'outil est étiqueté pendant l'épisode.")
    with gr.Row(equal_height=False):
        with gr.Column(scale=1, min_width=280):
            with gr.Group():
                s_task = gr.Dropdown(task_choices, value=task_choices[0], label="Tâche")
                s_model = gr.Dropdown(model_choices, value=model_choices[0][1] if has_key() else DEMO_MODEL,
                                      label="Agent")
                s_var = gr.Radio([("québécois", "qc"), ("français de référence", "ref")], value="qc", label="Variante")
                s_sim = gr.Radio([("générique", "generic"), ("calibré", "calibrated")], value="calibrated",
                                 label="Simulateur")
            s_go = gr.Button("Lancer l'épisode", variant="primary")
            if not has_key():
                gr.Markdown("**Clé API absente.** Seule la démonstration hors ligne (scénarios scriptés) fonctionne.")
        with gr.Column(scale=2):
            s_info = gr.Markdown()
            s_chat = gr.Chatbot(height=520, label="Épisode")
            with gr.Accordion("Légende des étiquettes", open=False):
                gr.Markdown(STEP_LEGEND)
    s_go.click(run_simulation, [s_task, s_model, s_var, s_sim, runs], [s_chat, s_info, runs])


def build_app(mode: str = "complet") -> gr.Blocks:
    """complet: committee view (all tabs). collecte: participants only see « Participer », so they never
    read the hypotheses or results before writing, and cannot start paid simulations."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}, got {mode!r}")
    meta = content.load_meta()
    stats = presentation.project_stats()
    # Built-in Gradio strings (e.g. chart/chat toolbar labels) follow the browser language; standard
    # Gradio offers no option to pin them to French without custom JS, so they are left as is.
    with gr.Blocks(title=meta["titre"]) as demo:
        presentation.build_sidebar(meta, mode, stats)
        if mode == "complet":
            with gr.Tab("Présentation"):
                presentation.build_presentation(meta, stats)
        with gr.Tab("Participer"):
            build_participer(meta, mode)
        if mode == "complet":
            with gr.Tab("Simuler"):
                build_simuler()
            with gr.Tab("Résultats"):
                results_view.build()
    return demo


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Lancer l'application La Boutique (Gradio).")
    p.add_argument("--share", action="store_true",
                   help="create a temporary public link (*.gradio.live, up to 1 week); the computer must stay on")
    p.add_argument("--auth", default=os.environ.get("APP_AUTH"), metavar="USER:PASSWORD",
                   help="protect the app with a login (or set APP_AUTH); recommended with --share")
    p.add_argument("--host", default=os.environ.get("GRADIO_SERVER_NAME", "127.0.0.1"))
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", os.environ.get("GRADIO_SERVER_PORT", 7860))))
    p.add_argument("--mode", choices=MODES, default=None,
                   help="complet (committee: all tabs, default; or set APP_MODE) or collecte (participants: "
                        "Participer only, no hypotheses or results)")
    args = p.parse_args(argv)
    if args.mode is None:
        args.mode = os.environ.get("APP_MODE", "complet")
        if args.mode not in MODES:
            p.error(f"APP_MODE must be one of {', '.join(MODES)} (got {args.mode!r})")
    return args


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    auth = None
    if args.auth:
        user, sep, password = args.auth.partition(":")
        if not sep or not user or not password:
            raise SystemExit("--auth expects USER:PASSWORD")
        auth = (user, password)
    if args.share and not has_key():
        print("Attention : OPENROUTER_API_KEY absente — seule la démo hors ligne fonctionnera.")
    if args.share and auth is None:
        print("Attention : lien public sans mot de passe. Toute personne qui a le lien peut lancer des "
              "simulations payantes. Utilisez --auth USER:PASSWORD pour le protéger.")
    if args.mode == "collecte" and content.load_meta()["contact"] == content.MISSING:
        print("ATTENTION : aucun contact dans configs/app.yaml. Les participants verront « Contact : À compléter » "
              "dans l'avis de consentement. Renseignez le contact avant de partager le lien.")
    print("Mode : complet (présentation, participation, simulation, résultats)" if args.mode == "complet"
          else "Mode : collecte (participants : onglet « Participer » seulement)")
    build_app(args.mode).queue(default_concurrency_limit=4).launch(
        theme=THEME, footer_links=[], share=args.share, auth=auth, server_name=args.host, server_port=args.port,
        auth_message="Entrez l'identifiant et le mot de passe reçus avec le lien." if auth else None,
    )


if __name__ == "__main__":
    main()
