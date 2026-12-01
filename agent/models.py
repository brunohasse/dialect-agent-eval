"""Model factory.

* OpenRouter ids (``openai/gpt-4.1-mini``) → ``init_chat_model`` with the
  OpenRouter OpenAI-compatible endpoint (one key, many vendors).
* LangChain provider specs (``openai:gpt-4.1-mini``) → ``init_chat_model`` as is.
* :class:`ScriptedChatModel` → offline, deterministic responses (tests, demos).
"""

from __future__ import annotations

import os
import threading
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


class MissingAPIKey(RuntimeError):
    pass


def model_family(model_id: str) -> str:
    """'openai/gpt-4.1-mini' → 'openai'; 'openai:gpt-4.1' → 'openai'."""
    for sep in ("/", ":"):
        if sep in model_id:
            return model_id.split(sep, 1)[0].lower()
    return model_id.lower()


_RATE_LIMITERS: dict[str, Any] = {}
_RATE_LIMITERS_LOCK = threading.Lock()


def _rate_limiter(model_id: str) -> Any:
    """One limiter per model id, shared by every instance and thread (OpenRouter limits per model)."""
    from langchain_core.rate_limiters import InMemoryRateLimiter

    import configs

    rpm = configs.limits()["openrouter"]["requests_per_minute_per_model"]
    with _RATE_LIMITERS_LOCK:
        if model_id not in _RATE_LIMITERS:
            _RATE_LIMITERS[model_id] = InMemoryRateLimiter(
                requests_per_second=rpm / 60, check_every_n_seconds=0.1, max_bucket_size=1
            )
        return _RATE_LIMITERS[model_id]


def make_chat_model(model_id: str, temperature: float = 0.0, seed: int | None = None, **kwargs: Any) -> BaseChatModel:
    from langchain.chat_models import init_chat_model

    if ":" in model_id.split("/", 1)[0]:  # LangChain provider spec
        return init_chat_model(model_id, temperature=temperature, **kwargs)
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        raise MissingAPIKey("OPENROUTER_API_KEY is not set (see .env.example).")
    import configs

    extra: dict[str, Any] = {
        "max_tokens": configs.limits()["episode"]["max_output_tokens"],
        "rate_limiter": _rate_limiter(model_id),
    }
    if seed is not None:
        extra["seed"] = seed
    extra.update(kwargs)
    kwargs = {}
    return init_chat_model(
        model_id,
        model_provider="openai",
        base_url=OPENROUTER_BASE_URL,
        api_key=api_key,
        temperature=temperature,
        max_retries=3,
        timeout=120,
        default_headers={"X-Title": "dialect-agent-eval"},
        **extra,
        **kwargs,
    )


class ScriptedChatModel(BaseChatModel):
    """Returns pre-written messages in order; ignores its input. ``bind_tools`` is a no-op."""

    responses: list[AIMessage]
    fallback: str = "Merci, bonne journée !"
    cursor: list[int] = Field(default_factory=lambda: [0])

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        i = self.cursor[0]
        self.cursor[0] += 1
        msg = self.responses[i].model_copy(deep=True) if i < len(self.responses) else AIMessage(content=self.fallback)
        return ChatResult(generations=[ChatGeneration(message=msg)])

    def bind_tools(self, tools: Any, **kwargs: Any) -> "ScriptedChatModel":  # type: ignore[override]
        return self
