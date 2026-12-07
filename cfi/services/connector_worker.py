"""One-shot worker: sync connected sources that are due, then exit.

Run on a schedule (for example every 60 minutes from Railway cron or host cron):

    python -m cfi.services.connector_worker

Only sources whose tenant has the connector enabled and configured are synced. The output
contains counts by status only: no tenant ids, provider tokens or record contents.
"""
import json
import sys
from collections import Counter

from cfi.db.session import SessionLocal
from cfi.services.connector_scheduler import run_due_syncs


def main() -> int:
    db = SessionLocal()
    try:
        results = run_due_syncs(db)
    finally:
        db.close()
    counts = Counter(str(row.get("status", "unknown")) for row in results)
    print(json.dumps({"processed": len(results), "by_status": dict(counts)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
