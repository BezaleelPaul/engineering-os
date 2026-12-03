import pytest

from engos.intelligence import ModelRouter, UnconfiguredRouter


class FakeRouter:
    def complete(self, *, system: str, prompt: str, max_tokens: int = 1024) -> str:
        return f"{system[:4]}:{prompt[:4]}"


def test_unconfigured_router_fails_loudly():
    with pytest.raises(RuntimeError, match="no model configured"):
        UnconfiguredRouter().complete(system="s", prompt="p")


def test_router_protocol_is_structural():
    assert isinstance(FakeRouter(), ModelRouter)
    assert not isinstance(object(), ModelRouter)
    assert FakeRouter().complete(system="sys", prompt="prompt") == "sys:prom"
