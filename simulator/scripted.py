"""Scripted user: replays fixed utterances (tests, Gate 1 demo)."""

from __future__ import annotations

from langchain_core.messages import AnyMessage

from eval.trace import STOP_TOKEN


class ScriptedUser:
    def __init__(self, utterances: list[str]):
        self.utterances = list(utterances)
        self.i = 0

    def __call__(self, messages: list[AnyMessage]) -> str:
        if self.i >= len(self.utterances):
            return STOP_TOKEN
        u = self.utterances[self.i]
        self.i += 1
        return u
