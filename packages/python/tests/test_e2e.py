"""
End-to-end tests: HTTP → FastAPI → bridge (stub or mocked CLIs).

Run from packages/python:

    pip install -e ".[dev]"
    pytest tests/test_e2e.py -v
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from clitoapi.app import create_app


class E2EThroughASGITransportTests(unittest.TestCase):
    """Exercise the ASGI stack via httpx AsyncClient (sync Client does not support ASGITransport)."""

    def test_stub_chat_via_httpx_asgi_transport(self) -> None:
        async def _call() -> httpx.Response:
            transport = httpx.ASGITransport(app=create_app())
            async with httpx.AsyncClient(transport=transport, base_url="http://clitoapi") as client:
                return await client.post(
                    "/v1/chat/completions",
                    json={
                        "model": "stub",
                        "messages": [{"role": "user", "content": "e2e"}],
                    },
                )

        r = asyncio.run(_call())
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["object"], "chat.completion")
        self.assertTrue(data["choices"][0]["message"]["content"].startswith("[clitoapi stub]"))
        self.assertIn("e2e", data["choices"][0]["message"]["content"])


class E2EFullJourneyTests(unittest.TestCase):
    """Single-file journey: discovery endpoints + completions (mocked backends)."""

    def setUp(self) -> None:
        self.client = TestClient(create_app())

    def test_discovery_endpoints(self) -> None:
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["service"], "clitoapi")

        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")

        r = self.client.get("/v1/models")
        self.assertEqual(r.status_code, 200)
        ids = {m["id"] for m in r.json()["data"]}
        self.assertEqual(ids, {"stub", "codex-local", "claude-local", "clitoapi-balance"})

    def test_stub_completion_openai_shape(self) -> None:
        r = self.client.post(
            "/v1/chat/completions",
            json={
                "model": "stub",
                "messages": [{"role": "user", "content": "hello e2e"}],
            },
        )
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["model"], "stub")
        self.assertIn("id", body)
        self.assertEqual(body["choices"][0]["finish_reason"], "stop")
        self.assertEqual(body["choices"][0]["message"]["role"], "assistant")
        self.assertIn("usage", body)

    def test_codex_completion_mocked_subprocess(self) -> None:
        done = subprocess.CompletedProcess(
            args=["codex", "exec"],
            returncode=0,
            stdout="mocked codex reply\n",
            stderr="",
        )
        with patch("clitoapi.bridge._run_codex_exec_subprocess", return_value=done):
            r = self.client.post(
                "/v1/chat/completions",
                json={
                    "model": "codex-local",
                    "messages": [{"role": "user", "content": "ping"}],
                },
            )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["choices"][0]["message"]["content"], "mocked codex reply")

    def test_claude_completion_mocked_subprocess(self) -> None:
        payload = json.dumps({"result": "mocked claude reply"})
        done = subprocess.CompletedProcess(
            args=["claude", "-p"],
            returncode=0,
            stdout=payload,
            stderr="",
        )
        with patch("clitoapi.bridge.subprocess.run", return_value=done):
            r = self.client.post(
                "/v1/chat/completions",
                json={
                    "model": "claude-local",
                    "messages": [{"role": "user", "content": "ping"}],
                },
            )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["choices"][0]["message"]["content"], "mocked claude reply")

    def test_api_key_end_to_end(self) -> None:
        c = TestClient(create_app(api_key="k9"))
        self.assertEqual(c.get("/v1/models").status_code, 401)
        r = c.get("/v1/models", headers={"Authorization": "Bearer k9"})
        self.assertEqual(r.status_code, 200)

        r = c.post(
            "/v1/chat/completions",
            headers={"Authorization": "Bearer k9"},
            json={"model": "stub", "messages": [{"role": "user", "content": "x"}]},
        )
        self.assertEqual(r.status_code, 200)
