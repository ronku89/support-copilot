
import pytest

from app.db.session import tenant_session
from app.services import shipments as shipments_service


def _session(tenant_id):
    return tenant_session(tenant_id)


def test_list_shipments_for_order(support_data):
    with _session(support_data.tenant_id) as s:
        result = shipments_service.list_shipments_for_order(
            s, support_data.tenant_id, support_data.customer_id, support_data.order_id
        )
    assert len(result) == 1
    assert result[0]["tracking_number"] == "TEST-TRK-1001"
    assert result[0]["status"] == "in_transit"


def test_list_shipments_partial_shipment(support_data):
    with _session(support_data.tenant_id) as s:
        result = shipments_service.list_shipments_for_order(
            s, support_data.tenant_id, support_data.customer_id, support_data.partial_ship_id
        )
    assert len(result) == 2
    tracking = {r["tracking_number"] for r in result}
    assert tracking == {"TEST-TRK-1006A", "TEST-TRK-1006B"}


def test_list_shipments_wrong_customer(support_data):
    with _session(support_data.tenant_id) as s:
        with pytest.raises(shipments_service.ShipmentNotFoundError):
            shipments_service.list_shipments_for_order(
                s, support_data.tenant_id, support_data.customer_id, support_data.other_order_id
            )


def test_list_shipments_other_tenant(support_data):
    with _session(support_data.tenant_id) as s:
        with pytest.raises(shipments_service.ShipmentNotFoundError):
            shipments_service.list_shipments_for_order(
                s, support_data.tenant_id, support_data.customer_id, support_data.foreign_order_id
            )


def test_get_shipment_detail(support_data):
    with _session(support_data.tenant_id) as s:
        result = shipments_service.get_shipment_for_user(
            s, support_data.tenant_id, support_data.customer_id, support_data.shipment_1001_id
        )
    assert result["tracking_number"] == "TEST-TRK-1001"
    assert len(result["items"]) == 2
    shipped = {i["shipped_quantity"] for i in result["items"]}
    assert shipped == {1, 2}


def test_get_shipment_wrong_customer(support_data):
    with _session(support_data.tenant_id) as s:
        with pytest.raises(shipments_service.ShipmentNotFoundError):
            shipments_service.get_shipment_for_user(
                s, support_data.tenant_id, support_data.customer_id, support_data.shipment_1002_id
            )


def test_get_shipment_other_tenant(support_data):
    with _session(support_data.tenant_id) as s:
        with pytest.raises(shipments_service.ShipmentNotFoundError):
            shipments_service.get_shipment_for_user(
                s, support_data.tenant_id, support_data.customer_id, support_data.shipment_foreign_id
            )


def test_get_shipment_events(support_data):
    with _session(support_data.tenant_id) as s:
        result = shipments_service.get_shipment_events_for_user(
            s, support_data.tenant_id, support_data.customer_id, support_data.shipment_1001_id
        )
    assert len(result) == 2
    assert [e["event_type"] for e in result] == ["picked_up", "in_transit"]


def test_events_chronological_order(support_data):
    with _session(support_data.tenant_id) as s:
        result = shipments_service.get_shipment_events_for_user(
            s, support_data.tenant_id, support_data.customer_id, support_data.shipment_1001_id
        )
    assert [e["event_type"] for e in result] == ["picked_up", "in_transit"]
    occurred = [e["occurred_at"] for e in result]
    assert occurred == sorted(occurred)


def test_events_wrong_customer(support_data):
    with _session(support_data.tenant_id) as s:
        with pytest.raises(shipments_service.ShipmentNotFoundError):
            shipments_service.get_shipment_events_for_user(
                s, support_data.tenant_id, support_data.customer_id, support_data.shipment_1002_id
            )


def test_find_shipment_by_tracking(support_data):
    with _session(support_data.tenant_id) as s:
        result = shipments_service.find_shipment_by_tracking(
            s, support_data.tenant_id, support_data.customer_id, "TEST-TRK-1001"
        )
    assert result["tracking_number"] == "TEST-TRK-1001"
    assert len(result["events"]) == 2


def test_tracking_wrong_customer(support_data):
    with _session(support_data.tenant_id) as s:
        with pytest.raises(shipments_service.ShipmentNotFoundError):
            shipments_service.find_shipment_by_tracking(
                s, support_data.tenant_id, support_data.customer_id, "TEST-TRK-1002"
            )


def test_tracking_other_tenant(support_data):
    with _session(support_data.tenant_id) as s:
        with pytest.raises(shipments_service.ShipmentNotFoundError):
            shipments_service.find_shipment_by_tracking(
                s, support_data.tenant_id, support_data.customer_id, "TEST-TRK-FOREIGN"
            )


def test_tracking_missing(support_data):
    with _session(support_data.tenant_id) as s:
        with pytest.raises(shipments_service.ShipmentNotFoundError):
            shipments_service.find_shipment_by_tracking(
                s, support_data.tenant_id, support_data.customer_id, "NO-SUCH-TRACKING"
            )


def test_partial_delivery(support_data):
    with _session(support_data.tenant_id) as s:
        result = shipments_service.get_shipment_for_user(
            s, support_data.tenant_id, support_data.customer_id, support_data.shipment_1007_id
        )
    assert len(result["items"]) == 1
    item = result["items"][0]
    assert item["shipped_quantity"] == 2
    assert item["delivered_quantity"] == 1


def test_partial_shipment_total_quantity(support_data):
    with _session(support_data.tenant_id) as s:
        order = None
        from app.services import orders as orders_service
        order = orders_service.get_order_for_user(
            s, support_data.tenant_id, support_data.customer_id, support_data.partial_ship_id
        )
        shipments = shipments_service.list_shipments_for_order(
            s, support_data.tenant_id, support_data.customer_id, support_data.partial_ship_id
        )
        shipped_by_sku = {}
        for sh in shipments:
            detail = shipments_service.get_shipment_for_user(
                s, support_data.tenant_id, support_data.customer_id, sh["id"]
            )
            for si in detail["items"]:
                for oi in order["items"]:
                    if oi["id"] == si["order_item_id"]:
                        shipped_by_sku[oi["sku"]] = (
                            shipped_by_sku.get(oi["sku"], 0) + si["shipped_quantity"]
                        )
    ordered = {oi["sku"]: oi["quantity"] for oi in order["items"]}
    assert shipped_by_sku == ordered

