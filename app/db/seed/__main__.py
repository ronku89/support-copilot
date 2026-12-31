"""CLI: python -m app.db.seed."""
import argparse
import random
from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hasher
from app.db.seed import common as c
from app.db.seed.large import seed_large
from app.db.seed.small import seed_small


def seed_data(profile="small", seed=42, ref_date=None, reset=False):
    if not settings.seed_password:
        raise SystemExit("Set SEED_PASSWORD in .env")
    password_hash = hasher.hash(settings.seed_password)
    rng = random.Random(seed)
    if ref_date:
        ref = datetime.fromisoformat(ref_date).replace(tzinfo=timezone.utc)
    else:
        ref = (datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)
               if profile == "small" else datetime.now(timezone.utc))
    engine = create_engine(settings.database_url)
    try:
        with Session(engine) as session, session.begin():
            c.assert_seed_role(session)
            if reset:
                c.delete_asteron_data(session)
            if profile == "small":
                seed_small(session, ref, rng, password_hash)
            elif profile == "large":
                seed_large(session, ref, rng, password_hash)
            else:
                raise SystemExit(f"unknown profile: {profile}")
        print(f"Seed complete ({profile}).")
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description="Seed Asteron demo data")
    parser.add_argument("--profile", choices=["small", "large"], default="small")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--ref-date", default=None)
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if settings.app_env == "production" and not args.force:
        raise SystemExit("Refusing to seed in production. Pass --force to override.")
    seed_data(profile=args.profile, seed=args.seed, ref_date=args.ref_date, reset=args.reset)


if __name__ == "__main__":
    main()
