"""Bridge chat requests to local CLI or stub backends."""

from __future__ import annotations

import json
import logging
import os
import random
import re
import shlex
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Any, List, Optional

log = logging.getLogger(__name__)

# Allow common OpenAI-compatible model ids, including provider/model and provider:model.
_MODEL_RE = re.compile(r"^[a-zA-Z0-9._:/-]+$")
_SKIP_GIT_REPO_CHECK_FLAG = "--skip-git-repo-check"


def _truthy_env(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


def _codex_exec_extra_args() -> List[str]:
    raw = os.environ.get("CLITOAPI_CODEX_EXTRA_ARGS", "")
    extra = shlex.split(raw) if raw.strip() else []
    if _truthy_env("CLITOAPI_CODEX_SKIP_GIT_REPO_CHECK") and _SKIP_GIT_REPO_CHECK_FLAG not in extra:
        extra = [_SKIP_GIT_REPO_CHECK_FLAG, *extra]
    return extra


def _claude_exec_extra_args() -> List[str]:
    raw = os.environ.get("CLITOAPI_CLAUDE_EXTRA_ARGS", "")
    return shlex.split(raw) if raw.strip() else []


@dataclass
class BridgeResult:
    content: str
    finish_reason: str = "stop"


def validate_model(model: str) -> None:
    if not model or not _MODEL_RE.match(model):
        raise ValueError("invalid model id")


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if not isinstance(content, list):
        return ""

    parts: List[str] = []
    for part in content:
        if not isinstance(part, dict):
            continue
        if part.get("type") != "text":
            continue
        text = part.get("text", "")
        if isinstance(text, str) and text.strip():
            parts.append(text.strip())
    return "\n".join(parts)


def _messages_to_prompt(messages: List[dict[str, Any]]) -> str:
    """Turn chat messages into a single prompt string for `codex exec`."""
    lines: List[str] = []
    for m in messages:
        role = m.get("role", "user")
        text = _content_to_text(m.get("content"))
        if text:
            lines.append(f"{role.upper()}: {text}")
    return "\n\n".join(lines) if lines else ""


def _is_balance_model(model: str) -> bool:
    return model == "clitoapi-balance" or model.startswith("balance-")


def _should_balance(model: str) -> bool:
    """Spread requests across Codex and Claude (server-side; SDKs only send model / env)."""
    if model == "stub":
        return False
    backend = os.environ.get("CLITOAPI_BACKEND", "auto").strip().lower()
    if backend == "balance":
        return True
    return _is_balance_model(model)


_lb_lock = threading.Lock()
_lb_rr = 0


def _lb_pool() -> List[str]:
    raw = os.environ.get("CLITOAPI_LB_POOL", "codex,claude")
    allowed = {"codex", "claude"}
    pool = [x.strip().lower() for x in raw.split(",") if x.strip().lower() in allowed]
    seen = set()
    out: List[str] = []
    for p in pool:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out if out else ["codex", "claude"]


def _pick_balance_backend() -> str:
    pool = _lb_pool()
    strategy = os.environ.get("CLITOAPI_LB_STRATEGY", "round_robin").strip().lower().replace("-", "_")
    if strategy == "random":
        return random.choice(pool)
    global _lb_rr
    with _lb_lock:
        choice = pool[_lb_rr % len(pool)]
        _lb_rr += 1
        return choice


def _run_balanced_completion(prompt: str, *, request_model: str) -> BridgeResult:
    """
    Pick codex and/or claude per CLITOAPI_LB_STRATEGY (round_robin or random).

    Env:
      CLITOAPI_LB_POOL — comma list, subset of codex,claude (default both)
      CLITOAPI_LB_FAILOVER — if 1/true, try the other provider when the first errors
      CLITOAPI_LB_TAG_RESPONSE — if 1/true, prefix assistant text with [codex] or [claude]
    """
    pool = _lb_pool()
    primary = _pick_balance_backend()
    order = [primary]
    for p in pool:
        if p not in order:
            order.append(p)
    if not _truthy_env("CLITOAPI_LB_FAILOVER"):
        order = [primary]

    errs: List[str] = []
    codex_model = "codex-local"
    claude_model = "claude-local"
    if request_model.startswith("codex-") and request_model != "codex-local":
        codex_model = request_model
    if request_model.startswith("claude-") and request_model != "claude-local":
        claude_model = request_model

    for which in order:
        try:
            if which == "codex":
                text = run_codex_exec(prompt, model=codex_model)
            else:
                text = run_claude_print(prompt, model=claude_model)
            prefix = f"[{which}] " if _truthy_env("CLITOAPI_LB_TAG_RESPONSE") else ""
            return BridgeResult(content=prefix + text, finish_reason="stop")
        except (RuntimeError, subprocess.TimeoutExpired, FileNotFoundError, OSError) as e:
            errs.append(f"{which}: {e}")
            log.warning("load balance: %s failed, %s", which, e)
            continue
    raise RuntimeError("load balancing failed: " + "; ".join(errs))


def _should_use_codex(model: str) -> bool:
    """
    When to call `codex exec` (uses your existing `codex login` session).

    CLITOAPI_BACKEND:
      - auto (default): codex for model `codex-local` or names starting with `codex-`
      - codex: always use codex
      - claude/stub/balance: never use codex (balance uses its own path)
    """
    if _should_balance(model):
        return False
    backend = os.environ.get("CLITOAPI_BACKEND", "auto").strip().lower()
    if backend in ("stub", "claude"):
        return False
    if backend == "codex":
        return True
    # auto
    if model == "codex-local" or model.startswith("codex-"):
        return True
    return False


def _should_use_claude(model: str) -> bool:
    """
    When to call `claude -p`.

    CLITOAPI_BACKEND:
      - auto (default): claude for model `claude-local` or names starting with `claude-`
      - claude: always use claude
      - stub/codex/balance: never use claude (balance uses its own path)
    """
    if _should_balance(model):
        return False
    backend = os.environ.get("CLITOAPI_BACKEND", "auto").strip().lower()
    if backend in ("stub", "codex"):
        return False
    if backend == "claude":
        return True
    if model == "claude-local" or model.startswith("claude-"):
        return True
    return False


_TRUSTED_DIR_MSG = "Not inside a trusted directory"


def _codex_cwd() -> Optional[str]:
    raw = (os.environ.get("CLITOAPI_CODEX_CWD") or "").strip()
    if not raw:
        return None
    return os.path.abspath(os.path.expanduser(raw))


def _claude_cwd() -> Optional[str]:
    raw = (os.environ.get("CLITOAPI_CLAUDE_CWD") or "").strip()
    if not raw:
        return None
    return os.path.abspath(os.path.expanduser(raw))


def _codex_cli_model(model: str) -> str:
    override = (os.environ.get("CLITOAPI_CODEX_MODEL") or "").strip()
    if override:
        return override
    if model.startswith("codex-") and model != "codex-local":
        return model[len("codex-") :]
    return "gpt-5.4"


def _claude_cli_model(model: str) -> Optional[str]:
    override = (os.environ.get("CLITOAPI_CLAUDE_MODEL") or "").strip()
    if override:
        return override
    if model.startswith("claude-") and model != "claude-local":
        return model
    return None


def _run_codex_exec_subprocess(
    bin_path: str,
    extra: List[str],
    prompt: str,
    timeout: float,
    cwd: Optional[str],
) -> subprocess.CompletedProcess[str]:
    cmd = [bin_path, "exec", *extra, prompt]
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        cwd=cwd,
    )


def run_codex_exec(
    prompt: str,
    *,
    model: str,
    timeout_s: Optional[float] = None,
) -> str:
    """
    Run `codex exec` — final agent message on stdout (per OpenAI docs).

    Env:
      CLITOAPI_CODEX_BIN — default `codex`
      CLITOAPI_CODEX_MODEL — Codex CLI model override (default `gpt-5.4`)
      CLITOAPI_CODEX_EXTRA_ARGS — extra flags before the prompt, shell-quoted (default: none)
      CLITOAPI_CODEX_SKIP_GIT_REPO_CHECK — if 1/true, prepend --skip-git-repo-check (trusted-dir bypass)
      CLITOAPI_CODEX_TIMEOUT — seconds (default 600)
      CLITOAPI_CODEX_CWD — working directory for codex exec (~ expanded)
    """
    if not prompt.strip():
        raise RuntimeError("empty prompt")

    bin_path = os.environ.get("CLITOAPI_CODEX_BIN", "codex")
    extra = _codex_exec_extra_args()
    timeout = timeout_s if timeout_s is not None else float(os.environ.get("CLITOAPI_CODEX_TIMEOUT", "600"))
    cwd = _codex_cwd()
    cli_model = _codex_cli_model(model)
    if cwd and not os.path.isdir(cwd):
        raise RuntimeError(f"CLITOAPI_CODEX_CWD is not a directory: {cwd}")

    log.info("running codex exec (prompt length=%s, cwd=%s, model=%s)", len(prompt), cwd or "(default)", cli_model)

    proc = _run_codex_exec_subprocess(
        bin_path,
        ["-m", cli_model, *extra],
        prompt,
        timeout,
        cwd,
    )

    if proc.stderr:
        log.debug("codex stderr: %s", proc.stderr[:2000])

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()[:8000]
        if (
            _TRUSTED_DIR_MSG in err
            and _SKIP_GIT_REPO_CHECK_FLAG not in extra
            and not _truthy_env("CLITOAPI_CODEX_NO_AUTO_SKIP_GIT")
        ):
            log.warning("codex rejected cwd; retrying with %s", _SKIP_GIT_REPO_CHECK_FLAG)
            extra_retry = ["-m", cli_model, _SKIP_GIT_REPO_CHECK_FLAG, *extra]
            proc = _run_codex_exec_subprocess(bin_path, extra_retry, prompt, timeout, cwd)
            if proc.stderr:
                log.debug("codex stderr (retry): %s", proc.stderr[:2000])
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()[:8000]
            raise RuntimeError(f"codex exec exited {proc.returncode}: {err}")

    out = (proc.stdout or "").strip()
    if not out:
        raise RuntimeError("codex exec returned no stdout (empty response)")
    return out


def run_claude_print(
    prompt: str,
    *,
    model: str,
    timeout_s: Optional[float] = None,
) -> str:
    """
    Run `claude -p` and return the final response text.

    Env:
      CLITOAPI_CLAUDE_BIN — default `claude`
      CLITOAPI_CLAUDE_MODEL — optional Claude model override
      CLITOAPI_CLAUDE_EXTRA_ARGS — extra flags before the prompt, shell-quoted
      CLITOAPI_CLAUDE_TIMEOUT — seconds (default 600)
      CLITOAPI_CLAUDE_CWD — working directory for claude (~ expanded)
    """
    if not prompt.strip():
        raise RuntimeError("empty prompt")

    bin_path = os.environ.get("CLITOAPI_CLAUDE_BIN", "claude")
    extra = _claude_exec_extra_args()
    timeout = timeout_s if timeout_s is not None else float(os.environ.get("CLITOAPI_CLAUDE_TIMEOUT", "600"))
    cwd = _claude_cwd()
    if cwd and not os.path.isdir(cwd):
        raise RuntimeError(f"CLITOAPI_CLAUDE_CWD is not a directory: {cwd}")

    cmd = [bin_path, "-p", "--output-format", "json", *extra]
    cli_model = _claude_cli_model(model)
    if cli_model:
        cmd.extend(["--model", cli_model])
    cmd.append(prompt)

    log.info("running claude -p (prompt length=%s, cwd=%s, model=%s)", len(prompt), cwd or "(default)", cli_model or "(default)")
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        cwd=cwd,
    )

    if proc.stderr:
        log.debug("claude stderr: %s", proc.stderr[:2000])

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()[:8000]
        raise RuntimeError(f"claude exited {proc.returncode}: {err}")

    raw = (proc.stdout or "").strip()
    if not raw:
        raise RuntimeError("claude returned no stdout (empty response)")

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"claude returned invalid JSON: {raw[:1000]}") from e

    result = data.get("result")
    if not isinstance(result, str) or not result.strip():
        raise RuntimeError(f"claude returned no result text: {raw[:1000]}")
    return result.strip()


def run_chat_completion(
    *,
    model: str,
    messages: List[dict[str, Any]],
    temperature: Optional[float] = None,
) -> BridgeResult:
    """
    Chat completion: stub, or `codex exec` when backend selection says so.

    Set CLITOAPI_BACKEND=codex to force Codex for any model name (e.g. `gpt-4` aliases).
    """
    validate_model(model)
    _ = temperature

    prompt = _messages_to_prompt(messages)

    if _should_balance(model):
        try:
            return _run_balanced_completion(prompt, request_model=model)
        except subprocess.TimeoutExpired as e:
            raise RuntimeError(f"balanced backend timed out after {e.timeout}s") from e

    if _should_use_codex(model):
        try:
            text = run_codex_exec(prompt, model=model)
            return BridgeResult(content=text, finish_reason="stop")
        except subprocess.TimeoutExpired as e:
            raise RuntimeError(f"codex exec timed out after {e.timeout}s") from e
        except FileNotFoundError as e:
            raise RuntimeError(
                "codex executable not found; install Codex CLI and ensure it is on PATH "
                "(or set CLITOAPI_CODEX_BIN)"
            ) from e
    if _should_use_claude(model):
        try:
            text = run_claude_print(prompt, model=model)
            return BridgeResult(content=text, finish_reason="stop")
        except subprocess.TimeoutExpired as e:
            raise RuntimeError(f"claude timed out after {e.timeout}s") from e
        except FileNotFoundError as e:
            raise RuntimeError(
                "claude executable not found; install Claude Code and ensure it is on PATH "
                "(or set CLITOAPI_CLAUDE_BIN)"
            ) from e

    # Stub (model `stub`, or auto when not a codex model)
    user_bits: List[str] = []
    for m in messages:
        if m.get("role") != "user":
            continue
        text = _content_to_text(m.get("content"))
        if text:
            user_bits.append(text)
    last = user_bits[-1] if user_bits else ""
    text = f"[clitoapi stub] model={model}\n\n{last}"
    return BridgeResult(content=text, finish_reason="stop")


def now_unix() -> int:
    return int(time.time())
