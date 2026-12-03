# Security Threat Model

Baseline against OWASP Top 10:2025, API Security Top 10, and LLM application risks; this is not a certification claim.

Controls: secure sessions/OAuth/MFA and revocation; tenant-scoped RBAC and deny-by-default; TLS/encryption/secret manager; validation and parameterized queries; rate limits/idempotency; CORS/CSRF; SSRF and upload defenses; signed webhook/replay protection; pinned dependencies/SBOM/vulnerability/secret/container scans; redacted audit logs; backups/restore; incident response.

LLM controls: prompt-injection isolation, tool allowlists, no arbitrary SQL/shell, approval gates, output validation. Tests: tenant isolation, IDOR, SSRF, XSS, SQLi, CSRF, upload validation, webhook replay, secret leakage, prompt injection, backup restore, tool authorization. Never claim OWASP-compliant without evidence.