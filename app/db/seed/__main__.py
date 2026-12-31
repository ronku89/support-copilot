"""CLI: python -m app.db.seed."""
import argparse
import random
from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hasher
from app.db.seed import common as c
from app.db.seed.large import consistency_report, seed_large
from app.db.seed.small import seed_small


def seed_data(profile="small", seed=42, ref_date=None, reset=False, scale=1.0):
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
                tenant_id = None
            elif profile == "large":
                tenant_id = seed_large(session, ref, rng, password_hash,
                                       scale=scale, seed=seed)
            else:
                raise SystemExit(f"unknown profile: {profile}")
            if profile == "large":
                report = consistency_report(session, tenant_id)
                print("Consistency report:")
                for k, v in report["counts"].items():
                    print(f"  {k}: {v}")
                print("Checks:")
                for k, v in report["checks"].items():
                    print(f"  {k}: {v}")
        print(f"Seed complete ({profile}, scale={scale}).")
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description="Seed Asteron demo data")
    parser.add_argument("--profile", choices=["small", "large"], default="small")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--ref-date", default=None)
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--scale", type=float, default=1.0,
                        help="Scale factor for large profile (0 < scale <= 1.0)")
    args = parser.parse_args()
    if settings.app_env == "production" and not args.force:
        raise SystemExit("Refusing to seed in production. Pass --force to override.")
    seed_data(profile=args.profile, seed=args.seed, ref_date=args.ref_date,
              reset=args.reset, scale=args.scale)


if __name__ == "__main__":
    main()
