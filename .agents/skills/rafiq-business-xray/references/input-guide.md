# Input guide

## feedback file
CSV UTF-8, Excel (`.xlsx`, first sheet, header in row 1) or `.txt` with one opinion per line (no rating or date). For CSV and Excel, save as CSV UTF-8 or Excel Workbook. Columns: `rating` (1 to 5) and `text`; at least one is needed. Optional: `id`, `branch`, `occurred_at` (YYYY-MM-DD).

## brief.json
Any text can be a plain string or `{"ar": "...", "en": "..."}`. Every fact, market statement, competitor and offer needs at least one source id.

```json
{
  "schema": 1,
  "language": "ar",
  "data_mode": "owner",
  "feedback_permission": true,
  "business": {
    "name": "My Cafe",
    "facts": [{"label": "Branches", "value": "2", "sources": ["owner"]}]
  },
  "market": [],
  "competitors": [
    {"name": "Example", "reason": "Same street and price level", "confirmed": false, "sources": ["site"],
     "offers": [{"text": "Student discount", "sources": ["site"]}]}
  ],
  "sources": [
    {"id": "owner", "title": "Told by the owner", "date": "2026-12-18"},
    {"id": "site", "title": "Example menu page", "url": "https://example.com/menu", "date": "2026-12-18"}
  ]
}
```

`data_mode` is `owner`, `synthetic` or `public`.

## What the thresholds mean
The customer voice needs 10 opinions and a topic needs 3 mentions. At 40% praise or less a topic is an improvement; at 60% or more it is a strength. Confidence is low under 30 opinions, moderate under 100, and higher from 100. These are working rules, not statistical proof.
