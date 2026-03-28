# ClitoAPI

**ClitoAPI** is a local **OpenAI-compatible API gateway** with matching **Python** and **Node.js** packages. Run it on your machine where Codex, cloud CLIs, or similar tools are already logged in; point your integrations at `http://127.0.0.1:<port>/v1` instead of OpenAI’s base URL.

- **Product name:** ClitoAPI  
- **Packages:** `clitoapi` on PyPI and npm  

See [docs/NAMING.md](docs/NAMING.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quick start

### Run the server (Python)

Python **3.9+**. From `packages/python`:

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
clitoapi serve --port 8765
```

### React chat demo (browser)

```bash
cd packages/chat-demo
npm install
npm run dev
```

Open the printed URL (e.g. `http://127.0.0.1:5173`), keep **API base URL** as `http://127.0.0.1:8765`, try model **stub** first. See [packages/chat-demo/README.md](packages/chat-demo/README.md).

### Python client

```python
from clitoapi import ClitoAPI

client = ClitoAPI(base_url="http://127.0.0.1:8765")
r = client.chat.completions.create(
    model="stub",
    messages=[{"role": "user", "content": "Hello"}],
)
print(r.choices[0].message.content)
```

### Node client

```bash
cd packages/js
npm install
npm run build
```

```javascript
import { createClitoAPI } from "clitoapi";

const client = createClitoAPI({ baseURL: "http://127.0.0.1:8765" });
const r = await client.chat.completions.create({
  model: "stub",
  messages: [{ role: "user", content: "Hello" }],
});
console.log(r.choices[0].message.content);
```

### Optional server API key

Start the server with `--api-key mysecret` and pass the same value as `api_key` / `apiKey` in the clients (sent as `Authorization: Bearer …`).

### Real Codex CLI (`codex exec`)

With [Codex CLI](https://developers.openai.com/codex/) installed and `codex login` done, use model **`codex-local`** or any name starting with **`codex-`**. The gateway runs **`codex exec -m ...`** and defaults to **`gpt-5.4`** for `codex-local`.

**Important:** `CLITOAPI_*` variables apply to the process that runs **`clitoapi serve`**, not to the terminal where you run `curl`. Either export them **before** starting the server, or use flags on `serve`:

```bash
# Replace with a real path. Note the slash after $HOME (not $HOMEDocuments).
clitoapi serve --port 8765 --codex-cwd "$HOME/Documents/GitHub/your-repo"
```

If Codex says **“Not inside a trusted directory”**, ClitoAPI **retries once** with `--skip-git-repo-check` automatically (disable with `CLITOAPI_CODEX_NO_AUTO_SKIP_GIT=1`). Or trust the repo in Codex, or pass the flag up front:

```bash
clitoapi serve --port 8765 --codex-skip-git-repo-check
clitoapi serve --port 8765 --codex-cwd "$HOME/Documents/GitHub/your-repo" --codex-skip-git-repo-check
```

Force Codex for every model name (still need a valid `codex exec` + cwd):

```bash
clitoapi serve --port 8765 --backend codex --codex-cwd "$HOME/Projects/myrepo"
```

Then from any terminal:

```bash
curl -s http://127.0.0.1:8765/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"codex-local","messages":[{"role":"user","content":"Say hello in one sentence."}]}'
```

Codex CLI versions differ: if a flag errors, pass **no** extra args (the default). You can also set `CLITOAPI_CODEX_EXTRA_ARGS` or use `--codex-extra-args`.

Useful environment variables (read by the **server** process):

| Variable | Purpose |
|----------|---------|
| `CLITOAPI_BACKEND` | `auto` (default), `codex`, `claude`, `stub`, or **`balance`** (rotate Codex/Claude for every non-`stub` model) |

### Load balancing Codex vs Claude

The **Python/Node SDKs** only send `model` and JSON to the gateway; they do not implement balancing themselves. **ClitoAPI** can spread work across **Codex** and **Claude** on the server:

1. **Model `clitoapi-balance`** — each request picks the next backend (`round_robin` by default) or a random one.
2. **`CLITOAPI_BACKEND=balance`** (or `clitoapi serve --backend balance`) — same rotation for **any** model name except `stub`.

| Variable | Purpose |
|----------|---------|
| `CLITOAPI_LB_STRATEGY` | `round_robin` (default) or `random` |
| `CLITOAPI_LB_POOL` | Subset of `codex,claude` (default both) |
| `CLITOAPI_LB_FAILOVER` | `1` / `true` — if the chosen CLI errors, try the other |
| `CLITOAPI_LB_TAG_RESPONSE` | `1` / `true` — prefix reply with `[codex]` or `[claude]` |

Example:

```bash
export CLITOAPI_LB_STRATEGY=random
export CLITOAPI_LB_FAILOVER=1
clitoapi serve --port 8765
# use model "clitoapi-balance" from your SDK or curl
```
| `CLITOAPI_CODEX_BIN` | Path to `codex` if not on `PATH` |
| `CLITOAPI_CODEX_MODEL` | Codex CLI model override (default `gpt-5.4`) |
| `CLITOAPI_CODEX_EXTRA_ARGS` | Extra flags before the prompt (default: none) |
| `CLITOAPI_CODEX_SKIP_GIT_REPO_CHECK` | `1` / `true` → adds `--skip-git-repo-check` (same as `serve --codex-skip-git-repo-check`) |
| `CLITOAPI_CODEX_NO_AUTO_SKIP_GIT` | `1` / `true` → disable automatic retry with `--skip-git-repo-check` when Codex errors |
| `CLITOAPI_CODEX_TIMEOUT` | Seconds (default `600`) |
| `CLITOAPI_CODEX_CWD` | Working directory for `codex exec` |

### Real Claude CLI (`claude -p`)

With Claude Code installed and authenticated, use model **`claude-local`** to let Claude use whatever model your account currently has available. Any name starting with **`claude-`** is passed through as `claude --model ...`.

```bash
clitoapi serve --port 8765 --backend claude
```

```bash
curl -s http://127.0.0.1:8765/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"claude-local","messages":[{"role":"user","content":"Say hello in one sentence."}]}'
```

Useful environment variables for Claude:

| Variable | Purpose |
|----------|---------|
| `CLITOAPI_CLAUDE_BIN` | Path to `claude` if not on `PATH` |
| `CLITOAPI_CLAUDE_MODEL` | Claude model override; otherwise `claude-local` uses the account default |
| `CLITOAPI_CLAUDE_EXTRA_ARGS` | Extra flags before the prompt (default: none) |
| `CLITOAPI_CLAUDE_TIMEOUT` | Seconds (default `600`) |
| `CLITOAPI_CLAUDE_CWD` | Working directory for `claude -p` |

If Codex fails, the API responds with **502** and an error detail string.

## Automated tests (end-to-end)

From `packages/python` with the dev extra installed:

```bash
pip install -e ".[dev]"
pytest tests/ -v
```

`tests/test_e2e.py` covers `/`, `/health`, `/v1/models`, stub chat completions, **mocked** Codex and Claude subprocess paths, API-key auth, and an **httpx + ASGITransport** call (same stack as a real HTTP client, in-process). It does **not** call the real `codex` or `claude` binaries.

## Status

**0.1.0** — OpenAI-compatible routes and SDKs; **stub** for `stub` models; **Codex** via `codex exec -m gpt-5.4` by default for `codex-local`; **Claude** via `claude -p` for `claude-local`; and explicit Codex/Claude routing by model prefix or `CLITOAPI_BACKEND`.

## License

MIT
