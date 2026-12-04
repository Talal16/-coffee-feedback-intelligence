# CFI Python SDK

A small synchronous Python client for the tenant-scoped Coffee Feedback Intelligence API.

## Install

From the repository root:

```bash
pip install ./sdk/python
```

Or from a local clone:

```bash
cd sdk/python
pip install .
```

## Quick start

```python
from cfi_client import CFIClient, CFIAPIError

with CFIClient(
    "https://your-cfi-host.example/api/v1",
    api_key="YOUR_TENANT_API_KEY",
) as cfi:
    result = cfi.create_feedback({
        "source": "pos",
        "external_id": "receipt-2026-0001",
        "rating": 5,
        "text": "Excellent cappuccino",
    })
    print(result)

    job = cfi.create_analysis_job()
    print(cfi.get_analysis_job(job["job_id"]))
```

## Available methods

- Feedback: `create_feedback`, `list_feedback`
- Analysis: `get_latest_insights`, `create_analysis_job`, `get_analysis_job`
- Customers and orders: `create_customer`, `list_customers`, `update_customer_consent`, `create_order`, `list_orders`
- Issues: `create_issue`, `list_issues`, `update_issue`
- Catalog: `create_branch`, `list_branches`, `create_product`, `list_products`
- Outbound webhooks: create/list/disable endpoints, inspect deliveries and retry a delivery

## Errors and retry behavior

HTTP errors raise `CFIAPIError`, which exposes `status_code`, `detail` and response `headers` (including `Retry-After` for rate limits). Network errors are raised by HTTPX.

The SDK deliberately does not automatically retry writes. Use stable source `external_id` values for feedback and stable external references for orders/customers. The API treats duplicate source events and order/customer external IDs according to their documented idempotency/conflict behavior. Do not blindly retry non-idempotent operations.

The SDK is synchronous and currently does not implement OAuth, automatic pagination, async transport, or provider-specific POS adapters. API keys must be kept server-side and must never be embedded in browser applications.
