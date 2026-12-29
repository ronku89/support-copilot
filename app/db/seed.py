from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hasher
from app.db.models import Order, Tenant, User

if not settings.seed_password:
    raise SystemExit("Set SEED_PASSWORD in .env")

with Session(create_engine(settings.database_url)) as s, s.begin():
    for slug in ["acme", "globex"]:
        tenant = s.scalar(select(Tenant).where(Tenant.slug == slug))

        if tenant is None:
            tenant = Tenant(
                name=slug.title(),
                slug=slug,
                refund_window_days=7 if slug == "acme" else 30,
            )
            s.add(tenant)
            s.flush()
        else:
            tenant.refund_window_days = 7 if slug == "acme" else 30

        users = {}
        for role in ["customer", "support_agent", "admin"]:
            user = s.scalar(
                select(User).where(
                    User.tenant_id == tenant.id,
                    User.role == role,
                )
            )

            if user is None:
                user = User(
                    tenant_id=tenant.id,
                    email=f"{role}@{slug}.com",
                    password_hash=hasher.hash(settings.seed_password),
                    role=role,
                )
                s.add(user)

            users[role] = user

        s.flush()

        existing_orders = set(
            s.scalars(
                select(Order.order_number).where(
                    Order.tenant_id == tenant.id
                )
            ).all()
        )

        if "ORD-1001" not in existing_orders:
            s.add(Order(
                tenant_id=tenant.id,
                customer_id=users["customer"].id,
                order_number="ORD-1001",
                status="shipped",
                amount=1499,
            ))

        if "ORD-1002" not in existing_orders:
            s.add(Order(
                tenant_id=tenant.id,
                customer_id=users["customer"].id,
                order_number="ORD-1002",
                status="delivered",
                delivered_at=datetime.now(timezone.utc) - timedelta(days=2),
                amount=999,
            ))

print("Seed done")
