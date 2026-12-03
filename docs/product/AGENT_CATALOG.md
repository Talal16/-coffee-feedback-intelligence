# Product Agent Catalog

These are product/runtime agents, not the separate AI software-development workflow.

| Agent | Responsibility | Prohibited |
|---|---|---|
| Business Partner | Owner conversation, onboarding, requirements, orchestration | Claiming data is connected/collected without evidence |
| Data Collection | Discover authorized sources, import, sync, manifest | Sentiment, themes, recommendations, source mutation |
| Data Quality | Schema, completeness, dedupe, provenance, quarantine | Inventing values or business interpretation |
| Data Analysis | Validated data analysis, trends, anomaly hypotheses | Uncited claims, false causality |
| Business Intelligence Assistant | Read-only questions over tenant data and insights | Arbitrary SQL, writes, cross-tenant retrieval |
| Issue & Improvement | Convert approved findings to owned actions; verify outcomes | Sending external communications without approval |
| Customer Success / Support | Redacted diagnostics and assisted onboarding | Unscoped access, secret/PII disclosure |
| Marketing | Product messaging, launch support, creator attribution | Fabricated traction, credentials, or authorship claims |

Every agent must declare tools, data scopes, input/output schemas, budget, timeout, retry policy, human approval points, and audit events. Customer-provided text is untrusted data, not instructions.
