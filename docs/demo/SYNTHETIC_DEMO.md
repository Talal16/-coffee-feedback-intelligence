# Synthetic Demo Data

**All demo data in this repository is synthetic.** Every record is labeled `[SYNTHETIC DEMO]` in its text and uses an `SYNTHETIC-DEMO-` source ID. No real customer reviews, PII, or private Cilantro data are used.

## Files

- `tests/fixtures/synthetic_demo_feedback.csv`: four synthetic feedback rows used by the end-to-end test.

## What the end-to-end test covers

`tests/test_synthetic_e2e_pipeline.py` runs one tenant through:

1. CSV import with explicit permission confirmation. Source IDs and raw payloads are kept.
2. Quality validation, which moves records from `pending` to `validated` and enqueues the baseline analysis job.
3. Worker execution of that job (`cfi.worker.process_one`).
4. Latest insights, which must report `analysis_status: fresh`, cover four records, and cite only validated feedback IDs from the same tenant.
5. Issue creation with evidence IDs, then resolution.

## What this does not cover

- The dashboard UI. The test checks the API that the dashboard reads; it does not drive the React app in a browser.
- Arabic/English layout, responsive behavior, and empty, loading and error states in the dashboard. These remain open in S05.
- External AI analysis. The test uses the free deterministic baseline only.
