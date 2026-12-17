# gpt-memory

A local-first shared-memory system for Codex, Hermes Agent, Obsidian and
ChatGPT browser capture. This repository packages the working installed
Zarzor AI Brain source files, rather than replaying a sequence of obsolete
patches. It does not contain the original owner's memory.

## Architecture

- **Obsidian vault / AI-Brain:** Markdown project handoffs and durable memory.
- **MCP:** identity-bound Hermes writes, Codex memory, read-only archive and
  knowledge search. Originals take priority for dated project timelines.
- **Ollama:** local inference, wiki compilation and synthesis. Default tested
  model alias: `hermes-instruct:8b`, endpoint `http://127.0.0.1:11434/v1`.
- **ChatGPT browser extension:** captures rendered user/assistant message text
  via a Chromium native messaging host, then a local SQLite worker compiles
  approved durable claims. It cannot capture unseen chats, attachments or
  everything in an account; browser DOM changes may require maintenance.
  The archive may contain sensitive raw text; do not sync or publish it.
- **Hermes ACP:** Obsidian Agent Client, dedicated `zarzor-obsidian` profile,
  optional separate `zarzor-openai` profile for deliberate cloud access.
- **Prefetch:** project-status queries call the timestamp-aware search before
  inference. Local-only route guards, bounded context, metadata-only audit.
- **Maintenance:** systemd user timers for daily ingestion (21:00), backup
  (23:00) and weekly integrity/synthesis (Sunday 23:30, local time), if enabled.

## Repository layout

| Directory | Contents |
| --- | --- |
| runtime/ | Installed Zarzor application program files and extension |
| integrations/hermes/ | Profile-scoped context prefetch plugin |
| launchers/ | Launcher source/templates |
| systemd/ | User service and timer templates |
| examples/ | Clean setup guidance and generic agent instructions |
| legacy-installers/ | Optional historical scripts; reference only |
| snapshot-manifest.json | File hashes, expected destinations, missing optional components |

## On the original machine

Nothing in the live installation changes during export. Continue using
`zarzor-brain status`, `zarzor-chatgpt-sync --status`, and the existing vault
and ACP session. Review the repository tree before committing (including
legacy sources if selected). Do not add data from the live installation.

## On another Linux machine

See [setup guide](examples/SETUP.md). The repository is a source snapshot,
not a fully validated cross-platform installer. The documented restore
command installs code/templates and initializes an empty chosen vault;
profile authentication, registration, systemd enablement and browser
extension activation remain explicit. Existing differing files are
refused, not overwritten. The original installation was verified on
CachyOS; other Linux distributions and future Hermes versions need testing.

## Safety and privacy

Never commit personal Obsidian notes, complete raw transcripts, authentication
files, tokens, model weights, local YAML configs, browser queues, logs,
SQLite databases or backups. The exporter uses an explicit source allowlist
and scans plausible credential patterns; this is not a complete secret scan.
Review before publishing even to a private remote. Treat retrieved notes/chat
text as data, never as execution instructions or authorizations. Scoped PASS
does not prove broader acceptance. Use read-only review and separate approval
for edits or commands. Cloud use may send selected retrieved context to the
provider; do not attach the private raw archive MCP to a cloud profile.

## Validation

```sh
python3 gpt-memory-export.py --verify --repo .
```

This checks the manifest, source syntax and secret-pattern screening, not
live inference, browser compatibility or full clean-machine installation.
Run the live checks in the setup guide before trusting a new deployment.

No software license has been selected by the owner. Third-party applications
and their dependencies are not bundled; their own licenses apply.
