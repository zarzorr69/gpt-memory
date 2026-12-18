# GPT Memory setup guide

## Quick start

Use the [one-line installer in the README](../README.md#install-on-linux)
from an authenticated GitHub account, or run `bash install.sh` from a clone.
You can restart setup after a failure; it does not silently overwrite different
runtime files, existing vault configuration, model aliases, or MCP definitions.

The wizard asks where your vault lives, which eligible model to use (recommended
`qwen3-vl:8b-instruct`), whether to opt into ChatGPT capture, optional Codex
registration, maintenance timers, and local verification. Choose your mounted
drive and enter an absolute vault path if the vault is not listed. Existing
registered vaults are read from Obsidian's local registry; the installer never
edits that registry. If GPT Memory is already configured, the same vault is
reused; migration to another drive is a separate operation.

On a first install the runtime requires 64K native context and tool support.
Models are inspected via Ollama's local API. The installed alias
`hermes-instruct:8b` is the memory compiler's stable internal name, not a
second model download. A rerun never overwrites that alias. If you want to try
another model interactively, use the model menu in Hermes or `hermes-select`;
changing the compiler's alias is a separate reviewed operation. An existing
non-local profile is not overwritten. The installer requires the standard
`~/.local/share`, `~/.config` and `~/.local/bin/hermes` layout because the
captured services/launchers rely on it.

## Obsidian on Debian/Ubuntu ARM64

The wizard prefers an official `.deb` matching your architecture when
`apt-get` is installed. If the release has no matching Debian package, it
uses the matching native AppImage instead. For example, Obsidian 1.15.1
provides an AMD64 Debian package and an ARM64 AppImage. This fallback does not
install the AMD64 package on ARM64, and does not hide a failed Debian package
installation by switching formats.

If you need to install Obsidian manually on an AArch64/ARM64 Linux desktop,
download the **AppImage (AArch64, ARM64)** from the
[official download page](https://obsidian.md/download). For example, after
downloading version 1.15.1, run the following from your own account (adjust
the version in the filename for newer releases). Only use these commands if
neither destination already exists; preserve any existing installation.

```sh
mkdir -p ~/.local/opt/obsidian ~/.local/bin
install -m 755 ~/Downloads/Obsidian-1.15.1-arm64.AppImage ~/.local/opt/obsidian/Obsidian.AppImage
ln -s ~/.local/opt/obsidian/Obsidian.AppImage ~/.local/bin/obsidian
~/.local/bin/obsidian
```

If the AppImage reports a missing FUSE runtime, consult the
[AppImage FUSE troubleshooting guide](https://docs.appimage.org/user-guide/troubleshooting/fuse.html)
for your specific distribution. Do not disable Electron sandboxing to make
the application launch. Rerun GPT Memory setup once native Obsidian works;
the installer detects the existing executable and continues. A successful
AppImage selection is not proof of live GUI launch or ACP compatibility.

## Finish and test

- Obsidian: open the printed folder as a vault; enable the Agent Client
  community plugin; add the executable printed by setup as a custom ACP
  agent with no arguments. Keep edit mode Default. Native desktop Obsidian
  is recommended so it can spawn Hermes on the host.
- ChatGPT capture (only if selected): load the printed unpacked extension in
  Chrome/Chromium/Brave. Open a conversation; check the sync status and both
  user/assistant revision counts. This is not an account-wide export.
- After changes, use a new chat. If the prefetch plugin is not invoked and a
  gateway is running, restart the relevant/shared gateway when all sessions
  are idle. Never restart an active agent automatically.
- Open a real dated project note, then ask “Where did we leave off with
  [project name]?” Check the exact newest applicable source date and path,
  not simply a successful response. A blank vault has no past memory to
  retrieve. The ACP handshake test creates an empty Hermes session but sends
  no model prompt; the optional inference smoke test loads the model.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Private repo download fails | `gh auth status`, repo access, and the token's repository Contents permission. Run `gh auth login` if necessary. |
| Ollama unavailable | `ollama list`; `curl -fsS http://127.0.0.1:11434/api/tags`; ensure the local service is running. Do not expose it to the LAN. |
| Model rejected | Must advertise completion/tools and at least 64K native context. Pick a supported model, not a cloud tag. |
| Out of memory or slow | Use a smaller 64K-capable model on fresh setup; avoid running multiple large models simultaneously. The captured wiki runtime has fixed context requests. |
| Runtime file differs | Setup intentionally stops. Back up your personal installation; compare changes before any replacement. Do not delete the vault or overwrite a live config to force setup. |
| MCP inaccessible | In a new terminal run `hermes -p zarzor-obsidian mcp list` and `hermes -p zarzor-obsidian mcp test zarzor-knowledge-search`. |
| Obsidian agent stays loading | Verify native Obsidian, absolute launcher and no args; run `hermes -p zarzor-obsidian acp --check`; inspect local `~/.local/state/zarzor-ai-brain/acp-launch.log`. Launching ACP with /dev/null as stdin is not a valid pipe handshake. |
| Prefetch retrieves stale notes | Inspect `~/.hermes/profiles/zarzor-obsidian/logs/zarzor-context-prefetch.jsonl` for hook registration and injection. Close old chats and restart the idle gateway if needed. |
| Historical audit reports missing entries | A fresh vault intentionally has no original owner's personal 13-note import; this is not a failed source integrity check. Use continuity audit to inspect sources/links. |
| Debian/AppImage launch issues | Install missing platform dependencies for the official Obsidian package or AppImage; the installer does not disable Electron sandboxing or modify permissions to bypass it. |

The default model is local, and fresh auxiliary tasks are configured to use
the main model. This is not a network sandbox: explicit web research,
third-party skills, plugins, or a deliberate cloud switch may use the
network. Existing profile settings are preserved; review any user-defined
auxiliary/fallback provider settings before using sensitive data. Never
attach the raw archive tool to a cloud profile.

The following procedural steps are the older manual restore path, retained
for debugging and users who want granular control.

## Advanced manual recovery: restore the source snapshot

Prerequisites on Linux: Python 3.10+ (use the versions supported by your
Hermes and Ollama), Git, systemd user services, Obsidian, Agent Client
community plugin, a Chromium-based browser for optional capture, Ollama,
Hermes Agent, and Codex CLI if wanted. For the manual route, install those separately from their
official sources. This section does not download models or enable services automatically.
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
