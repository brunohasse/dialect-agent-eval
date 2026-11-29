"""LangGraph episode graph: user node ⇄ agent node ⇄ ToolNode.

The same graph runs an episode whether the user is a person in the browser or
the simulator: with ``user_fn=None`` the user node calls ``interrupt()`` and
waits for the person's message (resume with ``Command(resume=text)``);
otherwise ``user_fn(messages)`` produces the next user message.
"""

from __future__ import annotations

import json
import operator
from collections.abc import Callable
from typing import Annotated, Any, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langgraph.types import interrupt

from agent.prompts import AGENT_GREETING, AGENT_SYSTEM_PROMPT
from env.store import Store
from env.tools import make_langchain_tools
from eval.trace import STOP_TOKEN

UserFn = Callable[[list[AnyMessage]], str]


class EpisodeState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    agent_steps: Annotated[int, operator.add]
    user_turns: Annotated[int, operator.add]
    stop_reason: str | None


def _tool_error(e: Exception) -> str:
    return json.dumps({"erreur": f"Arguments invalides : {e}"}, ensure_ascii=False)


def initial_state() -> EpisodeState:
    return {"messages": [AIMessage(content=AGENT_GREETING)], "agent_steps": 0, "user_turns": 0, "stop_reason": None}


def build_episode_graph(
    agent_model: BaseChatModel,
    store: Store,
    user_fn: UserFn | None = None,
    *,
    system_prompt: str = AGENT_SYSTEM_PROMPT,
    max_agent_steps: int = 30,
    max_user_turns: int = 15,
    checkpointer: Any = None,
):
    tools = make_langchain_tools(store)
    bound = agent_model.bind_tools(tools)

    def user_node(state: EpisodeState) -> dict[str, Any]:
        text = interrupt({"type": "tour_utilisateur"}) if user_fn is None else user_fn(state["messages"])
        text = str(text or "")
        stop = STOP_TOKEN in text
        clean = text.replace(STOP_TOKEN, "").strip()
        update: dict[str, Any] = {"user_turns": 1}
        if clean:
            update["messages"] = [HumanMessage(content=clean)]
        if stop:
            update["stop_reason"] = "utilisateur_stop"
        elif state["user_turns"] + 1 >= max_user_turns:
            update["stop_reason"] = "max_tours_utilisateur"
        return update

    def agent_node(state: EpisodeState) -> dict[str, Any]:
        response = bound.invoke([SystemMessage(content=system_prompt), *state["messages"]])
        update: dict[str, Any] = {"messages": [response], "agent_steps": 1}
        if state["agent_steps"] + 1 >= max_agent_steps and getattr(response, "tool_calls", None):
            update["stop_reason"] = "max_etapes_agent"
        return update

    def after_user(state: EpisodeState) -> str:
        return END if state.get("stop_reason") else "agent"

    def after_agent(state: EpisodeState) -> str:
        if state.get("stop_reason"):
            return END
        last = state["messages"][-1]
        return "tools" if getattr(last, "tool_calls", None) else "user"

    g = StateGraph(EpisodeState)
    g.add_node("user", user_node)
    g.add_node("agent", agent_node)
    g.add_node("tools", ToolNode(tools, handle_tool_errors=_tool_error))
    g.add_edge(START, "user")
    g.add_conditional_edges("user", after_user, ["agent", END])
    g.add_conditional_edges("agent", after_agent, ["tools", "user", END])
    g.add_edge("tools", "agent")
    return g.compile(checkpointer=checkpointer)
