"""Tests for router-assisted planning and the Ollama client payload."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from engos import intelligence, plan


class RouterSelectionTests:
    def test_router_json_choice_used(self, env):
        router = intelligence.ScriptedRouter('["cs.algorithms"]')
        body = plan.build(env["conn"], env["taxonomy"], "algorithm selection", router=router)
        self.assertEqual(body["matched"], ["cs.algorithms"])
        self.assertEqual(body["matched_by"], "router")
        self.assertIn("cs.algorithms", router.calls[0][1])

    def test_bare_id_response_is_accepted(self, env):
        router = intelligence.ScriptedRouter("cs.algorithms")
        body = plan.build(env["conn"], env["taxonomy"], "algorithm selection", router=router)
        self.assertEqual(body["matched"], ["cs.algorithms"])
        self.assertEqual(body["matched_by"], "router")

    def test_unknown_id_falls_back_to_keywords(self, env):
        router = intelligence.ScriptedRouter('["not.a.subdomain"]')
        body = plan.build(env["conn"], env["taxonomy"], "algorithm selection", router=router)
        self.assertEqual(body["matched_by"], "keyword")
        self.assertEqual(body["matched"], ["cs.algorithms"])

    def test_router_failure_falls_back(self, env):
        class Broken:
            def complete(self, **kwargs):
                raise RuntimeError("model down")

        body = plan.build(env["conn"], env["taxonomy"], "algorithm selection", router=Broken())
        self.assertEqual(body["matched_by"], "keyword")
        self.assertTrue(body["tasks"])

    def test_malformed_json_falls_back(self, env):
        router = intelligence.ScriptedRouter("I think it is maybe algorithms?")
        body = plan.build(env["conn"], env["taxonomy"], "algorithm selection", router=router)
        self.assertEqual(body["matched_by"], "keyword")

    def test_candidates_are_bounded(self, env):
        router = intelligence.ScriptedRouter('["cs.algorithms"]')
        plan.build(env["conn"], env["taxonomy"], "algorithm selection", router=router)
        prompt = router.calls[0][1]
        self.assertLessEqual(prompt.count("\n- "), 12)


class OllamaPayloadTests(unittest.TestCase):
    def test_request_payload_and_parsing(self):
        captured = {}

        class FakeResponse:
            def __init__(self, payload):
                self.payload = payload

            def read(self):
                return json.dumps(self.payload).encode()

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        def fake_urlopen(request, timeout):
            captured["url"] = request.full_url
            captured["data"] = json.loads(request.data.decode())
            captured["timeout"] = timeout
            return FakeResponse({"message": {"content": "answer"}})

        with patch("urllib.request.urlopen", fake_urlopen):
            router = intelligence.OllamaRouter(model="test-model", timeout=7)
            text = router.complete(system="sys", prompt="prompt", max_tokens=50)

        self.assertEqual(text, "answer")
        self.assertTrue(captured["url"].endswith("/api/chat"))
        self.assertEqual(captured["data"]["model"], "test-model")
        self.assertFalse(captured["data"]["stream"])
        self.assertEqual(captured["data"]["options"]["temperature"], 0)
        self.assertEqual(captured["data"]["options"]["num_predict"], 50)
        self.assertEqual(captured["data"]["messages"][0]["role"], "system")
        self.assertEqual(captured["timeout"], 7)


if __name__ == "__main__":
    unittest.main()
