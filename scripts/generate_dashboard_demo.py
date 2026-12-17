"""Generate an explicitly synthetic, privacy-safe feedback CSV for dashboard review."""
import argparse
import csv
import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path


SAMPLES = [
    (2, "Queue was slow during the morning rush; waited 18 minutes"),
    (2, "Coffee arrived cold after a long wait at the counter"),
    (3, "The queue moved slowly but the barista was helpful"),
    (5, "Excellent espresso and friendly staff today"),
    (4, "Great cappuccino, comfortable seating and clean tables"),
    (3, "Croissant was fresh though the service took a while"),
    (1, "Order was missing the oat milk request and took too long"),
    (5, "Quick service and a delicious latte, will come back"),
    (4, "Nice atmosphere, music a little loud near the window"),
    (2, "Long wait for takeaway even when the cafe was quiet"),
    (5, "Staff remembered my order and the pastry was warm"),
    (3, "Good coffee, limited seating at lunchtime"),
]


def write_demo(path: Path, as_of: date, count: int = 96, seed: int = 24) -> None:
    rng = random.Random(seed)
    branches = ("branch-nasr-city", "branch-zamalek", "branch-new-cairo")
    products = ("product-latte", "product-croissant")
    now = datetime.combine(as_of, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=20)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("external_id", "rating", "text", "branch_id", "product_id", "occurred_at"))
        for index in range(count):
            rating, text = rng.choice(SAMPLES)
            age_days = rng.randrange(30)
            branch = branches[(index + (1 if age_days < 7 else 0)) % len(branches)]
            if age_days < 7 and branch == branches[0] and index % 3 == 0:
                rating, text = 2, "Morning queue moved slowly and coffee was cold"
            occurred_at = now - timedelta(days=age_days, hours=index % 12)
            writer.writerow((
                f"SYNTHETIC-RAF-{index + 1:04d}", rating, f"[SYNTHETIC DEMO] {text}", branch,
                products[index % len(products)], occurred_at.isoformat(),
            ))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("output/playwright/rafiq-synthetic-demo.csv"))
    parser.add_argument("--as-of", type=date.fromisoformat, default=datetime.now(timezone.utc).date())
    parser.add_argument("--count", type=int, default=96)
    parser.add_argument("--seed", type=int, default=24)
    args = parser.parse_args()
    if args.count < 1 or args.count > 10_000:
        parser.error("--count must be between 1 and 10,000")
    write_demo(args.output, args.as_of, args.count, args.seed)
    print(f"Wrote {args.count} explicitly synthetic feedback rows to {args.output}")


if __name__ == "__main__":
    main()
