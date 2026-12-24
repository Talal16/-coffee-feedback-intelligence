<p align="center">
  <img src="docs/brand/lockup.svg" alt="Rafiq — Coffee Feedback Intelligence" width="420">
</p>

# Rafiq · Coffee Feedback Intelligence

**Feedback Intelligence for Every Business.** Turn feedback into evidence-backed action:
**Feedback → Intelligence → Action → Improvement.**

رفيق يحوّل آراء عملائك إلى قرارات واضحة وتحسينات تقدر تقيسها.

CFI starts with cafés and is designed for restaurants, retail, education, clinics, hospitality, e-commerce, and service businesses.

Rafiq (رفيق, "companion") is the assistant name for CFI. Full brand rules: [docs/brand/README.md](docs/brand/README.md).

## Start with a free Business X-Ray

One evidence-linked report on your market, competitors, customer voice and next 30 days. It runs on your computer and needs only Python 3.12:

```
python .agents/skills/rafiq-business-xray/scripts/xray.py --brief examples/business-xray/nile-bean/brief.json --feedback examples/business-xray/nile-bean/feedback.csv --out my-report --language en
```

The example uses an invented café. For your own business, follow the [input guide](.agents/skills/rafiq-business-xray/references/input-guide.md), or [install the skill](docs/product/HUB.md#skills-and-the-installer) in your agent. The [public hub](docs/product/HUB.md) shows all products, skills and services.

**AI for growth, not replacement. / الذكاء الاصطناعي للنمو، وليس للاستغناء عن البشر.** Read the [manifesto](docs/product/RAFIQ_MANIFESTO.md).

## Choose your Rafiq specialty

[Explore all verified Rafiq products](https://rafiq-finance-2027.brownscone1024.chatgpt.site/products) · [Extensible product registry](docs/product/RAFIQ_PRODUCTS.json) · [R&D quality loop](docs/product/RAFIQ_RD_WORKFLOW.md). New specialties are added to the registry only after validation. No customer or finance data is transferred across products.

| Specialty | What it helps with |
| --- | --- |
| **Rafiq · Business** | Feedback intelligence, business improvement and customer experience |
| **[Rafiq Finance · رفيق المال](docs/product/RAFIQ_MIZAN.md)** | Islamic financial planning, company financing and investment research for individuals and businesses. Standalone public-source skill; no CFI deployment or data access needed. |

**Try Rafiq Finance 2027:** [guided plan](https://rafiq-finance-2027.brownscone1024.chatgpt.site) · [anonymous feedback](https://rafiq-finance-2027.brownscone1024.chatgpt.site/feedback).

## What Rafiq does

| | Expression | When you see it |
| --- | --- | --- |
| <img src="docs/brand/mark.svg" width="40" alt=""> | default | Rafiq is ready to answer questions about your feedback |
| <img src="docs/brand/state-thinking.svg" width="40" alt=""> | thinking | Rafiq is working on an answer |
| <img src="docs/brand/state-happy.svg" width="40" alt=""> | happy | A check passed |
| <img src="docs/brand/state-celebrate.svg" width="40" alt=""> | celebrate | A verified improvement, and only when the owner's own target was met |
| <img src="docs/brand/state-alert.svg" width="40" alt=""> | alert | Something needs your approval or attention |
| <img src="docs/brand/state-away.svg" width="40" alt=""> | away | Nothing to show right now |

- Collects feedback only from sources the owner authorizes.
- Validates and de-duplicates records without inventing missing values.
- Writes findings that link to the evidence behind them.
- Keeps every external action behind human approval.

## How it works

```mermaid
flowchart LR
  A[Authorized sources<br/>QR, API, imports, connectors] --> B[Collection]
  B --> C[Quality checks<br/>validate, de-duplicate, quarantine]
  C --> D[Analysis<br/>evidence-linked findings]
  D --> E[Owner decides<br/>actions and approvals]
  E --> F[Measured outcome<br/>compared to your target]
  F -. feedback loop .-> A
```

Collection, quality, and analysis are strictly separate. Customer content is untrusted input and is never treated as instructions.

## Principles
- Preserve raw records, provenance, source IDs, timestamps, and permissions.
- Never fabricate feedback or metrics.
- Tenant isolation and customer-owned data by default.
- Optional provider-independent AI, asynchronous and cost-governed.
- Human approval for external and destructive actions.

## Get started
- **Business owners:** start with [START_HERE.md](START_HERE.md). It is written for you, in Arabic and English.
- **Agents and analysts:** begin with [Context Index](docs/CONTEXT_INDEX.md), then [Product](docs/PRODUCT.md), [Architecture](docs/architecture/OVERVIEW.md), and [Roadmap](docs/ROADMAP.md).
- **Developers:** see [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for setup, local apps, Docker, and tests.
- **Progress:** [implementation status](docs/IMPLEMENTATION_STATUS.md) lists only what is shipped and tested. A documented feature is not a shipped feature. The [sprint board](docs/demo/sprint-board.html) is open through a local HTTP server, with its [sprint plan](docs/demo/SPRINT_PLAN.md).

## Deployment
Railway is the preferred managed path: see [Railway deployment](docs/operations/RAILWAY.md) and the [Railway Deployment Agent](docs/agents/RAILWAY_DEPLOYMENT_AGENT.md), including the owner referral onboarding. Also available: [Docker guide](docs/operations/DOCKER.md), [API reference](docs/API.md), [Python SDK](sdk/python/README.md), and [Backup/Restore runbook](docs/operations/BACKUP_RESTORE.md).

## Creator
Initiated and led by **Talal Ibrahim**: [LinkedIn](https://www.linkedin.com/in/talal-eljazwy) · [Instagram](https://www.instagram.com/talal_elgzwy). See [Creator](docs/CREATOR.md) and [Contact](docs/CONTACT.md).

## Attribution
Every deployment must visibly display **Powered by Coffee Feedback Intelligence**. See [Branding](docs/BRANDING.md) and [License](LICENSE).

## Our philosophy | فلسفتنا

**Grow Business. Empower People. | نُنمّي الأعمال، ونُمكّن الإنسان.**

We build intelligence to improve quality, unlock new revenue, empower teams and enable sustainable growth — not to promote layoffs. نؤمن بأن الطريق الأفضل لزيادة الأرباح هو صناعة المزيد من الفرص، لا الاستغناء عن الإنسان.

[Brand DNA](docs/brand/BRAND_DNA.md) · [Arabic-first design principles](docs/brand/DESIGN_PRINCIPLES.md) · [Manifesto](docs/product/RAFIQ_MANIFESTO.md)
