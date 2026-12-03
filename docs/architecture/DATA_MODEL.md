# Logical Data Model

Every tenant-owned entity has tenant_id and database-enforced isolation.

Tenant; User/Membership/Role; Branch; Product; optional Customer with consent; Order; Feedback; immutable RawRecord; CollectionRun/Manifest; QualityResult/QuarantineRecord; AnalysisRun; Insight/EvidenceLink; Issue/Action/Assignment; Verification; Connector/CredentialReference; AuditEvent.

RawRecord preserves original payload, external ID, source/received timestamps, checksum, connector/version, permission scope, tenant, and storage pointer. Derived records link back to raw/source records. AnalysisRun records provider/model/version, prompt version, time window, idempotency key, token/cost data where available. Store secret references only, never raw provider credentials.