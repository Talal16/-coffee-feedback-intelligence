"""Reference specs for the generic runner. Adding a POS means adding a spec, not code."""

LOYVERSE_RECEIPTS = {
    "key": "loyverse",
    "base_url": "https://api.loyverse.com/v1.0",
    "list": {
        "path": "/receipts",
        "items_key": "receipts",
        "cursor_key": "cursor",
        "cursor_param": "cursor",
        "page_param": "limit",
        "page_size": 250,
        "max_pages": 40,
        "filters": {"since": "updated_at_min", "store_id": "store_id"},
    },
    "fields": {
        "external_id": {"path": "receipt_number", "required": True},
        "receipt_type": {"path": "receipt_type"},
        "total": {"path": "total_money", "transform": "number"},
        "occurred_at": {"path": "created_at", "transform": "iso_datetime"},
        "store_id": {"path": "store_id"},
        "cancelled": {"path": "cancelled_at", "transform": "is_set"},
    },
}
