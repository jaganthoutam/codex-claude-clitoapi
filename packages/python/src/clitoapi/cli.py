"""CLI entrypoint: `clitoapi serve`."""

from __future__ import annotations

import argparse
import os

import uvicorn

from clitoapi.app import create_app


def main() -> None:
    p = argparse.ArgumentParser(prog="clitoapi", description="ClitoAPI gateway")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="Run OpenAI-compatible HTTP server")
    s.add_argument("--host", default=os.environ.get("CLITOAPI_HOST", "127.0.0.1"))
    s.add_argument("--port", type=int, default=int(os.environ.get("CLITOAPI_PORT", "8765")))
    s.add_argument(
        "--api-key",
        default=os.environ.get("CLITOAPI_API_KEY"),
        help="If set, require Authorization: Bearer <key>",
    )
    s.add_argument(
        "--backend",
        choices=["auto", "stub", "codex", "claude", "balance"],
        default=None,
        help="Bridge mode (sets CLITOAPI_BACKEND). Use 'balance' to rotate codex/claude (or model clitoapi-balance).",
    )
    s.add_argument(
        "--codex-model",
        default=None,
        metavar="MODEL",
        help="Codex CLI model override (sets CLITOAPI_CODEX_MODEL). Default is gpt-5.4.",
    )
    s.add_argument(
        "--codex-cwd",
        default=None,
        metavar="DIR",
        help="Working directory for codex exec (sets CLITOAPI_CODEX_CWD); use a real git repo path",
    )
    s.add_argument(
        "--codex-extra-args",
        default=None,
        metavar="STRING",
        help="Extra codex exec flags (shell-quoted), e.g. --skip-git-repo-check. Sets CLITOAPI_CODEX_EXTRA_ARGS.",
    )
    s.add_argument(
        "--codex-skip-git-repo-check",
        action="store_true",
        help="Set CLITOAPI_CODEX_SKIP_GIT_REPO_CHECK=1 (fixes 'Not inside a trusted directory')",
    )
    s.add_argument(
        "--claude-model",
        default=None,
        metavar="MODEL",
        help="Claude model override (sets CLITOAPI_CLAUDE_MODEL). By default Claude uses whatever model your account chooses.",
    )
    s.add_argument(
        "--claude-cwd",
        default=None,
        metavar="DIR",
        help="Working directory for claude (sets CLITOAPI_CLAUDE_CWD); use a real repo path if needed",
    )
    s.add_argument(
        "--claude-extra-args",
        default=None,
        metavar="STRING",
        help="Extra claude flags (shell-quoted). Sets CLITOAPI_CLAUDE_EXTRA_ARGS.",
    )
    args = p.parse_args()
    if args.cmd == "serve":
        if args.backend is not None:
            os.environ["CLITOAPI_BACKEND"] = args.backend
        if args.codex_model is not None:
            os.environ["CLITOAPI_CODEX_MODEL"] = args.codex_model
        if args.codex_cwd is not None:
            os.environ["CLITOAPI_CODEX_CWD"] = args.codex_cwd
        if args.codex_extra_args is not None:
            os.environ["CLITOAPI_CODEX_EXTRA_ARGS"] = args.codex_extra_args
        if args.codex_skip_git_repo_check:
            os.environ["CLITOAPI_CODEX_SKIP_GIT_REPO_CHECK"] = "1"
        if args.claude_model is not None:
            os.environ["CLITOAPI_CLAUDE_MODEL"] = args.claude_model
        if args.claude_cwd is not None:
            os.environ["CLITOAPI_CLAUDE_CWD"] = args.claude_cwd
        if args.claude_extra_args is not None:
            os.environ["CLITOAPI_CLAUDE_EXTRA_ARGS"] = args.claude_extra_args
        app = create_app(api_key=args.api_key)
        uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
