"""HTTP-level tests for the ClitoAPI FastAPI app."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from clitoapi.app import create_app
from clitoapi.bridge import BridgeResult


class AppTests(unittest.TestCase):
    def test_models_list_includes_stub_codex_and_claude(self) -> None:
        client = TestClient(create_app())

        response = client.get("/v1/models")

        self.assertEqual(response.status_code, 200)
        ids = {model["id"] for model in response.json()["data"]}
        self.assertEqual(ids, {"stub", "codex-local", "claude-local", "clitoapi-balance"})

    def test_chat_completion_keeps_text_parts_in_stub_response(self) -> None:
        client = TestClient(create_app())

        response = client.post(
            "/v1/chat/completions",
            json={
                "model": "stub",
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "first part"},
                            {"type": "text", "text": "second part"},
                        ],
                    }
                ],
            },
        )

        self.assertEqual(response.status_code, 200)
        content = response.json()["choices"][0]["message"]["content"]
        self.assertIn("first part\nsecond part", content)

    def test_auth_failures_use_openai_error_shape(self) -> None:
        client = TestClient(create_app(api_key="secret"))

        response = client.get("/v1/models")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            response.json(),
            {
                "error": {
                    "message": "invalid API key",
                    "type": "authentication_error",
                    "param": None,
                    "code": None,
                }
            },
        )

    def test_stream_errors_use_openai_error_shape(self) -> None:
        client = TestClient(create_app())

        response = client.post(
            "/v1/chat/completions",
            json={
                "model": "stub",
                "messages": [{"role": "user", "content": "hello"}],
                "stream": True,
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["type"], "invalid_request_error")
        self.assertIn("stream=true not yet supported", response.json()["error"]["message"])

    def test_runtime_failures_map_to_server_error_shape(self) -> None:
        client = TestClient(create_app())

        with patch("clitoapi.app.run_chat_completion", side_effect=RuntimeError("bridge failed")):
            response = client.post(
                "/v1/chat/completions",
                json={
                    "model": "codex-local",
                    "messages": [{"role": "user", "content": "hello"}],
                },
            )

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()["error"]["type"], "server_error")
        self.assertEqual(response.json()["error"]["message"], "bridge failed")

    def test_success_response_uses_bridge_result_content(self) -> None:
        client = TestClient(create_app())

        with patch(
            "clitoapi.app.run_chat_completion",
            return_value=BridgeResult(content="hello from bridge"),
        ):
            response = client.post(
                "/v1/chat/completions",
                json={
                    "model": "codex-local",
                    "messages": [{"role": "user", "content": "hello"}],
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["choices"][0]["message"]["content"],
            "hello from bridge",
        )
