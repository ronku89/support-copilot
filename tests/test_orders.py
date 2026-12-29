from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import tenant_session
from app.services import orders as orders_service


def _session(tenant_id):
    return tenant_session(tenant_id)


def test_list_orders_for_user(support_data):
    with _session(support_data.tenant_id) as s:
        result = orders_service.list_orders_for_user(
            s, support_data.tenant_id, support_data.id
        )
    numbers = {o["order_number"] for o in result}
    assert "TEST-1001" in numbers
    assert "TEST-1003" in numbers
    assert "TEST-1006" in numbers
    assert "TEST-1007" in numbers
    assert "TEST-1002" not in numbers  # another customer's order


def test_list_orders_excludes_other_tenant(support_data):
    with _session(support_data.tenant_id) as s:
        result = orders_service.list_orders_for_user(
            s, support_data.tenant_id, support_data.id
        )
    numbers = {o["order_number"] for o in result}
    assert "FOREIGN-1001" not in numbers


def test_get_own_order(support_data):
    with _session(support_data.tenant_id) as s:
        result = orders_service.get_order_for_user(
            s, support_data.tenant_id, support_data.id, support_data.order_id
        )
    assert result["order_number"] == "TEST-1001"
    assert result["status"] == "shipped"
    assert len(result["items"]) == 2
    skus = {i["sku"] for i in result["items"]}
    assert skus == {"WID-A", "GAD-B"}


def test_get_order_wrong_customer(support_data):
    with _session(support_data.tenant_id) as s:
        with pytest.raises(orders_service.OrderNotFoundError):
            orders_service.get_order_for_user(
                s, support_data.tenant_id, support_data.id, support_data.other_order_id
            )


def test_get_order_other_tenant(support_data):
    with _session(support_data.tenant_id) as s:
        with pytest.raises(orders_service.OrderNotFoundError):
            orders_service.get_order_for_user(
                s, support_data.tenant_id, support_data.id, support_data.foreign_order_id
            )


def test_get_missing_order(support_data):
    with _session(support_data.tenant_id) as s:
        with pytest.raises(orders_service.OrderNotFoundError):
            orders_service.get_order_for_user(
                s, support_data.tenant_id, support_data.id, uuid4()
            )


def test_list_limit_offset(support_data):
    with _session(support_data.tenant_id) as s:
        all_orders = orders_service.list_orders_for_user(
            s, support_data.tenant_id, support_data.id
        )
        limited = orders_service.list_orders_for_user(
            s, support_data.tenant_id, support_data.id, limit=2
        )
    assert len(limited) == 2
    assert len(all_orders) >= 2
