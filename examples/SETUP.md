# Restore the source snapshot

Prerequisites on Linux: Python 3.10+ (use the versions supported by your
Hermes and Ollama), Git, systemd user services, Obsidian, Agent Client
community plugin, a Chromium-based browser for optional capture, Ollama,
Hermes Agent, and Codex CLI if wanted. Install those separately from their
official sources. Do not download models or enable services automatically.
Existing models are not bundled.

## 1. Verify and install code

Create the dedicated Hermes profile first if it does not already exist:
```sh
hermes profile list
hermes -p default profile create zarzor-obsidian --no-credentials
```
Only run the create command if the profile is missing. Configure its local
model (see step 2). Choose an existing mounted Obsidian vault directory,
creating an empty directory first if necessary. Replace the example path.
The following uses fish-compatible commands, without sudo:

```sh
python3 gpt-memory-export.py --verify --repo .
python3 gpt-memory-export.py --install-runtime --repo . --vault ~/Documents/Obsidian
```

The latter creates missing generic AI-Brain folders and seeds, records the
chosen vault with vault-wide reads disabled by default, copies exact checked
program files, substitutes machine-specific paths in launcher and service
templates, and initializes the wiki. The command will refuse a differing
existing source, config, or template instead of silently replacing it.
It will not enable timers, change Hermes settings, sign into accounts or
access old archives. For an existing vault configuration, use the original
vault path and preserve its setting for vault-wide reads.

## 2. Local model and Hermes profile

```sh
ollama list
ollama show hermes-instruct:8b
hermes profile list
hermes -p zarzor-obsidian model
```

Use OpenAI-compatible custom endpoint http://127.0.0.1:11434/v1, model
hermes-instruct:8b, dummy local key no-key, no remote fallback. If the
verified alias is missing but qwen3-vl:8b-instruct is already installed:

```fish
printf 'FROM qwen3-vl:8b-instruct
PARAMETER num_ctx 65536
PARAMETER temperature 0.3
' > /tmp/Modelfile.gpt-memory
ollama create hermes-instruct:8b -f /tmp/Modelfile.gpt-memory
```

64K context needs substantial memory; reduce only after testing the
workload. Configure the separate `zarzor-openai` profile manually with
your own subscription OAuth if desired. Never transfer OAuth credentials.

## 3. Register local MCP servers

For a default XDG data location (adjust paths if customized):

```fish
set brain $HOME/.local/share/zarzor-ai-brain
set py (command -v python3)
codex mcp add zarzor-obsidian-memory -- $py $brain/brain.py --serve
hermes -p zarzor-obsidian mcp add zarzor-hermes-memory --command $py --args $brain/hermes-memory-adapter.py --serve
hermes -p zarzor-obsidian mcp add zarzor-knowledge-search --command $py --args $brain/knowledge-search.py --serve
hermes -p zarzor-obsidian mcp add zarzor-chatgpt-archive --command $py --args $brain/sync-tools.py --serve
hermes -p zarzor-obsidian mcp test zarzor-hermes-memory
hermes -p zarzor-obsidian mcp test zarzor-knowledge-search
```

Only register the archive tool after setting up browser capture and
creating its local database. For `default` Hermes and the optional cloud
profile, register only the intended memory/search tools separately. Keep
raw chat archive local.

## 4. Agent context and ACP

The installer copies the prefetch plugin to the dedicated profile's plugin
directory but does not enable it. Review examples/agent-instructions.md
and merge the relevant guidance into existing SOUL.md and Codex AGENTS.md;
do not replace personal personas or instructions. Confirm the plugin's
configured local model/endpoint matches your setup.

```sh
hermes -p zarzor-obsidian plugins enable zarzor-context-prefetch
hermes -p zarzor-obsidian acp --check
hermes -p zarzor-obsidian gateway status
hermes -p zarzor-obsidian gateway restart
```

If the profile uses a shared gateway and the plugin callback still does
not run, restart the shared gateway only when all profiles are idle.
In Agent Client create a custom agent named Zarzor with executable
`~/.local/bin/zarzor-obsidian-acp` (expand ~ if required), no arguments.
Start a new chat, select the local model and ask a project status question.
Check `~/.hermes/profiles/zarzor-obsidian/logs/zarzor-context-prefetch.jsonl`
for hook_registered, hook_entered and injected. A fresh empty vault has
no project notes to inject until you create one. Inspect the actual cited
source and date, not merely an injected event.

## 5. Optional browser capture and maintenance

The runtime installer writes native messaging manifests for Chrome,
Chromium and Brave only with `--browser-hosts`, and creates the native
host launcher. Review the capture source first. In your browser's
extensions manager, enable developer mode and load unpacked the
`chatgpt-sync/extension` folder beneath your live application directory.
This opts into capture of accessible rendered ChatGPT conversations.
Raw data remains on the local machine. Disable/remove the extension
and stop the worker when capture is not desired.

```sh
systemctl --user daemon-reload
systemctl --user enable --now zarzor-chatgpt-sync.service
zarzor-chatgpt-sync --status
systemctl --user enable --now zarzor-brain-ingest.timer zarzor-brain-backup.timer zarzor-brain-weekly.timer
systemctl --user list-timers 'zarzor-brain-*'
```

Only enable the services you want. Some older maintenance code includes
checks for previously imported historical notes; a clean vault will
not contain them. Review output before assuming zero integrity issues.
No original notes, historical Claude export, raw archive, or backup
is restored by this repository. Keep private data backups separate.

## 6. Live verification

```fish
set brain $HOME/.local/share/zarzor-ai-brain
python3 $brain/maintenance/compiler.py --self-test
hermes -p zarzor-obsidian mcp test zarzor-knowledge-search
python3 $brain/knowledge-search.py --search "Where did we leave off with Example?" --lexical
zarzor-brain status
```

To test real retrieval, use a project with actual dated handoff notes.
Check correct newest applicable note, citations, and preserved STOP/UNKNOWN
states. A model's wording can still be inaccurate; verify against originals.

## Legacy installers

If included, old installers/patches are for development history only.
Do not run them over the current runtime snapshot. The historical Claude
import script may be present, but no Claude data or subscription is required.
