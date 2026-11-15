# Codex

For agents. The product's harness must be Codex app server, so read this to install, configure and run Codex. Checked against Codex 0.166.0 on November 4, 2026. Run `codex --help` for the version installed, because flags change between versions.

## Install and version

```sh
npm install -g @openai/codex@0.166.0
codex --version
```

Pin a version in anything that gets rebuilt, such as a container image.

## Where configuration lives

`CODEX_HOME` holds the configuration and saved threads, and defaults to `~/.codex`. Set a different one to run Codex with its own settings and history. Each agent can have its own, which is how one machine can hold several separate Codex setups.

## Models and accounts

A student may have a ChatGPT account (`codex login`) or a key for a provider. This course's U-M GPT Toolkit is a provider, set in `config.toml`:

```toml
model = "gpt-6-luna"
model_provider = "toolkit"

[model_providers.toolkit]
name = "UM GPT Toolkit"
base_url = "https://api.toolkit.umgpt.umich.edu/v1"
env_key = "UMGPT_TOOLKIT_API_KEY"
```

`env_key` names the environment variable that holds the key, so the key itself stays out of the file. `gpt-6-luna` is an example that worked on the date above. Listed models do not always work on every account, so test a model with a real turn before offering it to users.

To get a login or a key into a container for testing, see `docs/codex-sdk.md`.

## What Codex reads in a repository

- `AGENTS.md` for instructions
- `.agents/skills/` for skills

MCP servers go under `[mcp_servers.<name>]` in `config.toml`.

## Ways to run it

| Way | Use it for |
|---|---|
| `codex` | A person working in a terminal |
| `codex exec` | One task from a script, with no person involved |
| The Codex SDK | A program that needs to stream a turn, stop it, or resume work later |

A platform that hosts conversations should use the SDK, and should not speak the raw `codex app-server` protocol itself. See `docs/codex-sdk.md`.

## Sandbox and approvals

Two separate settings control what Codex does on its own:

- **Sandbox:** read-only, workspace-write or full access decides what commands can touch.
- **Approval:** decides when Codex stops to ask first.

The workspace-write sandbox does not work in a default Docker container. `docs/codex-sdk.md` has the details and the names each SDK uses.
