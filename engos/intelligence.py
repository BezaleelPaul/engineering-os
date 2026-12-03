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
