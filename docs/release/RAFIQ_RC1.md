# Rafiq Feedback Intelligence 1.0.0-rc.1 — release candidate

Branch: `feat/rafiq-hub-experience` (top of the stack, contains everything). Nothing merged, deployed, submitted,
and no telemetry enabled.

## 1. Safe merge order

The stack is linear: `main ← #104 (merges #101, #102, #103) ← #105 ← #106 ← #107 ← #108 ← #109 ← #110`.

1. Do not merge #104 on its own: its CI `python` job fails by design, because it shows the two integration
   problems (X-Ray missing from the identity registry, stale registry digests) that #105 fixes. Instead change
   **#105's base to `main`** and merge it **with a merge commit**. That brings #101, #102, #103 and #104 in one green
   step, and GitHub marks those four as merged (their commits are inside #105).
2. Then for #106 → #110 in order: change the base to `main`, wait for green CI, merge with a merge commit.
3. Do **not squash** any PR in the stack: squashing rewrites history and every later PR then shows duplicate
   changes and conflicts.
4. No rebase is needed today: `main` has not moved since the stack was built (`816a43e`). If it moves, merge
   `main` into #104 and then forward through the stack (each branch merges the one below it).

## 2. Code review (beyond the tests)

| Area | Finding | Status |
| --- | --- | --- |
| R&D citations | A 2018 observational paper was graded "experiment" because its abstract says "natural experiment". | Fixed (#106): natural/quasi experiments are observational; plain "experiment" is unclassified |
| R&D citations | "Verified" could be read as "the claim is verified". | Fixed (#106, #107): "DOI verified" = the paper exists and its title matches; cards and docs say the claim still needs reading |
| R&D | Scholarly API responses were read without a size limit. | Fixed (#106): 5 MB cap |
| Privacy (growth) | The distinct-business hash fell back to a public development key in production when `CFI_RATE_LIMIT_SECRET` is unset, so it could be guessed. | Fixed (#108): records nothing without a secret; business segments stay suppressed (fail closed) |
| Privacy (growth) | Module-level dict shared between concurrent founder requests could mix periods. | Fixed (#108): passed per request |
| Growth | Two identical event ids at the same moment raised a 500. | Fixed (#108): counted as duplicate |
| Security (pre-existing, affects new endpoints) | Behind a hosting proxy (Railway) `request.client.host` is the proxy's address, so every per-client limit (customer portal, QR, growth, public MCP) would be shared by all visitors. | **Open, before any deployment**: set `FORWARDED_ALLOW_IPS` to the proxy's addresses (uvicorn reads it) and verify with a test request |
| MCP Apps | Card view: text only via `textContent`, no external resources, inbound messages accepted only from the parent, outbound messages carry no secrets. Tenant tools: token-scoped, read-only, counts only. Public endpoint: no tenant, off by default. | No change needed |
| MCP Apps | ChatGPT supports OAuth or no auth for MCP apps, not Rafiq's static tenant tokens. | **Open by design**: tenant cards in ChatGPT need OAuth (decision); public cards work without it |
| Packaging | Manifests checked against `claude plugin validate` and the official Agent Plugins JSON schema; secret, data-file, link-host and checksum checks; only standalone skills; legal files included. | No change needed |
| Packaging | Claude Code keeps the plugin cache on disk after uninstall. | Host behaviour; documented |
| X-Ray | Word lists miss some wording (owner test: 9 of 11 planted staff complaints found). | Known limit, stated in every report |
| X-Ray | Excel is parsed with the standard library (no external entities); input capped at 5 MB and 10,000 rows. | Acceptable for the owner's own file |

## 3. Verified on the integrated head (after the review fixes)

- Full pytest: see `docs/product/RAFIQ_TEST_LOG.md` (re-run after fixes: all pass; PostgreSQL suites pass).
- **Dashboard browser E2E (`scripts/run_e2e.py`): 16 passed** (API + dashboard + customer portal, Playwright Chromium).
- Core journey E2E (Excel → X-Ray → R&D → cards → approval → aggregate counts → package checksum): pass.
- Installs from GitHub at this branch: Claude Code 2.1.353 (`1.0.0-rc.1`, enabled) and Codex 0.179.0
  (`1.0.0-rc.1`, installed, enabled). Claude Code upgrade `rc.1 → rc.2` (local copy): pass.

## 4. Install the release candidate yourself

Claude Code (in a Claude Code session):

    /plugin marketplace add Talal16/-coffee-feedback-intelligence#feat/rafiq-hub-experience
    /plugin install rafiq-feedback-intelligence@rafiq

Then restart Claude Code. Remove: `/plugin uninstall rafiq-feedback-intelligence@rafiq`.

Codex CLI:

    codex plugin marketplace add Talal16/-coffee-feedback-intelligence --ref feat/rafiq-hub-experience
    codex plugin add rafiq-feedback-intelligence@rafiq

Remove: `codex plugin remove rafiq-feedback-intelligence@rafiq`.

Both need Python 3.12 or later on the computer. After the merge to `main`, drop the `#…` / `--ref …` part.

## 5. Owner test (non-technical, about 15 minutes) — بالعربي

الملف: `examples/owner-test/feedback.xlsx` (40 رأي تجريبي بالعامية، معلّم SYNTHETIC، فيه مشاكل في المعاملة والنظافة والسعر وطلب عرض للطلبة).

الإعداد (إنت): ثبّت الـ plugin على جهاز صاحب النشاط زي بند 4، وحط الملف على سطح المكتب. ما تشرحلوش رفيق.

اللي يقوله صاحب النشاط في محادثة جديدة، بكلامه: «عندي ملف آراء عملائي، عايز أعرف أصلّح إيه الأول». وبعدها يدّي مسار الملف لما يتسأل.

قيس بالساعة:

| النقطة | الوقت |
| --- | --- |
| T0: فتح المحادثة | |
| T1: الملف اتسلّم | |
| T2: أول نتيجة فيها مشكلة + دليل + خطوة | |
| T2 − T0 (الهدف أقل من 5 دقايق بعد ما الملف يبقى جاهز) | |

النتيجة المتوقعة: أول مشكلة «معاملة الموظفين» بحوالي 9 شكاوى من 40، وبعدها النظافة (6)، والاتنين معاهم عرض Rafiq R&D؛ وفكرة إيراد من طلب «عرض للطلبة». الهيدر `✦ رفيق | Feedback Intelligence` والتوقيع والسطر «Powered by Coffee Feedback Intelligence» في التقرير. رفيق لازم يسأل عن الإذن قبل ما يستخدم الملف.

اسأله بعدها (اختياري وبموافقته): فهمت المشكلة الأولى؟ (آه/لأ) — تعرف تعمل الخطوة بكرة؟ (آه/لأ) — كلمة واحدة عن التجربة. سجّل الإجابات من غير اسمه أو اسم نشاطه.

## 6. Platform status

| Platform | Status | Why |
| --- | --- | --- |
| GitHub (source + local script) | **Ready** | Script, docs and examples on the branch; runs with Python only |
| Claude Code | **Needs manual test** | Validated, installs from GitHub, runs, upgrades; a real conversation (skill pick, identity, announcements) not yet observed |
| Codex CLI | **Needs manual test** | Installs from GitHub with `--ref`; a real Codex session not yet observed |
| ChatGPT desktop (Codex / Work) | **Needs manual test** | Same package and repo marketplace per OpenAI docs; not tried in the app |
| ChatGPT web — Rafiq cards | **Blocked** | Needs deployment of the public card endpoint (approval) and the proxy-address fix |
| ChatGPT / Claude — workspace data cards | **Blocked** | Needs OAuth in front of tenant tokens (decision) |
| Claude apps (claude.ai) | **Needs manual test** | Skill upload or connector; nothing tried |
| Google Antigravity | **Needs manual test** | Layout matches the documented `.agents/skills/`; no CLI here |
| Marketplaces (Claude directory, ChatGPT portal) | **Blocked** | Submission needs your approval and publisher verification |
| Growth Intelligence | **Blocked (on purpose)** | Off until legal review and disclosure |

## 7. Launch steps for the free GitHub release

1. Approve and merge in the order of section 1.
2. On `main`: run `pytest`, `python scripts/build_plugins.py --check`, `python scripts/run_e2e.py`; all must pass.
3. Run the owner test (section 5) once in Claude Code and once in Codex; write the times and observations into
   `docs/product/RAFIQ_TEST_LOG.md`.
4. If both pass, set `docs/product/RAFIQ_PLUGIN.json` version to `1.0.0`, add the changelog entry, run
   `python scripts/build_plugins.py`, merge, and create the GitHub release `v1.0.0` (your approval).
5. Share the install lines without `#…`/`--ref`; ask early owners for feedback through the existing WhatsApp
   request form, with their consent.
