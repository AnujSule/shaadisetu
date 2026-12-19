"""CLI for idempotent database migration and demo seed management.

Usage:
    python -m app.db.seed --seed 42
"""

import argparse
import json

from app.db import close_repository, get_repository
from app.services.demo_seed import DEFAULT_DEMO_SEED, seed_demo_wedding


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate database and seed demo wedding data.")
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_DEMO_SEED,
        help="Deterministic seed integer (default: 42).",
    )
    parser.add_argument(
        "--event-id",
        type=str,
        default=None,
        help="Optional existing event UUID to seed deterministically in place.",
    )
    args = parser.parse_args()

    try:
        repo = get_repository()
        result = seed_demo_wedding(repo, seed=args.seed, event_id=args.event_id)
        print(json.dumps(result.model_dump(mode="json"), indent=2))
        return 0
    finally:
        close_repository()


if __name__ == "__main__":
    raise SystemExit(main())
