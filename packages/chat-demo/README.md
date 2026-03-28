# ClitoAPI chat demo

Small **React + Vite** UI to exercise `POST /v1/chat/completions` against a running ClitoAPI server.

## Run

1. Start the gateway (from `packages/python`):

   ```bash
   clitoapi serve --port 8765
   ```

2. Install and run this app:

   ```bash
   cd packages/chat-demo
   npm install
   npm run dev
   ```

3. Open the URL Vite prints (usually `http://127.0.0.1:5173`).

Set **API base URL** to `http://127.0.0.1:8765` (default). Use model **stub** first; switch to **codex-local** or **claude-local** when those CLIs are configured.

## Vite proxy

`vite.config.ts` proxies `/v1` and `/health` to `127.0.0.1:8765`, so you can also set base URL to empty or same origin for dev-only experiments. The UI defaults to calling the full base URL so it still works with `npm run preview` or when you change ports.

The Python app enables **CORS** (`allow_origins: *`) so the browser can call `http://127.0.0.1:8765` directly from the Vite dev server.
