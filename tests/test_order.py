"""Tests for BA1 -- Order & Quotation (T20/T21).

Covers the controller workflow, quotation pricing delegation, order lifecycle, and the routes.
"""

from __future__ import annotations

import pytest

from smartfm.core.errors import ConflictError, NotFoundError, ValidationError
from smartfm.domain.enums import InvoiceStatus, OrderStatus, PaymentMethodType
from tests.conftest import make_address, make_cargo


@pytest.fixture
def orders(system):
    """The order controller wired to a temporary store."""
    return system.order_controller


class TestRequestQuotation:
    def test_request_quotation_success(self, orders, system):
        # Customer HCM-0001 exists in seed data
        cargo = make_cargo(weight_kg=100.0, volume_m3=0.5)
        quotation = orders.request_quotation("CUS-0001", cargo)

        assert quotation.id.startswith("QUO-")
        assert quotation.customer_id == "CUS-0001"
        assert quotation.estimated_cost_vnd > 0
        assert system.quotations.get(quotation.id) is not None

    def test_request_quotation_unknown_customer(self, orders):
        cargo = make_cargo()
        with pytest.raises(NotFoundError):
            orders.request_quotation("CUS-9999", cargo)

    def test_request_quotation_too_heavy_cargo(self, orders):
        cargo = make_cargo(weight_kg=999999.0, volume_m3=100.0)
        with pytest.raises(ValidationError):
            orders.request_quotation("CUS-0001", cargo)


class TestFindOrCreateCustomer:
    def test_returns_existing_customer_by_email(self, orders, system):
        # Read the address off the seed rather than hard-coding it: the point of the test is that
        # a matching email returns the existing record, not what that email happens to be.
        seeded = system.customers.get_or_raise("CUS-0001")
        before = system.customers.count()

        cust = orders.find_or_create_customer(
            company_name="Different Trading Name Ltd",
            contact_name="A Different Contact",
            email=seeded.email.upper(),  # matching is case-insensitive via Validator.email
            phone="+84 28 0000 0000",
            address=make_address(),
        )

        assert cust.id == seeded.id
        assert system.customers.count() == before, "a matched customer must not be duplicated"

    def test_creates_new_customer(self, orders, system):
        company_name = "New Company Ltd"
        contact_name = "New Contact"
        email = "new.contact@newcompany.vn"
        phone = "+84 999 999 999"
        address = make_address()

        before = system.customers.count()
        cust = orders.find_or_create_customer(company_name, contact_name, email, phone, address)
        assert cust.id.startswith("CUS-")
        assert system.customers.count() == before + 1
        assert system.customers.get(cust.id) is not None


class TestPlaceOrder:
    def test_place_draft_order_success(self, orders, system):
        cargo = make_cargo()
        pickup = make_address("1 Pickup St")
        delivery = make_address("2 Delivery St")

        order = orders.place_order(
            customer_id="CUS-0001",
            branch_id="BRN-0001",
            cargo=cargo,
            pickup_address=pickup,
            delivery_address=delivery,
            handled_by_user_id="USR-0001",
        )

        assert order.id.startswith("ORD-")
        assert order.status is OrderStatus.DRAFT
        assert order.quotation_id is None
        assert system.orders.get(order.id) is not None

    def test_place_quoted_order_success(self, orders, system):
        # Seed quotation QUO-0001 belongs to CUS-0001 in seed data
        cargo = make_cargo()
        pickup = make_address("1 Pickup St")
        delivery = make_address("2 Delivery St")

        order = orders.place_order(
            customer_id="CUS-0001",
            branch_id="BRN-0001",
            cargo=cargo,
            pickup_address=pickup,
            delivery_address=delivery,
            handled_by_user_id="USR-0001",
            quotation_id="QUO-0001",
        )

        assert order.status is OrderStatus.QUOTED
        assert order.quotation_id == "QUO-0001"

    def test_place_order_unknown_customer(self, orders):
        cargo = make_cargo()
        with pytest.raises(NotFoundError):
            orders.place_order(
                customer_id="CUS-9999",
                branch_id="BRN-0001",
                cargo=cargo,
                pickup_address=make_address(),
                delivery_address=make_address(),
                handled_by_user_id="USR-0001",
            )


class TestConfirmOrder:
    def test_confirm_order_success(self, orders, system):
        # We need an order in QUOTED status
        cargo = make_cargo()
        pickup = make_address("1 Pickup St")
        delivery = make_address("2 Delivery St")
        order = orders.place_order(
            customer_id="CUS-0001",
            branch_id="BRN-0001",
            cargo=cargo,
            pickup_address=pickup,
            delivery_address=delivery,
            handled_by_user_id="USR-0001",
            quotation_id="QUO-0001",
        )

        invoice = orders.confirm_order(order.id)
        assert invoice.id.startswith("INV-")
        assert invoice.order_id == order.id
        assert invoice.billed_amount_vnd > 0
        assert system.invoices.get(invoice.id) is not None

        # Check order status updated
        assert orders.get_order(order.id).status is OrderStatus.CONFIRMED
        assert orders.get_order(order.id).invoice_id == invoice.id

    def test_cannot_confirm_draft_order(self, orders, system):
        cargo = make_cargo()
        order = orders.place_order(
            customer_id="CUS-0001",
            branch_id="BRN-0001",
            cargo=cargo,
            pickup_address=make_address(),
            delivery_address=make_address(),
            handled_by_user_id="USR-0001",
        )

        with pytest.raises(ConflictError):
            orders.confirm_order(order.id)


class TestUpdateOrderCargo:
    def test_update_order_cargo_success(self, orders, system):
        cargo = make_cargo(weight_kg=100.0)
        order = orders.place_order(
            customer_id="CUS-0001",
            branch_id="BRN-0001",
            cargo=cargo,
            pickup_address=make_address(),
            delivery_address=make_address(),
            handled_by_user_id="USR-0001",
            quotation_id="QUO-0001",
        )
        assert order.status is OrderStatus.QUOTED

        new_cargo = make_cargo(weight_kg=200.0)
        updated = orders.update_order_cargo(order.id, new_cargo)

        assert updated.cargo.weight_kg == 200.0
        assert updated.status is OrderStatus.DRAFT
        assert updated.quotation_id is None

    def test_cannot_update_cargo_after_confirmation(self, orders):
        cargo = make_cargo()
        order = orders.place_order(
            customer_id="CUS-0001",
            branch_id="BRN-0001",
            cargo=cargo,
            pickup_address=make_address(),
            delivery_address=make_address(),
            handled_by_user_id="USR-0001",
            quotation_id="QUO-0001",
        )
        orders.confirm_order(order.id)

        new_cargo = make_cargo(weight_kg=200.0)
        with pytest.raises(ConflictError):
            orders.update_order_cargo(order.id, new_cargo)


class TestCancelOrder:
    def test_cancel_quoted_order_success(self, orders, system):
        cargo = make_cargo()
        order = orders.place_order(
            customer_id="CUS-0001",
            branch_id="BRN-0001",
            cargo=cargo,
            pickup_address=make_address(),
            delivery_address=make_address(),
            handled_by_user_id="USR-0001",
            quotation_id="QUO-0001",
        )
        cancelled = orders.cancel_order(order.id)
        assert cancelled.status is OrderStatus.CANCELLED

    def test_cancel_confirmed_order_cancels_invoice(self, orders, system):
        cargo = make_cargo()
        order = orders.place_order(
            customer_id="CUS-0001",
            branch_id="BRN-0001",
            cargo=cargo,
            pickup_address=make_address(),
            delivery_address=make_address(),
            handled_by_user_id="USR-0001",
            quotation_id="QUO-0001",
        )
        invoice = orders.confirm_order(order.id)

        cancelled = orders.cancel_order(order.id)
        assert cancelled.status is OrderStatus.CANCELLED
        assert system.invoices.get(invoice.id).status is InvoiceStatus.CANCELLED

    def test_cannot_cancel_part_paid_invoice_order(self, orders, system):
        cargo = make_cargo()
        order = orders.place_order(
            customer_id="CUS-0001",
            branch_id="BRN-0001",
            cargo=cargo,
            pickup_address=make_address(),
            delivery_address=make_address(),
            handled_by_user_id="USR-0001",
            quotation_id="QUO-0001",
        )
        invoice = orders.confirm_order(order.id)

        # Process a partial payment
        system.payment_controller.process_payment(
            invoice.id, 50000.0, PaymentMethodType.CASH, {"received_by": "Manager"}
        )

        with pytest.raises(ConflictError):
            orders.cancel_order(order.id)


class TestQueries:
    def test_list_orders(self, orders):
        all_orders = orders.list_orders()
        assert len(all_orders) > 0
        hcm_orders = orders.list_orders("BRN-0001")
        assert len(hcm_orders) > 0

    def test_list_confirmed_unassigned(self, orders, system):
        cargo = make_cargo()
        order = orders.place_order(
            customer_id="CUS-0001",
            branch_id="BRN-0001",
            cargo=cargo,
            pickup_address=make_address(),
            delivery_address=make_address(),
            handled_by_user_id="USR-0001",
            quotation_id="QUO-0001",
        )
        orders.confirm_order(order.id)

        unassigned = orders.list_confirmed_unassigned("BRN-0001")
        assert order.id in [o.id for o in unassigned]


class TestOrderRoutes:
    def test_order_list_renders(self, signed_in_client):
        response = signed_in_client.get("/orders/")
        assert response.status_code == 200
        assert b"Orders" in response.data

    def test_order_detail_renders(self, signed_in_client):
        # ORD-0001 is seeded
        response = signed_in_client.get("/orders/ORD-0001")
        assert response.status_code == 200
        assert b"Order ORD-0001" in response.data

    def test_request_quotation_page_renders(self, signed_in_client):
        response = signed_in_client.get("/orders/quote")
        assert response.status_code == 200
        assert b"Request Quotation" in response.data

    def test_post_request_quotation_success(self, signed_in_client):
        response = signed_in_client.post(
            "/orders/quote",
            data={
                "company_name": "Test Co",
                "contact_name": "Test Contact",
                "email": "test@test.vn",
                "phone": "+84 900 000 000",
                "customer_street": "1 St",
                "customer_ward": "W",
                "customer_district": "D",
                "customer_city": "C",
                "cargo_description": "Shipment description",
                "cargo_weight": "500.0",
                "cargo_volume": "2.0",
                "cargo_quantity": "1",
            },
            follow_redirects=True,
        )
        assert response.status_code == 200
        assert b"Quotation generated successfully" in response.data

    def test_place_order_page_renders(self, signed_in_client):
        response = signed_in_client.get("/orders/create")
        assert response.status_code == 200
        assert b"Place Order" in response.data

    def test_post_place_order_success(self, signed_in_client):
        response = signed_in_client.post(
            "/orders/create",
            data={
                "company_name": "Test Co",
                "contact_name": "Test Contact",
                "email": "test@test.vn",
                "phone": "+84 900 000 000",
                "customer_street": "1 St",
                "customer_ward": "W",
                "customer_district": "D",
                "customer_city": "C",
                "cargo_description": "Shipment description",
                "cargo_weight": "500.0",
                "cargo_volume": "2.0",
                "cargo_quantity": "1",
                "pickup_street": "P St",
                "pickup_ward": "PW",
                "pickup_district": "PD",
                "pickup_city": "PC",
                "delivery_street": "D St",
                "delivery_ward": "DW",
                "delivery_district": "DD",
                "delivery_city": "DC",
            },
            follow_redirects=True,
        )
        assert response.status_code == 200
        assert b"placed successfully" in response.data
