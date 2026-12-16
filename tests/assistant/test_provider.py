"""SCRUM-26 provider client tests over a mock transport. Nothing reaches the network."""
import json
import os
import time
import unittest
from unittest.mock import patch

import httpx2

from emergency_health_access.assistant.provider import (
    DEFAULT_MODELS, OpenRouterProvider, ProviderConfig, ProviderError,
)

KEY = "sk-or-test-secret"


def provider(handler, **settings):
    return OpenRouterProvider(ProviderConfig(KEY, **settings), transport=httpx2.MockTransport(handler))


def reply(message, **choice):
    return httpx2.Response(200, json={"model": "m:free", "choices": [{"message": message, **choice}]})


class ProviderTests(unittest.TestCase):
    def assertFails(self, code, handler, **settings):
        with self.assertRaises(ProviderError) as caught:
            provider(handler, **settings).complete([{"role": "user", "content": "hi"}])
        self.assertEqual(caught.exception.code, code)
        self.assertNotIn(KEY, repr(caught.exception))
        return caught.exception

    def test_request_and_tool_call(self):
        seen = {}

        def handler(request):
            seen.update(json.loads(request.content), auth=request.headers["authorization"])
            return reply({"content": None, "tool_calls": [
                {"id": "1", "type": "function", "function": {"name": "t", "arguments": "{}"}}]})

        tool = {"type": "function", "function": {"name": "t", "parameters": {}}}
        result = provider(handler).complete([{"role": "user", "content": "hi"}], [tool])
        self.assertEqual(result, {"model": "m:free", "content": "",
                                  "tool_calls": [{"name": "t", "arguments": "{}"}]})
        self.assertEqual(seen.pop("auth"), f"Bearer {KEY}")
        self.assertEqual((seen["models"], seen["tools"]), (list(DEFAULT_MODELS), [tool]))
        self.assertNotIn(KEY, json.dumps(seen))

    def test_status_codes_and_errors_inside_http_200(self):
        for status, code in ((401, "PROVIDER_AUTH"), (402, "PROVIDER_LIMIT_REACHED"),
                             (429, "PROVIDER_LIMIT_REACHED"), (503, "PROVIDER_UNAVAILABLE"),
                             (408, "PROVIDER_TIMEOUT"), (400, "PROVIDER_BAD_REQUEST")):
            error = {"error": {"code": status, "message": f"raw text {KEY}"}}
            self.assertFails(code, lambda r: httpx2.Response(status, json=error))
            self.assertFails(code, lambda r: httpx2.Response(200, json=error))

    def test_bad_responses(self):
        for response in (httpx2.Response(200, text="<html>"), httpx2.Response(200, json=[]),
                         httpx2.Response(200, json={"choices": []}),
                         reply({"content": "cut"}, finish_reason="length")):
            self.assertFails("PROVIDER_BAD_RESPONSE", lambda r: response)
        self.assertFails("PROVIDER_UNAVAILABLE", lambda r: reply({"content": ""}, finish_reason="error"))

    def test_timeout_and_connection_failure(self):
        def slow(request):
            raise httpx2.ReadTimeout("slow", request=request)

        def down(request):
            raise httpx2.ConnectError("down", request=request)

        self.assertTrue(self.assertFails("PROVIDER_TIMEOUT", slow).retryable)
        self.assertFails("PROVIDER_UNAVAILABLE", down)

    def test_keep_alive_bytes_do_not_defeat_the_deadline(self):
        def trickle():
            for _ in range(50):
                time.sleep(0.02)
                yield b" "

        self.assertFails("PROVIDER_TIMEOUT", lambda r: httpx2.Response(200, content=trickle()), timeout_s=0.1)

    def test_configuration(self):
        with patch.dict(os.environ, {}, clear=True):
            config = ProviderConfig.load({"OPENROUTER_API_KEY": KEY, "ASK_GIS_MODELS": "a/b:free, openrouter/free"})
            self.assertEqual(config.models, ("a/b:free", "openrouter/free"))
            self.assertNotIn(KEY, repr(config))
            for secrets, code in (({}, "PROVIDER_NOT_CONFIGURED"), (None, "PROVIDER_NOT_CONFIGURED"),
                                  ({"OPENROUTER_API_KEY": KEY, "ASK_GIS_MODELS": "a/b:free,paid/model"},
                                   "PROVIDER_BAD_CONFIG"),
                                  ({"OPENROUTER_API_KEY": KEY, "ASK_GIS_TIMEOUT_SECONDS": "soon"},
                                   "PROVIDER_BAD_CONFIG")):
                with self.assertRaises(ProviderError) as caught:
                    ProviderConfig.load(secrets)
                self.assertEqual(caught.exception.code, code)


if __name__ == "__main__":
    unittest.main()
