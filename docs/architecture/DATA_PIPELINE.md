# Strict Data Pipeline

1. Collection: discover and collect authorized data, preserve raw payload and provenance, create manifest. No interpretation.
2. Quality: validate schema, timestamps, source identity, duplicates, completeness, encoding, PII, tenant. Quarantine invalid records; do not invent values.
3. Analysis: validated records only; sentiment/topics/trends/anomalies/hypotheses with evidence, model/prompt version, confidence, time range.
4. Action: approved findings become owned tasks with deadlines, evidence, approval state.
5. Improvement: verify outcomes against defined measures; correlation is not causation.

Manifest includes source, scope, status, counts, failures, period, permission verification, metadata preservation, checkpoint, next sync, analysis_status=pending.

Dashboard open checks freshness and enqueues an idempotent background job if stale. Never call an LLM synchronously on every refresh. Use run keys, caching, incremental windows, concurrency locks, and budgets.