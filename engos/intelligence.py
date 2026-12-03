"""Model boundary.

The substrate never imports a provider SDK. An orchestrator receives a
``ModelRouter`` and uses it for planning or explanation; retrieval, the
competency graph, memory and the execution runtime work with no model at all.

Implementations live outside this package:

    class LiteLLMRouter:
        def complete(self, *, system, prompt, max_tokens=1024):
            ...  # litellm.completion(...)

    class OllamaRouter:
        def complete(self, *, system, prompt, max_tokens=1024):
            ...  # POST http://localhost:11434/api/chat

This keeps the Engineering OS model-independent and testable without network
access.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class ModelRouter(Protocol):
    def complete(self, *, system: str, prompt: str, max_tokens: int = 1024) -> str:
        """Return the model's text response for a system + user prompt."""
        ...


class UnconfiguredRouter:
    """Default router: fails loudly instead of silently degrading."""

    def complete(self, *, system: str, prompt: str, max_tokens: int = 1024) -> str:
        raise RuntimeError(
            "no model configured: implement engos.intelligence.ModelRouter "
            "(LiteLLM or Ollama) and inject it at the orchestrator boundary"
        )


class OllamaRouter:
    """Local inference through the Ollama HTTP API. No SDK, no cloud.

    The model is discovered from /api/tags when not given. A timeout is always
    applied: a slow model must degrade planning, not hang the orchestrator.
    """

    def __init__(self, model: str | None = None, host: str = "http://localhost:11434",
                 timeout: int = 120):
        self.host = host.rstrip("/")
        self.timeout = timeout
        self.model = model or self._discover()

    def _discover(self) -> str:
        import json
        import urllib.request

        with urllib.request.urlopen(f"{self.host}/api/tags", timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        models = [m.get("name") for m in data.get("models", []) if m.get("name")]
        if not models:
            raise RuntimeError("Ollama is running but has no models installed")
        return models[0]

    def complete(self, *, system: str, prompt: str, max_tokens: int = 1024) -> str:
        import json
        import urllib.request

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "options": {"temperature": 0, "num_predict": max_tokens},
        }
        request = urllib.request.Request(
            f"{self.host}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return (data.get("message") or {}).get("content", "")


class ScriptedRouter:
    """Deterministic router for tests and offline evaluation."""

    def __init__(self, responses: list[str] | str):
        self.responses = [responses] if isinstance(responses, str) else list(responses)
        self.calls: list[tuple[str, str]] = []

    def complete(self, *, system: str, prompt: str, max_tokens: int = 1024) -> str:
        self.calls.append((system, prompt))
        if not self.responses:
            return ""
        return self.responses.pop(0)
