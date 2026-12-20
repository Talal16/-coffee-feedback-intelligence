# Rafiq host matrix: identity and measurement per platform

Status date: 2026-12-20. Sources are the hosts' public docs (links below). Every row marked
**not yet tested** still needs a fresh-session test on that host before it is reported as working.

The identity rule is the same everywhere: Rafiq's identity (header, signature, response contract) applies only
where a Rafiq skill, plugin, MCP server or Rafiq-owned page is actually loaded. Rafiq never claims to control
other conversations, the host's colours or its UI. Identity source: `docs/brand/rafiq-identity.json`.

## 1. Identity in new conversations

| Host | Rafiq available in a new conversation? | Activates automatically? | Explicit invocation | Identity persists? | Custom UI | Clickable branding | Fresh-session test |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Claude Code (repo skills in `.agents/skills`) | Yes, while the repo is open; CLAUDE.md tells the agent to read the manager | Only name+description load at start; the body loads when the task matches the description | Read the skill file or name it | Yes, once the skill body (which links `identity-kit.md`) is loaded | No (terminal) | Markdown link where the client renders links | Not yet tested |
| Claude apps (uploaded skills) | Yes for the account that uploaded them; custom skills do not sync across surfaces | Yes, when the request matches the description | Name the skill | Yes, inside that conversation | No | Markdown link | Not yet tested |
| Codex (CLI, IDE, app) | Yes from `.agents/skills` in the repo or `~/.agents/skills` | Implicit when the task matches the description; can be disabled with `allow_implicit_invocation: false` | `$skill-name` or `/skills` | Yes, once the body is loaded | No | Markdown link | Not yet tested |
| ChatGPT (plugin with skills and MCP) | Yes where the plugin is installed | Implicit on description match | Mention the skill/plugin | Yes, inside that conversation | Yes, via MCP Apps UI components in an iframe (not built yet) | Yes inside a Rafiq component; Markdown link otherwise | Not yet tested |
| ChatGPT (no plugin, Rafiq Finance start-chat link) | Only in the conversation opened from the link | The prompt is pre-filled; the user presses send | The prompt itself | Only in that conversation | No | Markdown link | Not yet tested |
| Google Antigravity | Yes from `<workspace>/.agents/skills` or the global skills folder | On description match | `/skill-name` | Yes, once the body is loaded | No | Markdown link | Not yet tested |
| Rafiq MCP server (any MCP client) | Yes while connected with a tenant MCP token | Server `instructions` carry the identity at `initialize` | Tool calls | Host-dependent: some clients ignore server instructions | Not yet | Report text carries header + signature + attribution | Covered by `tests/test_rafiq_roles.py` (server side only) |
| Rafiq-owned web pages (Rafiq Finance, dashboard, portal) | Yes | Yes | n/a | Yes | Yes | Yes (`RafiqHeader`, logo link) | Rafiq Finance rendered in headless Chrome; live site not republished |

## 2. What Growth Intelligence can observe per host

| Host | Observable by Rafiq | Not observable |
| --- | --- | --- |
| Rafiq-owned pages | Page views, install-link clicks, UTM channel, one-tap feedback, all as aggregate counters after disclosure | Who the visitor is (no cookies, no IP stored, no visitor ID) |
| Rafiq API / workspace | Analyses completed or failed, actions created/approved/completed, measurements, verified outcomes (already in tenant data; reported only as cross-tenant aggregates with cohort suppression) | Anything outside Rafiq's own database |
| Rafiq MCP server | Which Rafiq tool was called (aggregate) | The conversation around the call, the model's answer, whether the user acted on it |
| Text-only skills (Claude, Codex, ChatGPT, Antigravity) | **Nothing.** A skill file cannot send telemetry by itself | Invocations, completions, satisfaction. Do not estimate these from page views |
| Install confirmation | Only if a host or the installer reports success to Rafiq; today: none | Confirmed installs on any marketplace |

Rules: never count an install click as an install, never count page views as users, and never ask a host to
send conversation content to Rafiq.

## Sources
- Claude skills overview: https://docs.claude.com/en/docs/agents-and-tools/agent-skills
- Claude apps skills: https://www.claude.com/docs/skills/overview
- Codex / ChatGPT skills: https://learn.chatgpt.com/docs/build-skills and https://developers.openai.com/codex/skills
- ChatGPT UI via MCP Apps: https://developers.openai.com/apps-sdk/build/chatgpt-ui
- Antigravity skills: https://antigravity.google/docs/skills
