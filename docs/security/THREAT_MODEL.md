# Security Threat Model

Baseline against OWASP Top 10:2025, API Security Top 10, and LLM application risks; this is not a certification claim.

Controls: secure sessions/OAuth/MFA and revocation; tenant-scoped RBAC and deny-by-default; TLS/encryption/secret manager; validation and parameterized queries; rate limits/idempotency; CORS/CSRF; SSRF and upload defenses; signed webhook/replay protection; pinned dependencies/SBOM/vulnerability/secret/container scans; redacted audit logs; backups/restore; incident response.

LLM controls: prompt-injection isolation, tool allowlists, no arbitrary SQL/shell, approval gates, output validation. Tests: tenant isolation, IDOR, SSRF, XSS, SQLi, CSRF, upload validation, webhook replay, secret leakage, prompt injection, backup restore, tool authorization. Never claim OWASP-compliant without evidence.

## Outbound webhook DNS rebinding

Outbound webhook delivery must pin the TCP destination to an IP address validated immediately before connection. Keep the original hostname for TLS SNI/certificate validation and the HTTP Host header. Reject a hostname if any DNS answer is non-global, do not follow redirects, and do not inherit environment proxies. See OUTBOUND_WEBHOOK_SSRF.md and PR #12 for implementation/tests. Network-level egress controls and staging verification remain required.
