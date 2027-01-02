"""Shared seed helpers: _ensure_* idempotent helpers, cleanup, guards."""

from sqlalchemy import delete, select, text

from app.db.models import (
    AuditLog,
    Brand,
    CaseMessage,
    Category,
    Conversation,
    Customer,
    Document,
    Chunk,
    Inventory,
    Location,
    Message,
    Order,
    OrderItem,
    Payment,
    Product,
    RefundRequest,
    Shipment,
    ShipmentEvent,
    ShipmentItem,
    SupportCase,
    Tenant,
    User,
)


def ensure_tenant(session, slug, name, refund_window_days, refund_agent_limit):
    tenant = session.scalar(select(Tenant).where(Tenant.slug == slug))
    if tenant is None:
        tenant = Tenant(
            name=name, slug=slug,
            refund_window_days=refund_window_days,
            refund_agent_limit=refund_agent_limit,
        )
        session.add(tenant)
    else:
        tenant.name = name
        tenant.refund_window_days = refund_window_days
        tenant.refund_agent_limit = refund_agent_limit
    session.flush()
    return tenant


def ensure_user(session, tenant, email, role, password_hash, customer_type=None):
    if role == "customer" and customer_type is None:
        customer_type = "retail"
    if role != "customer":
        customer_type = None

    user = session.scalar(
        select(User).where(User.tenant_id == tenant.id, User.email == email)
    )
    if user is None:
        user = User(
            tenant_id=tenant.id, email=email,
            password_hash=password_hash, role=role,
            customer_type=customer_type,
        )
        session.add(user)
        session.flush()
    else:
        user.password_hash = password_hash
        user.role = role
        user.customer_type = customer_type

    if role == "customer":
        customer = None
        if user.customer_id is not None:
            customer = session.scalar(
                select(Customer).where(
                    Customer.tenant_id == tenant.id,
                    Customer.id == user.customer_id,
                )
            )

        if customer is None:
            customer = Customer(
                tenant_id=tenant.id,
                customer_number=f"SEED-{email}",
                display_name=None,
                customer_type=customer_type,
            )
            session.add(customer)
            session.flush()
            user.customer_id = customer.id
        else:
            customer.customer_type = customer_type
    else:
        user.customer_id = None

    session.flush()
    return user


def assert_seed_role(session):
    row = session.execute(
        text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")
    ).scalar()
    if not row:
        raise SystemExit(
            "Seed requires a role with SUPERUSER or BYPASSRLS "
            "(e.g. copilot_owner). Current role cannot bypass RLS."
        )


def ensure_category(session, tenant, name, slug, parent):
    cat = session.scalar(
        select(Category).where(Category.tenant_id == tenant.id, Category.slug == slug)
    )
    if cat is None:
        cat = Category(
            tenant_id=tenant.id, name=name, slug=slug,
            parent_id=parent.id if parent else None,
        )
        session.add(cat)
    else:
        cat.name = name
        cat.parent_id = parent.id if parent else None
    session.flush()
    return cat


def ensure_brand(session, tenant, name, slug):
    brand = session.scalar(
        select(Brand).where(Brand.tenant_id == tenant.id, Brand.slug == slug)
    )
    if brand is None:
        brand = Brand(tenant_id=tenant.id, name=name, slug=slug)
        session.add(brand)
    else:
        brand.name = name
    session.flush()
    return brand


def ensure_location(session, tenant, name, kind, city, state):
    loc = session.scalar(
        select(Location).where(Location.tenant_id == tenant.id, Location.name == name)
    )
    if loc is None:
        loc = Location(
            tenant_id=tenant.id, name=name, kind=kind,
            city=city, state=state, country="US",
        )
        session.add(loc)
    else:
        loc.kind = kind
        loc.city = city
        loc.state = state
    session.flush()
    return loc


def ensure_product(session, tenant, sku, name, brand, category, price, description=None):
    prod = session.scalar(
        select(Product).where(Product.tenant_id == tenant.id, Product.sku == sku)
    )
    if prod is None:
        prod = Product(
            tenant_id=tenant.id, sku=sku, name=name,
            brand_id=brand.id if brand else None,
            category_id=category.id,
            description=description,
            unit_price=price, currency="USD", is_active=True,
        )
        session.add(prod)
    else:
        prod.name = name
        prod.brand_id = brand.id if brand else None
        prod.category_id = category.id
        prod.unit_price = price
    session.flush()
    return prod


def ensure_inventory(session, tenant, product, location, qty):
    inv = session.scalar(
        select(Inventory).where(
            Inventory.tenant_id == tenant.id,
            Inventory.product_id == product.id,
            Inventory.location_id == location.id,
        )
    )
    if inv is None:
        session.add(Inventory(
            tenant_id=tenant.id, product_id=product.id,
            location_id=location.id, quantity=qty,
        ))
    else:
        inv.quantity = qty
    session.flush()


def ensure_order(session, tenant, customer, spec):
    customer_id = customer.customer_id
    if customer_id is None:
        raise ValueError(f"Seed customer user {customer.email} has no customer identity")

    order = session.scalar(
        select(Order).where(
            Order.tenant_id == tenant.id,
            Order.order_number == spec["order_number"],
        )
    )
    if order is None:
        order = Order(
            tenant_id=tenant.id, customer_id=customer_id,
            order_number=spec["order_number"], status=spec["status"],
            delivered_at=spec.get("delivered_at"), amount=spec["amount"],
            channel=spec.get("channel", "online"),
            location_id=spec.get("location_id"),
        )
        session.add(order)
    else:
        order.customer_id = customer_id
        order.status = spec["status"]
        order.amount = spec["amount"]
        order.delivered_at = spec.get("delivered_at")
        order.channel = spec.get("channel", "online")
        order.location_id = spec.get("location_id")
    session.flush()
    return order


def ensure_order_items(session, tenant, order, item_specs):
    items = {}
    for spec in item_specs:
        item = session.scalar(
            select(OrderItem).where(
                OrderItem.tenant_id == tenant.id,
                OrderItem.order_id == order.id,
                OrderItem.sku == spec["sku"],
            )
        )
        if item is None:
            item = OrderItem(
                tenant_id=tenant.id, order_id=order.id,
                product_id=spec.get("product_id"),
                product_name=spec["product_name"], sku=spec["sku"],
                quantity=spec["quantity"], unit_price=spec["unit_price"],
                line_total=spec["line_total"], currency="USD",
            )
            session.add(item)
        else:
            item.product_id = spec.get("product_id")
            item.product_name = spec["product_name"]
            item.quantity = spec["quantity"]
            item.unit_price = spec["unit_price"]
            item.line_total = spec["line_total"]
        session.flush()
        items[spec["sku"]] = item
    return items


def ensure_shipment(session, tenant, order, spec):
    shipment = session.scalar(
        select(Shipment).where(
            Shipment.tenant_id == tenant.id,
            Shipment.tracking_number == spec["tracking_number"],
        )
    )
    if shipment is None:
        shipment = Shipment(
            tenant_id=tenant.id, order_id=order.id,
            carrier=spec["carrier"], tracking_number=spec["tracking_number"],
            status=spec["status"],
            shipped_at=spec.get("shipped_at"),
            estimated_delivery_at=spec.get("estimated_delivery_at"),
            delivered_at=spec.get("delivered_at"),
        )
        session.add(shipment)
    else:
        shipment.order_id = order.id
        shipment.carrier = spec["carrier"]
        shipment.status = spec["status"]
        shipment.shipped_at = spec.get("shipped_at")
        shipment.estimated_delivery_at = spec.get("estimated_delivery_at")
        shipment.delivered_at = spec.get("delivered_at")
    session.flush()
    return shipment


def ensure_shipment_items(session, tenant, shipment, order, item_specs, order_items):
    for spec in item_specs:
        order_item = order_items[spec["sku"]]
        existing = session.scalar(
            select(ShipmentItem).where(
                ShipmentItem.tenant_id == tenant.id,
                ShipmentItem.shipment_id == shipment.id,
                ShipmentItem.order_item_id == order_item.id,
            )
        )
        if existing is None:
            session.add(ShipmentItem(
                tenant_id=tenant.id, order_id=order.id,
                shipment_id=shipment.id, order_item_id=order_item.id,
                shipped_quantity=spec["shipped_quantity"],
                delivered_quantity=spec.get("delivered_quantity", 0),
            ))
        else:
            existing.shipped_quantity = spec["shipped_quantity"]
            existing.delivered_quantity = spec.get("delivered_quantity", 0)
    session.flush()


def ensure_shipment_events(session, tenant, shipment, event_specs):
    for spec in event_specs:
        existing = session.scalar(
            select(ShipmentEvent).where(
                ShipmentEvent.tenant_id == tenant.id,
                ShipmentEvent.shipment_id == shipment.id,
                ShipmentEvent.event_type == spec["event_type"],
                ShipmentEvent.occurred_at == spec["occurred_at"],
            )
        )
        if existing is None:
            session.add(ShipmentEvent(
                tenant_id=tenant.id, shipment_id=shipment.id,
                event_type=spec["event_type"],
                description=spec.get("description"),
                location=spec.get("location"),
                occurred_at=spec["occurred_at"],
            ))
        else:
            existing.description = spec.get("description")
            existing.location = spec.get("location")
    session.flush()


def ensure_payment(session, tenant, order, method, status, processed_at):
    existing = session.scalar(
        select(Payment).where(
            Payment.tenant_id == tenant.id,
            Payment.order_id == order.id,
            Payment.method == method,
        )
    )
    if existing is None:
        session.add(Payment(
            tenant_id=tenant.id, order_id=order.id,
            method=method, amount=order.amount, currency="USD",
            status=status, processed_at=processed_at,
        ))
    else:
        existing.status = status
        existing.processed_at = processed_at
        existing.amount = order.amount
    session.flush()


def ensure_refund(session, tenant, order, requested_by, reason, amount, status):
    if requested_by.customer_id is None:
        raise ValueError(
            f"Refund actor {requested_by.email} has no customer identity"
        )
    if requested_by.tenant_id != tenant.id or order.tenant_id != tenant.id:
        raise ValueError("Refund order and actor must belong to the seed tenant")
    if requested_by.customer_id != order.customer_id:
        raise ValueError("Refund actor must belong to the order's customer")

    existing = session.scalar(
        select(RefundRequest).where(
            RefundRequest.tenant_id == tenant.id,
            RefundRequest.order_id == order.id,
            RefundRequest.status.in_(("pending", "approved")),
        )
    )
    if existing is not None:
        return existing
    refund = RefundRequest(
        tenant_id=tenant.id, order_id=order.id,
        requested_by=requested_by.id, amount=amount,
        reason=reason, status=status,
    )
    session.add(refund)
    session.flush()
    return refund


def ensure_case(session, tenant, customer, order, subject, description, status, priority):
    customer_id = customer.customer_id
    if customer_id is None:
        raise ValueError(f"Seed customer user {customer.email} has no customer identity")
    if customer.tenant_id != tenant.id:
        raise ValueError("Case customer must belong to the seed tenant")
    if order is not None:
        if order.tenant_id != tenant.id:
            raise ValueError("Case order must belong to the seed tenant")
        if order.customer_id != customer_id:
            raise ValueError("Case customer must own the linked order")

    existing = session.scalar(
        select(SupportCase).where(
            SupportCase.tenant_id == tenant.id,
            SupportCase.customer_id == customer_id,
            SupportCase.subject == subject,
        )
    )
    if existing is not None:
        return existing
    case = SupportCase(
        tenant_id=tenant.id, case_number=f"CASE-{session.query(SupportCase).count() + 1000}",
        customer_id=customer_id,
        order_id=order.id if order else None,
        subject=subject, description=description,
        status=status, priority=priority,
    )
    session.add(case)
    session.flush()
    return case


def ensure_case_message(session, tenant, case, sender, body, is_internal=False):
    existing = session.scalar(
        select(CaseMessage).where(
            CaseMessage.tenant_id == tenant.id,
            CaseMessage.case_id == case.id,
            CaseMessage.sender_id == sender.id,
            CaseMessage.body == body,
        )
    )
    if existing is not None:
        return existing
    msg = CaseMessage(
        tenant_id=tenant.id, case_id=case.id,
        sender_id=sender.id, sender_role=sender.role,
        body=body, is_internal=is_internal,
    )
    session.add(msg)
    session.flush()
    return msg


def ensure_audit_log(session, tenant, user, action, details):
    existing = session.scalar(
        select(AuditLog).where(
            AuditLog.tenant_id == tenant.id,
            AuditLog.user_id == user.id if user else None,
            AuditLog.action == action,
        )
    )
    if existing is not None:
        return existing
    log = AuditLog(
        tenant_id=tenant.id, user_id=user.id if user else None,
        action=action, details=details,
    )
    session.add(log)
    session.flush()
    return log


def delete_asteron_data(session):
    """Delete all Asteron tenant data (for --reset)."""
    tenant = session.scalar(select(Tenant).where(Tenant.slug == "asteron"))
    if tenant is None:
        print("reset: asteron tenant not found, nothing to delete")
        return

    tid = tenant.id
    counts = {}
    # children first
    for model, name in [
        (CaseMessage, "case_messages"),
        (Payment, "payments"),
        (Inventory, "inventory"),
        (ShipmentEvent, "shipment_events"),
        (ShipmentItem, "shipment_items"),
        (SupportCase, "support_cases"),
        (Shipment, "shipments"),
        (OrderItem, "order_items"),
        (RefundRequest, "refund_requests"),
        (AuditLog, "audit_logs"),
        (Order, "orders"),
        (Product, "products"),
        (Category, "categories"),
        (Brand, "brands"),
        (Location, "locations"),
        (Chunk, "chunks"),
        (Document, "documents"),
        (Message, "messages"),
        (Conversation, "conversations"),
        (User, "users"),
        (Customer, "customers"),
    ]:
        n = session.execute(delete(model).where(model.tenant_id == tid)).rowcount
        counts[name] = n

    # checkpoint thread owners
    thread_ids = session.execute(
        text("SELECT thread_id FROM checkpoint_thread_owners WHERE tenant_id = :t"),
        {"t": tid},
    ).scalars().all()
    for table in ("checkpoint_writes", "checkpoint_blobs", "checkpoints"):
        for thread_id in thread_ids:
            session.execute(text(f"DELETE FROM {table} WHERE thread_id = :tid"), {"tid": thread_id})
    session.execute(text("DELETE FROM checkpoint_thread_owners WHERE tenant_id = :t"), {"t": tid})

    session.flush()
    print("reset: deleted Asteron rows:")
    for name, n in counts.items():
        print(f"  {name}: {n}")
