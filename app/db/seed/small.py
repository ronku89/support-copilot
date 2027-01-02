"""Small Asteron dataset -- fast CI/tests friendly."""
import random
from datetime import datetime, timedelta
from decimal import Decimal

from app.db.seed import common as c

SMALL_CATEGORIES = [
    ("Electronics", "electronics", [
        ("Headphones", "headphones"), ("Laptops", "laptops"),
        ("Smartphones", "smartphones"), ("TVs", "tvs"),
    ]),
    ("Apparel", "apparel", [
        ("Menswear", "menswear"), ("Womenswear", "womenswear"),
    ]),
    ("Grocery", "grocery", [
        ("Snacks", "snacks"), ("Beverages", "beverages"),
    ]),
    ("Home & Kitchen", "home-kitchen", [
        ("Cookware", "cookware"), ("Bedding", "bedding"),
    ]),
    ("Toys", "toys", [
        ("Board Games", "board-games"), ("Plush Toys", "plush-toys"),
    ]),
    ("Office Supplies", "office-supplies", [
        ("Paper", "paper"), ("Writing", "writing"),
    ]),
    ("Sports", "sports", [
        ("Fitness", "fitness"), ("Outdoor", "outdoor"),
    ]),
    ("Beauty", "beauty", [
        ("Skincare", "skincare"), ("Haircare", "haircare"),
    ]),
]

SMALL_BRANDS = [
    ("Samsung", "samsung"), ("Apple", "apple"), ("Sony", "sony"),
    ("Bose", "bose"), ("LG", "lg"),
    ("Nike", "nike"), ("Adidas", "adidas"), ("Levis", "levis"),
    ("Kraft", "kraft"), ("Pepsi", "pepsi"),
    ("IKEA", "ikea"), ("Philips", "philips"),
    ("Hasbro", "hasbro"), ("Mattel", "mattel"),
    ("Faber-Castell", "faber-castell"),
]


def seed_small(session, ref_date: datetime, rng: random.Random, password_hash: str):
    ref = ref_date

    # --- tenant + users
    tenant = c.ensure_tenant(session, "asteron", "Asteron", 7, Decimal("500.00"))

    users = {}
    for i in range(1, 6):
        users[f"customer{i}"] = c.ensure_user(
            session, tenant, f"customer{i}@asteron.com", "customer", password_hash,
            customer_type="retail",
        )
    for i in range(1, 4):
        users[f"agent{i}"] = c.ensure_user(
            session, tenant, f"agent{i}@asteron.com", "support_agent", password_hash
        )
    users["lead"] = c.ensure_user(
        session, tenant, "lead@asteron.com", "support_lead", password_hash
    )
    users["admin"] = c.ensure_user(
        session, tenant, "admin@asteron.com", "admin", password_hash
    )

    # --- categories (8 top + 16 sub)
    cats = {}
    for top_name, top_slug, subs in SMALL_CATEGORIES:
        top = c.ensure_category(session, tenant, top_name, top_slug, None)
        cats[top_slug] = top
        for sub_name, sub_slug in subs:
            sub = c.ensure_category(session, tenant, sub_name, sub_slug, top)
            cats[sub_slug] = sub

    # --- brands
    brands = {}
    for b_name, b_slug in SMALL_BRANDS:
        brands[b_slug] = c.ensure_brand(session, tenant, b_name, b_slug)

    # --- locations (2 warehouses + 1 store)
    wh1 = c.ensure_location(session, tenant, "Newark NJ Warehouse", "warehouse", "Newark", "NJ")
    wh2 = c.ensure_location(session, tenant, "Dallas TX Warehouse", "warehouse", "Dallas", "TX")
    store1 = c.ensure_location(session, tenant, "Asteron Store Manhattan", "store", "New York", "NY")

    # --- products (40)
    product_specs = [
        ("Samsung 55in 4K TV", "tvs", "samsung", 499.99),
        ("Samsung Galaxy S24", "smartphones", "samsung", 899.99),
        ("Apple AirPods Pro", "headphones", "apple", 249.99),
        ("Apple MacBook Air M3", "laptops", "apple", 1099.99),
        ("Sony WH-1000XM5", "headphones", "sony", 349.99),
        ("Sony Bravia 65in TV", "tvs", "sony", 1299.99),
        ("Bose QuietComfort Ultra", "headphones", "bose", 429.99),
        ("LG OLED 55in", "tvs", "lg", 1499.99),
        ("LG Gram 14 Laptop", "laptops", "lg", 999.99),
        ("Nike Air Max 270", "menswear", "nike", 129.99),
        ("Nike Dri-FIT Hoodie", "menswear", "nike", 69.99),
        ("Adidas Ultraboost", "womenswear", "adidas", 139.99),
        ("Adidas Classic Tee", "menswear", "adidas", 29.99),
        ("Levis 501 Jeans", "menswear", "levis", 89.99),
        ("Levis Trucker Jacket", "womenswear", "levis", 119.99),
        ("Kraft Mac & Cheese 12pk", "snacks", "kraft", 15.99),
        ("Kraft BBQ Sauce", "snacks", "kraft", 7.99),
        ("Pepsi 24-pack Cans", "beverages", "pepsi", 12.99),
        ("Pepsi Zero Sugar 12pk", "beverages", "pepsi", 9.99),
        ("IKEA KALLAX Shelf", "cookware", "ikea", 79.99),
        ("IKEA MALM Bed Frame", "bedding", "ikea", 199.99),
        ("IKEA POÄNG Chair", "cookware", "ikea", 149.99),
        ("Philips Air Fryer", "cookware", "philips", 129.99),
        ("Philips Hue Smart Bulb", "cookware", "philips", 49.99),
        ("Hasbro Monopoly", "board-games", "hasbro", 24.99),
        ("Hasbro Nerf Blaster", "plush-toys", "hasbro", 34.99),
        ("Mattel Hot Wheels 10pk", "plush-toys", "mattel", 19.99),
        ("Mattel Barbie Doll", "plush-toys", "mattel", 29.99),
        ("Faber-Castell Pencils 12pk", "writing", "faber-castell", 6.99),
        ("Faber-Castell Sketch Set", "writing", "faber-castell", 14.99),
        ("Samsung 1TB SSD", "laptops", "samsung", 99.99),
        ("Sony Wireless Earbuds", "headphones", "sony", 149.99),
        ("Apple Watch Series 9", "smartphones", "apple", 399.99),
        ("Bose SoundLink Flex", "headphones", "bose", 149.99),
        ("LG 27in Monitor", "laptops", "lg", 199.99),
        ("Nike Running Shorts", "menswear", "nike", 39.99),
        ("Adidas Track Pants", "menswear", "adidas", 59.99),
        ("Kraft Chocolate Chips", "snacks", "kraft", 5.99),
        ("IKEA Duvet Cover", "bedding", "ikea", 39.99),
        ("Philips LED Floor Lamp", "cookware", "philips", 89.99),
    ]
    products = {}
    for idx, (name, cat_slug, brand_slug, price) in enumerate(product_specs, start=1):
        sku = f"AST-SKU-{idx:04d}"
        prod = c.ensure_product(
            session, tenant, sku, name,
            brands.get(brand_slug), cats[cat_slug], Decimal(str(price)),
            description=f"{name} - from {brand_slug}",
        )
        products[sku] = prod

    # --- inventory (~120)
    for idx, prod in enumerate(products.values(), start=1):
        c.ensure_inventory(session, tenant, prod, wh1, 100 + idx)
        c.ensure_inventory(session, tenant, prod, wh2, 50 + idx)
        c.ensure_inventory(session, tenant, prod, store1, 10 + (idx % 20))

    # --- orders (30)
    customer_keys = ["customer1", "customer2", "customer3", "customer4", "customer5"]
    product_list = list(products.values())
    orders = []

    for idx in range(1, 31):
        cust = users[customer_keys[idx % 5]]
        channel = "store" if idx > 25 else "online"
        location = store1 if channel == "store" else None

        if idx <= 10:
            status = "delivered"
            delivered_at = ref - timedelta(days=2 + (idx % 5))
        elif idx <= 15:
            status = "shipped"
            delivered_at = None
        elif idx <= 20:
            status = "in_transit"
            delivered_at = None
        elif idx <= 25:
            status = "delivered"
            delivered_at = ref - timedelta(days=10 + (idx % 5))
        else:
            status = "delivered"
            delivered_at = ref - timedelta(days=1)

        n_items = 2 + (idx % 2)
        chosen = [product_list[(idx * 3 + j) % len(product_list)] for j in range(n_items)]
        total = sum((p.unit_price * (1 + (idx + j) % 3)) for j, p in enumerate(chosen))
        order_num = f"AST-{1000 + idx}"
        order = c.ensure_order(session, tenant, cust, {
            "order_number": order_num, "status": status,
            "delivered_at": delivered_at, "amount": total,
            "channel": channel,
            "location_id": location.id if location else None,
        })
        item_specs = []
        for j, p in enumerate(chosen):
            qty = 1 + (idx + j) % 3
            item_specs.append({
                "product_id": p.id, "product_name": p.name, "sku": p.sku,
                "quantity": qty, "unit_price": p.unit_price,
                "line_total": p.unit_price * qty,
            })
        order_items = c.ensure_order_items(session, tenant, order, item_specs)
        orders.append((order, order_items, channel))

        method = rng.choice(["card", "paypal", "net30"] if channel == "online" else ["card", "store_credit"])
        c.ensure_payment(session, tenant, order, method, "succeeded", delivered_at or ref)

        if channel == "online":
            tracking = f"AST-TRK-{1000 + idx}"
            ship_status = status if status in ("shipped", "in_transit", "delivered") else "pending"
            ship = c.ensure_shipment(session, tenant, order, {
                "carrier": rng.choice(["UPS", "FedEx", "USPS"]),
                "tracking_number": tracking, "status": ship_status,
                "shipped_at": (delivered_at - timedelta(days=2)) if delivered_at else (ref - timedelta(days=1)),
                "estimated_delivery_at": (delivered_at + timedelta(days=1)) if delivered_at else (ref + timedelta(days=3)),
                "delivered_at": delivered_at,
            })
            c.ensure_shipment_items(
                session, tenant, ship, order,
                [{"sku": sku, "shipped_quantity": it.quantity,
                  "delivered_quantity": it.quantity if status == "delivered" else 0}
                 for sku, it in order_items.items()],
                order_items,
            )
            event_specs = [
                {"event_type": "picked_up", "description": "Package picked up",
                 "location": f"{ship.carrier} facility",
                 "occurred_at": (delivered_at - timedelta(days=2)) if delivered_at else (ref - timedelta(days=1))},
            ]
            if status in ("in_transit", "delivered"):
                event_specs.append({
                    "event_type": "in_transit", "description": "In transit",
                    "location": "Regional hub",
                    "occurred_at": (delivered_at - timedelta(days=1)) if delivered_at else ref,
                })
            if status == "delivered" and delivered_at:
                event_specs.append({
                    "event_type": "delivered", "description": "Delivered",
                    "location": "Customer address",
                    "occurred_at": delivered_at,
                })
            c.ensure_shipment_events(session, tenant, ship, event_specs)

    # --- refunds + edge cases
    cust1 = users["customer1"]
    day7_order = c.ensure_order(session, tenant, cust1, {
        "order_number": "AST-EDGE-DAY7", "status": "delivered",
        "delivered_at": ref - timedelta(days=7), "amount": Decimal("89.99"),
        "channel": "online",
    })
    c.ensure_order_items(session, tenant, day7_order, [{
        "product_id": product_list[0].id, "product_name": product_list[0].name,
        "sku": product_list[0].sku, "quantity": 1,
        "unit_price": Decimal("89.99"), "line_total": Decimal("89.99"),
    }])

    day8_order = c.ensure_order(session, tenant, cust1, {
        "order_number": "AST-EDGE-DAY8", "status": "delivered",
        "delivered_at": ref - timedelta(days=8), "amount": Decimal("89.99"),
        "channel": "online",
    })
    c.ensure_order_items(session, tenant, day8_order, [{
        "product_id": product_list[1].id, "product_name": product_list[1].name,
        "sku": product_list[1].sku, "quantity": 1,
        "unit_price": Decimal("89.99"), "line_total": Decimal("89.99"),
    }])

    overlimit_order = c.ensure_order(session, tenant, users["customer2"], {
        "order_number": "AST-EDGE-OVERLIMIT", "status": "delivered",
        "delivered_at": ref - timedelta(days=2), "amount": Decimal("1500.00"),
        "channel": "online",
    })
    c.ensure_order_items(session, tenant, overlimit_order, [{
        "product_id": product_list[4].id, "product_name": product_list[4].name,
        "sku": product_list[4].sku, "quantity": 2,
        "unit_price": Decimal("750.00"), "line_total": Decimal("1500.00"),
    }])
    c.ensure_refund(session, tenant, overlimit_order, users["customer2"],
                    "Damaged", Decimal("1500.00"), "pending")

    c.ensure_refund(session, tenant, orders[0][0], users[customer_keys[1]],
                    "Wrong item", orders[0][0].amount, "pending")

    cross_order = orders[1][0]
    c.ensure_refund(session, tenant, cross_order, users["customer3"],
                    "Damaged", cross_order.amount, "pending")

    # --- cases (5) + messages
    case_specs = [
        ("AST-1001 damaged in transit", "Box arrived crushed", orders[0][0], "open", "high"),
        ("Missing item in AST-1002", "Only 1 of 2 items arrived", orders[1][0], "in_progress", "normal"),
        ("Refund question for AST-1003", "When will refund process?", orders[2][0], "open", "normal"),
        ("Late delivery AST-1004", "Delivered 3 days late", orders[3][0], "resolved", "low"),
        ("Store pickup issue AST-1026", "Store could not find order", orders[25][0], "closed", "normal"),
    ]
    for subject, desc, order, status, priority in case_specs:
        case_customer = next(
            user for key, user in users.items()
            if key.startswith("customer") and user.customer_id == order.customer_id
        )
        case = c.ensure_case(
            session, tenant, case_customer, order,
            subject, desc, status, priority,
        )
        c.ensure_case_message(
            session, tenant, case, case_customer,
            "Opened this case, please help.",
        )
        c.ensure_case_message(
            session, tenant, case, users["agent1"],
            "Thanks, reviewing now.",
        )
        c.ensure_case_message(
            session, tenant, case, users["agent1"],
            "Internal note: check warehouse footage.",
            is_internal=True,
        )
        c.ensure_case_message(
            session, tenant, case, case_customer, "Any update?",
        )

    for i in range(20):
        c.ensure_audit_log(session, tenant, users["admin"], f"seed.audit.{i+1}", {"index": i + 1})
