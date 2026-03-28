"""Unit tests for backend routing and CLI argument selection."""

from __future__ import annotations

import json
import os
import subprocess
import unittest
from unittest.mock import patch

from clitoapi.bridge import BridgeResult, run_chat_completion, run_claude_print, run_codex_exec


class BridgeTests(unittest.TestCase):
    def test_codex_local_defaults_to_gpt_5_4(self) -> None:
        completed = subprocess.CompletedProcess(
            args=["codex"],
            returncode=0,
            stdout="codex output",
            stderr="",
        )

        with patch.dict(os.environ, {}, clear=True):
            with patch("clitoapi.bridge._run_codex_exec_subprocess", return_value=completed) as mock_run:
                result = run_codex_exec("hello", model="codex-local")

        self.assertEqual(result, "codex output")
        self.assertEqual(mock_run.call_args.args[1], ["-m", "gpt-5.4"])

    def test_codex_prefixed_model_passes_suffix_to_cli(self) -> None:
        completed = subprocess.CompletedProcess(
            args=["codex"],
            returncode=0,
            stdout="codex output",
            stderr="",
        )

        with patch.dict(os.environ, {}, clear=True):
            with patch("clitoapi.bridge._run_codex_exec_subprocess", return_value=completed) as mock_run:
                run_codex_exec("hello", model="codex-gpt-5.4-mini")

        self.assertEqual(mock_run.call_args.args[1], ["-m", "gpt-5.4-mini"])

    def test_claude_local_uses_account_default_model(self) -> None:
        completed = subprocess.CompletedProcess(
            args=["claude"],
            returncode=0,
            stdout=json.dumps({"result": "claude output"}),
            stderr="",
        )

        with patch.dict(os.environ, {}, clear=True):
            with patch("clitoapi.bridge.subprocess.run", return_value=completed) as mock_run:
                result = run_claude_print("hello", model="claude-local")

        self.assertEqual(result, "claude output")
        self.assertEqual(
            mock_run.call_args.args[0],
            ["claude", "-p", "--output-format", "json", "hello"],
        )

    def test_claude_prefixed_model_is_forwarded_to_cli(self) -> None:
        completed = subprocess.CompletedProcess(
            args=["claude"],
            returncode=0,
            stdout=json.dumps({"result": "claude output"}),
            stderr="",
        )

        with patch.dict(os.environ, {}, clear=True):
            with patch("clitoapi.bridge.subprocess.run", return_value=completed) as mock_run:
                run_claude_print("hello", model="claude-sonnet-4-5-20250929")

        self.assertEqual(
            mock_run.call_args.args[0],
            [
                "claude",
                "-p",
                "--output-format",
                "json",
                "--model",
                "claude-sonnet-4-5-20250929",
                "hello",
            ],
        )

    def test_forced_claude_backend_overrides_codex_prefix(self) -> None:
        with patch.dict(os.environ, {"CLITOAPI_BACKEND": "claude"}, clear=False):
            with patch("clitoapi.bridge.run_codex_exec") as mock_codex:
                with patch(
                    "clitoapi.bridge.run_claude_print",
                    return_value="claude forced",
                ) as mock_claude:
                    result = run_chat_completion(
                        model="codex-local",
                        messages=[{"role": "user", "content": "hello"}],
                    )

        self.assertEqual(result, BridgeResult(content="claude forced"))
        mock_claude.assert_called_once()
        mock_codex.assert_not_called()

    def test_forced_codex_backend_overrides_claude_prefix(self) -> None:
        with patch.dict(os.environ, {"CLITOAPI_BACKEND": "codex"}, clear=False):
            with patch(
                "clitoapi.bridge.run_codex_exec",
                return_value="codex forced",
            ) as mock_codex:
                with patch("clitoapi.bridge.run_claude_print") as mock_claude:
                    result = run_chat_completion(
                        model="claude-local",
                        messages=[{"role": "user", "content": "hello"}],
                    )

        self.assertEqual(result, BridgeResult(content="codex forced"))
        mock_codex.assert_called_once()
        mock_claude.assert_not_called()

    def test_balance_model_uses_picked_backend(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with patch(
                "clitoapi.bridge._pick_balance_backend",
                side_effect=["codex", "claude"],
            ):
                with patch("clitoapi.bridge.run_codex_exec", return_value="C") as mock_codex:
                    with patch("clitoapi.bridge.run_claude_print", return_value="L") as mock_claude:
                        r1 = run_chat_completion(
                            model="clitoapi-balance",
                            messages=[{"role": "user", "content": "a"}],
                        )
                        r2 = run_chat_completion(
                            model="clitoapi-balance",
                            messages=[{"role": "user", "content": "b"}],
                        )
        self.assertEqual(r1.content, "C")
        self.assertEqual(r2.content, "L")
        mock_codex.assert_called_once()
        mock_claude.assert_called_once()

    def test_balance_failover_when_primary_errors(self) -> None:
        env = {"CLITOAPI_LB_FAILOVER": "1"}
        with patch.dict(os.environ, env, clear=True):
            with patch("clitoapi.bridge._pick_balance_backend", return_value="codex"):
                with patch(
                    "clitoapi.bridge.run_codex_exec",
                    side_effect=RuntimeError("codex down"),
                ):
                    with patch(
                        "clitoapi.bridge.run_claude_print",
                        return_value="from claude",
                    ) as mock_claude:
                        r = run_chat_completion(
                            model="clitoapi-balance",
                            messages=[{"role": "user", "content": "x"}],
                        )
        self.assertEqual(r.content, "from claude")
        mock_claude.assert_called_once()
