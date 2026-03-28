# ClitoAPI architecture

## Purpose

**ClitoAPI** exposes a **local OpenAI-compatible HTTP API** so applications can use the same request/response shapes as OpenAI (`/v1/chat/completions`, `/v1/models`, etc.) while **backend execution** uses locally authenticated CLI sessions (or future direct adapters).

## Diagram

```mermaid
flowchart TB
  subgraph clients [Apps and SDKs]
    Py[Python clitoapi client]
    Node[Node clitoapi client]
    Other[Any OpenAI-compatible client]
  end

  subgraph gateway [ClitoAPI server]
    HTTP[FastAPI / OpenAI routes]
    Auth[Optional API key]
    Bridge[CLI / execution bridge]
  end

  subgraph local [This machine]
    Session[CLI auth / session files]
    CLI[Codex or cloud CLI]
  end

  Py --> HTTP
  Node --> HTTP
  Other --> HTTP
  HTTP --> Auth
  Auth --> Bridge
  Bridge --> Session
  Bridge --> CLI
```

## Components

| Layer | Responsibility |
|-------|----------------|
| **HTTP** | Implements OpenAI-compatible paths and JSON shapes; maps errors to OpenAI-style bodies where practical. |
| **Auth** | Optional `Authorization: Bearer <key>` so only trusted local processes call the gateway. |
| **Bridge** | Turns a chat request into CLI invocation or future HTTP calls; pluggable per “model” prefix. |
| **SDKs** | Thin clients (Python + Node) with `baseURL` + optional API key, mirroring common OpenAI client ergonomics. |

## Security defaults

- Bind to **127.0.0.1** by default.
- Treat the gateway as **local trust**: add TLS and stronger auth only if you expose it beyond localhost.

## Embeddings

`/v1/embeddings` is optional. Enable it only when a real vector backend or CLI subcommand exists; otherwise clients should use chat/completions for the main Codex-style workflow.

## Repository layout

```
packages/python/   # PyPI: clitoapi (server + Python client)
packages/js/       # npm: clitoapi (Node client)
docs/              # Naming, architecture
```
