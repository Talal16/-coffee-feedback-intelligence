# Rafiq distribution: one package, every agent

Status 2026-12-20. Nothing is published to any marketplace; submission waits for the owner's approval.

## Canonical sources → generated package

`scripts/build_plugins.py` builds `plugins/rafiq-feedback-intelligence/` from `docs/product/RAFIQ_PLUGIN.json`,
the standalone skills in `.agents/skills/` (X-Ray, Rafiq R&D, Product R&D), the identity kit, the brand mark,
`LICENSE`, `NOTICE`, `docs/CREATOR.md` and the changelog, and writes both marketplaces:
`.claude-plugin/marketplace.json` (Claude Code) and `.agents/plugins/marketplace.json` (ChatGPT desktop / Codex).
`--check` (and `tests/test_plugin_package.py`) fails on a stale file, a missing file, an outdated identity kit,
a credential-like string, a data file, an unlisted link host or a checksum mismatch. `--zip DIR` writes an archive.

The package holds both a portable Agent Plugins manifest (root `plugin.json`, read by ChatGPT and Codex) and
`.claude-plugin/plugin.json` (Claude Code). `skills/` is shared, so the skills are identical everywhere.
The Rafiq Manager is not packaged: it routes inside this repository. The X-Ray skill is the entry point instead.

## Platform matrix

| Platform | Route | Verified here | Still needs |
| --- | --- | --- | --- |
| Claude Code | `/plugin marketplace add Talal16/-coffee-feedback-intelligence` → `/plugin install rafiq-feedback-intelligence@rafiq` | `claude plugin validate` passed for the plugin and the marketplace (Claude Code 2.1.353); local marketplace add, install (v1.0.0, enabled), running the installed X-Ray, uninstall | A real conversation: skill discovery, identity header, fresh session. Note: uninstall left the cached copy on disk |
| Codex CLI | `codex plugin marketplace add Talal16/-coffee-feedback-intelligence` → `codex plugin add rafiq-feedback-intelligence@rafiq` | Marketplace add, list, install (v1.0.0, enabled, 3 skills in cache), remove (cache cleaned) with codex-cli 0.179.0 | A real Codex session; upgrade from a newer version |
| ChatGPT desktop (Codex / Work) | Same repo or personal marketplace, then the Plugins Directory | Manifest built to the official Agent Plugins schema | Owner's desktop app test; public listing through the submission portal (approval) |
| ChatGPT web (Chat) | Plugin with skills, or the public MCP card endpoint as a developer-mode app (no auth) | Card endpoint tested in a browser host emulator | Deployment (approval), developer-mode test, OAuth for tenant data |
| Claude apps (claude.ai) | Upload the skills, or connect the public MCP endpoint as a custom connector | — | Owner's account test |
| Google Antigravity | Copy `skills/*` to `<workspace>/.agents/skills/` or the global skills folder; or `scripts/rafiq_install.py --target antigravity` | Folder layout matches the documented `.agents/skills/<name>/SKILL.md` | A real Antigravity session (no CLI here) |
| Other agents | Copy `skills/*` into the agent's skills folder (Agent Skills standard) | — | Per agent |

## Fresh-conversation checklist (manual, per platform)

1. Install, then open a **new** conversation without mentioning Rafiq; ask «حلل آراء عملائي».
2. Record: skill picked automatically or needs explicit invocation (`$rafiq-business-xray`, `/rafiq-business-xray`),
   header `◆ رفيق | Feedback Intelligence` shown, capability announced only when used, attribution in the report.
3. Run the X-Ray on `examples/business-xray/nile-bean/feedback.csv`; check the speed problem card and the R&D offer.
4. Say «فعّل Rafiq R&D»; check it asks before searching, then that sources come from `research.py` and are verified.
5. Uninstall and confirm the skills are gone.

## Approvals pending

Marketplace submission (Claude directory, ChatGPT plugin portal), deployment of the public card endpoint,
OAuth for tenant MCP access in ChatGPT/Claude, and a confirmed canonical platform domain.
