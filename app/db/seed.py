from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hasher
from app.db.models import Order, Tenant, User

if not settings.seed_password:
    raise SystemExit("Set SEED_PASSWORD in .env")

with Session(create_engine(settings.database_url)) as s, s.begin():
    for slug in ["acme", "globex"]:
        if s.scalar(select(Tenant).where(Tenant.slug == slug)):
            continue
        tenant = Tenant(name=slug.title(), slug=slug)
        s.add(tenant)
        s.flush()
        users = {}
        for role in ["customer", "support_agent", "admin"]:
            users[role] = User(tenant_id=tenant.id, email=f"{role}@{slug}.com",
                               password_hash=hasher.hash(settings.seed_password),
                               role=role)
            s.add(users[role])
        s.flush()
        s.add(Order(tenant_id=tenant.id, customer_id=users["customer"].id,
                    order_number="ORD-1001", status="shipped", amount=1499))
print("Seed done")
