# Naming: ClitoAPI

## Chosen name

| | |
|---|---|
| **Product** | **ClitoAPI** |
| **Python package** | `clitoapi` (PyPI) |
| **npm package** | `clitoapi` (npm) |

## Rationale

- **ClitoAPI** reads as “CLI to API”: a local, OpenAI-compatible HTTP surface in front of CLI tools that are already logged in (e.g. Codex, cloud CLIs).
- **`clitoapi`** is short, lowercase, and valid for both registries; users install `pip install clitoapi` and `npm install clitoapi`.
- It stays **vendor-neutral** in the name (not locked to “Codex” only) while still fitting projects like `codex-claude-clitoapi`.

## Alternatives considered

| Name | Why not primary |
|------|------------------|
| `codex-openai-proxy` | Long; implies only Codex. |
| `cli-oai-gateway` | Awkward to say; “OAI” is jargon. |
| `openai-cli-bridge` | Easy to confuse with OpenAI’s own SDKs. |

## Versioning

Packages start at **0.1.0** until the CLI bridge is stable against real `codex` / cloud CLIs.
