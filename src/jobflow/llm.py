"""Two ways to answer an agent: recorded responses (demo) or Claude (live)."""

import json
import os
from typing import Protocol

DEFAULT_MODEL = "claude-opus-5-6"


class AgentError(Exception):
    """An agent could not produce a usable answer."""


class LLM(Protocol):
    def complete(self, agent: str, system: str, user: str, schema: dict, key: str) -> dict: ...


class DemoLLM:
    """Replays recorded answers. It does not reason; it shows how the pipeline behaves."""

    def __init__(self, responses: dict[str, list[dict]]):
        self._responses = responses
        self._seen: dict[str, int] = {}

    def complete(self, agent, system, user, schema, key):
        name = f"{agent}:{key}"
        answers = self._responses.get(name)
        if not answers:
            raise AgentError(f"no recorded demo answer for {name}")
        turn = self._seen.get(name, 0)
        self._seen[name] = turn + 1
        return answers[min(turn, len(answers) - 1)]


class ClaudeLLM:
    def __init__(self, model: str | None = None):
        try:
            import anthropic
        except ImportError as exc:
            raise SystemExit('Live mode needs the SDK: pip install -e ".[live]"') from exc
        self._anthropic = anthropic
        self._client = anthropic.Anthropic()
        self.model = model or os.environ.get("JOBFLOW_MODEL") or DEFAULT_MODEL
        self.usage = {"input_tokens": 0, "output_tokens": 0}

    def complete(self, agent, system, user, schema, key):
        try:
            response = self._client.beta.messages.create(
                model=self.model,
                max_tokens=16000,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={
                    "effort": "medium",
                    "format": {"type": "json_schema", "schema": schema},
                },
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except self._anthropic.APIError as exc:
            raise AgentError(f"{agent}: API error ({type(exc).__name__})") from exc
        self.usage["input_tokens"] += response.usage.input_tokens
        self.usage["output_tokens"] += response.usage.output_tokens
        if response.stop_reason != "end_turn":
            raise AgentError(f"{agent}: stopped with {response.stop_reason}")
        try:
            return json.loads("".join(b.text for b in response.content if b.type == "text"))
        except json.JSONDecodeError as exc:
            raise AgentError(f"{agent}: answer was not JSON") from exc
