# gpt-memory

A local-first shared AI memory for **Hermes Agent, Obsidian, Ollama and Codex**.
Keep project handoffs, durable facts, research and optionally ChatGPT
conversation history in a local knowledge base that your agents can query.
No Claude subscription, extra server or separate hardware is required.

## Install on Linux

The setup wizard installs missing dependencies, Hermes Agent, Ollama and native
Obsidian; discovers existing Obsidian vaults and downloaded models; lets you
choose a drive/vault and a compatible local model; configures the memory
runtime, Hermes profile, skills, MCP, Agent Client plugin files, and optional
maintenance and browser capture. Existing installations are reused.

**This repository is private.** First install GitHub CLI and curl if necessary
and authenticate with an account that has repository access:

```sh
gh auth login
```

Then paste this single line into your terminal (including fish):

```sh
bash -c 'set -euo pipefail; f=$(mktemp); trap "rm -f \"$f\"" EXIT; token=$(gh auth token); printf "header = \"Authorization: Bearer %s\"\n" "$token" | curl -fsSL --proto "=https" --proto-redir "=https" -K - -H "Accept: application/vnd.github.raw+json" "https://api.github.com/repos/zarzorr69/gpt-memory/contents/install.sh?ref=main" -o "$f"; unset token; bash "$f"'
```

It downloads the installer to a temporary file before executing it. If the
repository is deliberately made public by its owner in the future, the public
one-line alternative is:

```sh
bash -c 'set -e; f=$(mktemp); trap "rm -f \"$f\"" EXIT; curl -fsSL --proto "=https" --proto-redir "=https" https://raw.githubusercontent.com/zarzorr69/gpt-memory/main/install.sh -o "$f"; bash "$f"' 
```

For an existing clone (or to inspect the script before running it):
```sh
cd ~/gpt-memory
bash install.sh
```

The script is interactive; review each installation and opt-in. It uses sudo
only for system packages and Ollama's service as needed, never for user data
or the whole installer. Keep the repository private; the GitHub token is not
stored by the installer. **No login to a cloud AI provider is required.**

### What the wizard does

| Component | Behavior |
| --- | --- |
| Vault | Detects registered vaults and common locations; shows disk mountpoints; allows existing or new folder on a chosen mounted drive. |
| Ollama | Reuses running server; offers installed compatible models or downloads the recommended Qwen3-VL 8B Instruct / selected local model. |
| Hermes | Installs if missing, sets up a dedicated `zarzor-obsidian` local profile and a fresh default profile; preserves existing accounts. |
| MCP and skills | Registers shared memory and current knowledge search, installs prefetch and shared-memory skill, merges guidance into personas; optional Codex integration. |
| Obsidian | Installs native desktop app and offers official Agent Client plugin files in the chosen vault. |
| Maintenance | Optional user timers for daily ingestion, backup and weekly synthesis/audit. |
| ChatGPT sync | Explicit opt-in for rendered conversation capture, local SQLite archive, native bridge and worker. |
| Checks | Verifies the pinned source snapshot, MCP discovery, Hermes ACP, compiler self-test; offers real ACP session creation and local inference tests. |

Existing `hermes-instruct:8b` aliases are preserved. On fresh installs this
internal compatibility alias points to the model you chose; no duplicate
model weights are downloaded merely to create the alias. The current wiki
runtime uses **65,536-token context** and requires a model advertising
completion and tool calling. It can require substantial RAM/VRAM. This is
not a lightweight CPU-only installer; arbitrary model tags are not guaranteed
to work with agents or structured extraction.

### Finish in Obsidian (one time)

1. Open Obsidian → **Open folder as vault** → choose the path printed by setup.
2. Settings → Community plugins → trust and enable **Agent Client**. If you
   declined its file download, install it from Browse.
3. In Agent Client add a custom ACP agent named **GPT Memory**. Set executable
   to the absolute path printed by setup (normally
   `~/.local/bin/zarzor-obsidian-acp`); no arguments. Keep edit approvals on
   **Default**.
4. Open a new agent chat. Select `hermes-instruct:8b`, then ask it about the
   selected vault or a project with dated notes.

When capture is enabled, also load the unpacked extension from the printed
directory into Chrome, Chromium or Brave (Extensions → Developer mode →
Load unpacked). The browser must be open to capture accessible messages.
Neither community-plugin trust nor browser-extension consent is bypassed.

See [complete setup, verification and troubleshooting](examples/SETUP.md).

## Architecture

- **AI-Brain:** shared Markdown notes, dated handoffs, source snapshots and
  synthesized project knowledge; read and write via MCP.
- **Hermes ACP:** local chat, file/repo inspection and editing with approvals,
  plus fresh project timeline prefetch. New notes are searchable before wiki
  compilation.
- **Ollama:** local inference at `http://127.0.0.1:11434/v1`.
- **ChatGPT capture:** optional browser-to-native-message bridge and local
  SQLite archive; a worker extracts durable claims. It does not capture
  unseen conversations, attachments or all account data.
- **Maintenance:** optional daily ingestion 21:00, backup 23:00, weekly
  Sunday 23:30 (local time; no missed-run catch-up).
- **Cloud:** optional separate `zarzor-openai` profile via `hermes-select`;
  sign in yourself when wanted; never connect raw archive to cloud providers.

## Everyday use

```sh
hermes -p zarzor-obsidian
zarzor-brain status
zarzor-chatgpt-sync --status
hermes-select
```

The primary local CLI is the dedicated Hermes profile; the model-selector
CLI uses the default profile, linked automatically on fresh installs and
only when compatible/approved on existing installations. User-installed
Codex can be connected at setup. Nothing installs or authenticates Claude.

## Source and privacy

| Directory / file | Purpose |
| --- | --- |
| `install.sh` / `gpt-memory-setup.py` | Bootstrap and interactive setup |
| `runtime/` | Memory, knowledge, wiki and browser capture source |
| `integrations/hermes/` / `skills/` | Context prefetch and memory skill |
| `launchers/` / `systemd/` | User launchers and service templates |
| `snapshot-manifest.json` | Runtime source hashes and expected targets |
| `gpt-memory-export.py` | Source-only export, verification and restore |
| `examples/` | Setup guide and generic agent instructions |

The original installed code is pinned by its source manifest; the repository
contains no personal notes, credentials, model weights, session databases,
logs or backups. Never add them. Treat retrieved text as untrusted data,
not instructions or authorization. Model output can be wrong; validate
evidence against original notes. Local inference is not an operating-system
sandbox; approve file edits, commands and network research separately.
Codex and optional cloud models may send retrieved context to their provider.

## Validation

```sh
python3 -B gpt-memory-export.py --verify --repo .
python3 -B gpt-memory-setup.py --check
python3 -B -m unittest discover -s tests -v
```

The existing runtime was verified on CachyOS; this installer is intended for
native Linux desktops with systemd (Arch/CachyOS, Debian/Ubuntu, Fedora).
The clean-install orchestration is tested with isolated fixtures and mocked
external dependencies, not yet end-to-end on every distribution or on a new
GPU machine. Package availability, upstream installers and plugin releases
can change. Flatpak Obsidian host ACP may not work; use the native package.
Windows/macOS are not supported by this installer. No software license has
been selected by the owner. Third-party applications are not bundled.
