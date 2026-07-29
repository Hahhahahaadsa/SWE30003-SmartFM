"""Cross-area integration scenario tests (T31).

Covers the four verification scenarios end-to-end:

1. Quotation & Order Placement
2. Vehicle/Driver Assignment & Approval
3. Payment & Invoicing
4. Period Reporting & Statistics

**Two layers, deliberately kept apart.**

*Service layer* (`test_end_to_end_logistics_workflow`) drives the four controllers directly. It
proves the domain hand-offs: that confirming an order raises the invoice BA3 later settles, that
approving an assignment advances the order BA4 later reports on, and that the four areas share one
persisted state rather than four private ones.

*Web layer* (`TestWebScenario1..4`) drives the same four scenarios through the Flask test client,
using only the URLs and form field names the templates actually post, and choosing resources from
the `<option>` values the pages actually offer. It proves the seam T30 created: blueprint
registration, the `url_for` endpoint names the redirects depend on, the role guards, and that a
redirect out of one business area lands inside another.

Splitting them is the point. A failure in the first says the domain broke; a failure in the second
says the wiring broke. One combined test would report both as the same red line, and integration
defects are exactly the ones that are expensive to localise.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from smartfm.domain.enums import (
    AssignmentStatus,
    DriverStatus,
    InvoiceStatus,
    OrderStatus,
    PaymentMethodType,
    PaymentStatus,
    ShipmentStatus,
    VehicleStatus,
)
from smartfm.domain.value_objects import Schedule
from smartfm.services.smartfm_system import SmartFMSystem
from tests.conftest import at, make_address, make_cargo

MANAGER_ID = "USR-0004"  # hcm.manager, the seeded Branch Manager

#: The quoted price of the 800 kg / 4 m3 cargo used throughout, on the seeded VAN rate.
QUOTED_PRICE_VND = 1_750_000.0


# =============================================================================================
# Service-layer walkthrough -- the domain hand-offs
# =============================================================================================


def test_end_to_end_logistics_workflow(system):
    """Walks through the entire logistics lifecycle across all four business areas."""
    orders_ctrl = system.order_controller
    asg_ctrl = system.assignment_controller
    pay_ctrl = system.payment_controller
    rep_ctrl = system.reporting_controller

    # =========================================================================
    # SCENARIO 1: Order & Quotation
    # =========================================================================

    # 1. Customer contacts branch, requests quotation for a cargo
    customer_id = "CUS-0001"
    cargo = make_cargo(weight_kg=800.0, volume_m3=4.0)  # Fits a VAN
    quotation = orders_ctrl.request_quotation(customer_id, cargo)

    assert quotation.id.startswith("QUO-")
    assert quotation.estimated_cost_vnd == QUOTED_PRICE_VND  # calculated price
    assert quotation.vehicle_type.code == "VAN"

    # 2. Customer accepts quotation, place the order
    order = orders_ctrl.place_order(
        customer_id=customer_id,
        branch_id="BRN-0001",
        cargo=cargo,
        pickup_address=make_address("123 Pickup St"),
        delivery_address=make_address("456 Delivery St"),
        handled_by_user_id="USR-0001",
        quotation_id=quotation.id,
    )

    assert order.status is OrderStatus.QUOTED
    assert order.quotation_id == quotation.id

    # 3. Confirm order, raising the invoice
    invoice = orders_ctrl.confirm_order(order.id)

    assert invoice.id.startswith("INV-")
    assert invoice.order_id == order.id
    assert invoice.billed_amount_vnd == QUOTED_PRICE_VND
    assert invoice.status is InvoiceStatus.UNPAID
    assert orders_ctrl.get_order(order.id).status is OrderStatus.CONFIRMED

    # =========================================================================
    # SCENARIO 2: Vehicle & Driver Assignment
    # =========================================================================

    # 1. Staff searches for available resources matching the order's cargo at their branch
    available_vehicles = asg_ctrl.find_available_vehicles("BRN-0001", order.id)
    available_drivers = asg_ctrl.find_available_drivers("BRN-0001")

    assert len(available_vehicles) > 0
    assert len(available_drivers) > 0

    chosen_vehicle = available_vehicles[0]
    chosen_driver = available_drivers[0]

    # 2. Staff proposes the assignment (reserving resources)
    asg = asg_ctrl.create_assignment(
        order_id=order.id,
        vehicle_id=chosen_vehicle.id,
        driver_id=chosen_driver.id,
        requested_by_user_id="USR-0001",
    )

    assert asg.status is AssignmentStatus.PENDING_APPROVAL
    assert system.vehicles.get(chosen_vehicle.id).status is VehicleStatus.ASSIGNED
    assert system.drivers.get(chosen_driver.id).status is DriverStatus.ASSIGNED

    # 3. Manager approves the assignment and schedules the shipment
    schedule = Schedule(pickup_at=at(2, 8), delivery_at=at(2, 18))
    shipment = asg_ctrl.approve_assignment(
        assignment_id=asg.id,
        approver_user_id=MANAGER_ID,
        schedule=schedule,
    )

    assert shipment.id.startswith("SHP-")
    assert shipment.status is ShipmentStatus.SCHEDULED
    assert asg_ctrl.get_assignment(asg.id).status is AssignmentStatus.APPROVED
    assert orders_ctrl.get_order(order.id).status is OrderStatus.ASSIGNED

    # =========================================================================
    # SCENARIO 3: Payment & Invoicing
    # =========================================================================

    # 1. Customer settles the invoice (let's do full card payment)
    card_details = {
        "card_holder": "Tran Van A",
        "card_number": "4111111111111111",
        "expiry": "12/28",
    }
    payment = pay_ctrl.process_payment(
        invoice_id=invoice.id,
        amount_vnd=QUOTED_PRICE_VND,
        method_type=PaymentMethodType.CARD,
        details=card_details,
    )

    assert payment.is_successful
    assert payment.status is PaymentStatus.COMPLETED
    assert pay_ctrl.get_invoice(invoice.id).is_settled
    assert pay_ctrl.get_invoice(invoice.id).status is InvoiceStatus.PAID
    assert pay_ctrl.get_invoice(invoice.id).balance_vnd == 0.0

    # 2. Advance the shipment tracking status
    asg_ctrl.record_tracking_update(shipment.id, ShipmentStatus.PICKED_UP, "HCM Depot")
    asg_ctrl.record_tracking_update(shipment.id, ShipmentStatus.IN_TRANSIT, "Highway 1")
    asg_ctrl.record_tracking_update(shipment.id, ShipmentStatus.DELIVERED, "Warehouse B")

    assert system.shipments.get(shipment.id).status is ShipmentStatus.DELIVERED
    assert orders_ctrl.get_order(order.id).status is OrderStatus.DELIVERED

    # Resources are released
    assert system.vehicles.get(chosen_vehicle.id).status is VehicleStatus.AVAILABLE
    assert system.drivers.get(chosen_driver.id).status is DriverStatus.AVAILABLE

    # =========================================================================
    # SCENARIO 4: Reporting & Statistics
    # =========================================================================

    # The period must bracket the wall clock, not a fixed date: `at()` pins the *scheduled* times
    # so the assertions above are clock-independent, but `created_at` is stamped by the controller
    # from the real clock, and that is what the reports filter on.
    period_start = datetime.now() - timedelta(days=1)
    period_end = datetime.now() + timedelta(days=1)

    # 1. Compile shipment report
    ship_report = rep_ctrl.shipment_report(period_start, period_end)
    assert ship_report.totals["total_shipments"] >= 1
    assert ship_report.totals["delivered"] >= 1

    # 2. Compile financial report -- the money raised in scenario 1 and settled in scenario 3
    # must both appear, which is what proves the four areas share one persisted state.
    fin_report = rep_ctrl.financial_report(period_start, period_end)
    assert fin_report.totals["total_billed_vnd"] >= QUOTED_PRICE_VND
    assert fin_report.totals["total_received_vnd"] >= QUOTED_PRICE_VND

    # 3. Check the dashboard summary. `dashboard_summary` returns a plain dict, not a Report --
    # the tiles are a projection with no period, so it has no rows or totals to carry.
    dash = rep_ctrl.dashboard_summary(branch_id="BRN-0001")
    assert dash["active_shipments"] == 0, "the shipment was delivered, so none remain active"
    assert dash["pending_approvals"] == 0


# =============================================================================================
# Web-layer walkthrough -- the integration seam
# =============================================================================================

#: Matches the entity ids a `<select>` offers, e.g. `<option value="VEH-0003"`.
_OPTION_ID = re.compile(r'<option value="([A-Z]{3}-\d+)"')

#: Matches the "Place Order with this Quote" link the quotation result renders.
_PLACE_ORDER_LINK = re.compile(r'href="(/orders/create\?quotation_id=QUO-\d+)"')

#: The customer and cargo the web walkthrough submits, keyed exactly as the templates name them.
ORDER_FORM = {
    "company_name": "Scenario Trading Co.",
    "contact_name": "Le Thi Mai",
    "email": "mai@scenario.vn",
    "phone": "+84 901 234 567",
    "customer_street": "10 Le Loi",
    "customer_ward": "Ben Nghe",
    "customer_district": "District 1",
    "customer_city": "Ho Chi Minh City",
    "cargo_description": "Palletised electronics",
    "cargo_weight": "800",
    "cargo_volume": "4",
    "cargo_quantity": "1",
    "pickup_street": "12 Nguyen Hue",
    "pickup_ward": "Ben Nghe",
    "pickup_district": "District 1",
    "pickup_city": "Ho Chi Minh City",
    "delivery_street": "45 Vo Van Kiet",
    "delivery_ward": "Cau Kho",
    "delivery_district": "District 1",
    "delivery_city": "Ho Chi Minh City",
}


def redirect_target(response) -> str:
    """Return the path a 302 response points at, asserting that it *is* a redirect."""
    assert response.status_code == 302, f"expected a redirect, got {response.status_code}"
    return response.headers["Location"]


def id_from(location: str) -> str:
    """Return the trailing entity id of a redirect target such as `/orders/ORD-0007`."""
    return location.rsplit("/", 1)[-1]


def ids_offered(html: bytes, prefix: str) -> list[str]:
    """Return the entity ids of the given kind that a rendered form offers as choices.

    Reading the choices back out of the page, rather than asking the controller for them, is what
    makes this a walk-through: the test can only pick a vehicle the user could also have picked.
    """
    return [found for found in _OPTION_ID.findall(html.decode()) if found.startswith(prefix)]


def quote_then_place_order(client) -> str:
    """Price the cargo, follow the quotation's "place order" link, and submit. Returns the id.

    The quotation step is not optional dressing: `confirm_order` refuses an order with no
    quotation, because the invoice is raised from the quoted price. Skipping it would test a path
    the application does not actually support.
    """
    quoted = client.post("/orders/quote", data=ORDER_FORM)
    link = _PLACE_ORDER_LINK.search(quoted.data.decode())
    assert link, "the quotation result did not offer a link to place the order"

    prefilled = client.get(link.group(1))
    assert prefilled.status_code == 200

    placed = client.post(link.group(1), data=ORDER_FORM)
    return id_from(redirect_target(placed))


def place_confirmed_order(client) -> tuple[str, str]:
    """Drive BA1 through the web to a confirmed order, returning `(order_id, invoice_id)`.

    Shared setup for the later scenarios, which each need an order that has already reached the
    state their area starts from. Kept as a helper rather than a fixture so the scenario that is
    *about* order placement still performs every step itself and asserts on it.
    """
    order_id = quote_then_place_order(client)

    confirmed = client.post(f"/orders/{order_id}/confirm")
    invoice_id = id_from(redirect_target(confirmed))

    return order_id, invoice_id


def propose_assignment(client, order_id: str) -> str:
    """Pick the first vehicle and driver the assign form offers. Returns the assignment's id.

    Every helper asserts its own step. A setup step that fails quietly surfaces several lines later
    as an attribute error on `None`, which points at the wrong statement.
    """
    form = client.get(f"/assignments/{order_id}/assign")
    proposed = client.post(
        f"/assignments/{order_id}/assign",
        data={
            "vehicle_id": ids_offered(form.data, "VEH")[0],
            "driver_id": ids_offered(form.data, "DRV")[0],
        },
    )
    assert redirect_target(proposed).endswith("/assignments/queue")

    assignment = SmartFMSystem.instance().assignments.find_one(lambda a: a.order_id == order_id)
    assert assignment is not None, f"no assignment was created for {order_id}"
    return assignment.id


def approve_shipment_for(staff_client, manager_client, order_id: str) -> str:
    """Drive BA2 through the web from a confirmed order to a scheduled shipment.

    Two clients, because the two steps are deliberately two different people: staff propose,
    managers decide (A2 assumption A6).

    Returns the new shipment's id.
    """
    assignment_id = propose_assignment(staff_client, order_id)
    approved = manager_client.post(
        f"/assignments/assignment/{assignment_id}/approve",
        data={"pickup_at": "2026-08-02T08:00", "delivery_at": "2026-08-02T18:00"},
    )
    assert redirect_target(approved).endswith("/assignments/queue")

    shipment = SmartFMSystem.instance().shipments.find_one(lambda s: s.order_id == order_id)
    assert shipment is not None, f"approval of {assignment_id} created no shipment"
    return shipment.id


class TestWebScenario1OrderToInvoice:
    """Quotation -> order -> confirmation, and the hand-off into the payment area."""

    def test_quotation_form_prices_the_cargo(self, signed_in_client):
        response = signed_in_client.post("/orders/quote", data=ORDER_FORM)

        assert response.status_code == 200
        assert b"QUO-" in response.data

    def test_placing_an_order_lands_on_its_detail_page(self, signed_in_client):
        placed = signed_in_client.post("/orders/create", data=ORDER_FORM)
        order_id = id_from(redirect_target(placed))

        assert order_id.startswith("ORD-")
        detail = signed_in_client.get(f"/orders/{order_id}")
        assert detail.status_code == 200
        assert ORDER_FORM["company_name"].encode() in detail.data

    def test_order_placed_without_a_quotation_cannot_be_confirmed(self, signed_in_client):
        """The precondition of the whole BA1 -> BA3 hand-off: no quote, no invoice.

        `Invoice` is raised from the quoted price, so an order that skipped the quotation step has
        nothing to bill. The refusal is why every later scenario quotes first.
        """
        placed = signed_in_client.post("/orders/create", data=ORDER_FORM)
        unquoted_id = id_from(redirect_target(placed))

        response = signed_in_client.post(f"/orders/{unquoted_id}/confirm")

        assert redirect_target(response).endswith(f"/orders/{unquoted_id}")
        order = SmartFMSystem.instance().orders.get(unquoted_id)
        assert order.status is OrderStatus.DRAFT
        assert order.invoice_id is None

    def test_blank_required_field_is_rejected_without_creating_an_order(self, signed_in_client):
        """The rubric asks for a blank-field rejection; it must also leave no half-made order."""
        before = len(SmartFMSystem.instance().orders.list_all())
        response = signed_in_client.post(
            "/orders/create", data={**ORDER_FORM, "company_name": "   "}
        )

        assert response.status_code == 200, "the form is re-rendered, not redirected"
        assert b"cannot be blank" in response.data
        assert len(SmartFMSystem.instance().orders.list_all()) == before

    def test_confirming_an_order_hands_off_to_the_payment_area(self, signed_in_client):
        """The BA1 -> BA3 seam: confirmation raises an invoice and redirects into BA3's blueprint.

        A cross-blueprint `url_for` is precisely what integration breaks, and it breaks at run time
        rather than import time, so only a request can catch it.
        """
        order_id, invoice_id = place_confirmed_order(signed_in_client)

        assert invoice_id.startswith("INV-")
        invoice_page = signed_in_client.get(f"/payments/{invoice_id}")
        assert invoice_page.status_code == 200

        system = SmartFMSystem.instance()
        assert system.orders.get(order_id).status is OrderStatus.CONFIRMED
        assert system.invoices.get(invoice_id).order_id == order_id


class TestWebScenario2AssignmentToShipment:
    """Resource allocation, manager approval, and shipment tracking through the web."""

    def test_confirmed_order_reaches_the_assignment_queue(self, signed_in_client):
        """The BA1 -> BA2 seam. The areas never call each other; the queue is a repository query."""
        order_id, _ = place_confirmed_order(signed_in_client)

        queue = signed_in_client.get("/assignments/queue")

        assert queue.status_code == 200
        assert order_id.encode() in queue.data

    def test_assignment_reserves_the_vehicle_the_page_offered(self, signed_in_client):
        order_id, _ = place_confirmed_order(signed_in_client)

        form = signed_in_client.get(f"/assignments/{order_id}/assign")
        offered_vehicle = ids_offered(form.data, "VEH")[0]
        offered_driver = ids_offered(form.data, "DRV")[0]

        response = signed_in_client.post(
            f"/assignments/{order_id}/assign",
            data={"vehicle_id": offered_vehicle, "driver_id": offered_driver},
        )

        assert redirect_target(response).endswith("/assignments/queue")
        system = SmartFMSystem.instance()
        assert system.vehicles.get(offered_vehicle).status is VehicleStatus.ASSIGNED
        assert system.drivers.get(offered_driver).status is DriverStatus.ASSIGNED

    def test_branch_staff_may_not_approve_their_own_assignment(self, signed_in_client):
        """A2 assumption A6, enforced through the web.

        Proposing and deciding must stay separate people. The refusal has to be visible as a 403,
        not merely as an unchanged record: this test originally failed with a 200, because the
        route relied on the entity guard alone and its own `except DomainError` swallowed the
        refusal into a re-rendered form. Both halves are asserted so neither can be dropped.
        """
        order_id, _ = place_confirmed_order(signed_in_client)
        assignment_id = propose_assignment(signed_in_client, order_id)

        response = signed_in_client.post(
            f"/assignments/assignment/{assignment_id}/approve",
            data={"pickup_at": "2026-08-02T08:00", "delivery_at": "2026-08-02T18:00"},
        )

        assert response.status_code == 403
        assert (
            SmartFMSystem.instance().assignments.get(assignment_id).status
            is AssignmentStatus.PENDING_APPROVAL
        )

    def test_branch_staff_may_not_reject_an_assignment_either(self, signed_in_client):
        """Rejecting is a decision too, and it releases the reserved resources.

        Guarding approval but not rejection would leave staff able to free a vehicle a manager
        had already committed.
        """
        order_id, _ = place_confirmed_order(signed_in_client)
        assignment_id = propose_assignment(signed_in_client, order_id)

        response = signed_in_client.post(
            f"/assignments/assignment/{assignment_id}/reject", data={"reason": "changed my mind"}
        )

        assert response.status_code == 403
        assert (
            SmartFMSystem.instance().assignments.get(assignment_id).status
            is AssignmentStatus.PENDING_APPROVAL
        )

    def test_manager_may_open_the_approval_form(self, signed_in_client, manager_client):
        """The other side of the guard: it must not lock out the role it exists to admit."""
        order_id, _ = place_confirmed_order(signed_in_client)
        assignment_id = propose_assignment(signed_in_client, order_id)

        response = manager_client.get(f"/assignments/assignment/{assignment_id}/approve")

        assert response.status_code == 200

    def test_manager_approval_creates_the_shipment_and_advances_the_order(
        self, signed_in_client, manager_client
    ):
        order_id, _ = place_confirmed_order(signed_in_client)

        shipment_id = approve_shipment_for(signed_in_client, manager_client, order_id)

        system = SmartFMSystem.instance()
        assert shipment_id.startswith("SHP-")
        assert system.shipments.get(shipment_id).status is ShipmentStatus.SCHEDULED
        assert system.orders.get(order_id).status is OrderStatus.ASSIGNED

    def test_tracking_a_delivery_releases_the_resources(self, signed_in_client, manager_client):
        order_id, _ = place_confirmed_order(signed_in_client)
        shipment_id = approve_shipment_for(signed_in_client, manager_client, order_id)
        system = SmartFMSystem.instance()
        assignment = system.assignments.find_one(lambda a: a.order_id == order_id)

        for status, location in (
            ("picked_up", "HCM Depot"),
            ("in_transit", "Highway 1"),
            ("delivered", "Warehouse B"),
        ):
            response = signed_in_client.post(
                f"/assignments/shipments/{shipment_id}",
                data={"status": status, "location": location, "remarks": ""},
            )
            assert redirect_target(response).endswith(f"/assignments/shipments/{shipment_id}")

        assert system.orders.get(order_id).status is OrderStatus.DELIVERED
        assert system.vehicles.get(assignment.vehicle_id).status is VehicleStatus.AVAILABLE
        assert system.drivers.get(assignment.driver_id).status is DriverStatus.AVAILABLE


class TestWebScenario3Payment:
    """Settling the invoice BA1 raised, and reading the result back in BA1."""

    def test_new_invoice_appears_in_the_outstanding_list(self, signed_in_client):
        _, invoice_id = place_confirmed_order(signed_in_client)

        response = signed_in_client.get("/payments/")

        assert response.status_code == 200
        assert invoice_id.encode() in response.data

    def test_payment_form_prefills_the_full_balance(self, signed_in_client):
        _, invoice_id = place_confirmed_order(signed_in_client)

        response = signed_in_client.get(f"/payments/{invoice_id}/pay")

        assert response.status_code == 200
        assert f"{QUOTED_PRICE_VND:.0f}".encode() in response.data

    def test_overpayment_is_rejected_and_the_form_keeps_the_input(self, signed_in_client):
        _, invoice_id = place_confirmed_order(signed_in_client)

        response = signed_in_client.post(
            f"/payments/{invoice_id}/pay",
            data={"amount": "99000000", "method_type": "cash", "received_by": "Nguyen Thi Lan"},
        )

        assert response.status_code == 400
        assert b"99000000" in response.data, "a rejected amount must not clear the field"
        assert SmartFMSystem.instance().invoices.get(invoice_id).amount_paid_vnd == 0.0

    def test_full_card_payment_issues_a_receipt_and_settles_the_invoice(self, signed_in_client):
        order_id, invoice_id = place_confirmed_order(signed_in_client)

        paid = signed_in_client.post(
            f"/payments/{invoice_id}/pay",
            data={
                "amount": f"{QUOTED_PRICE_VND:.0f}",
                "method_type": "card",
                "card_holder": "Le Thi Mai",
                "card_number": "4111111111111111",
                "expiry": "12/28",
            },
        )
        receipt = signed_in_client.get(redirect_target(paid))

        assert receipt.status_code == 200
        assert b"RCP-" in receipt.data

        invoice = SmartFMSystem.instance().invoices.get(invoice_id)
        assert invoice.status is InvoiceStatus.PAID
        assert invoice.balance_vnd == 0.0

        # The BA3 -> BA1 read-back: the order page reports the settled state without BA1 knowing
        # anything about payments, because both areas read the same invoice.
        detail = signed_in_client.get(f"/orders/{order_id}")
        assert detail.status_code == 200
        assert invoice_id.encode() in detail.data


class TestWebScenario4Reporting:
    """The all -> BA4 seam: work done in the other three areas must show up in the reports."""

    def test_report_period_contains_the_work_done_in_the_other_areas(
        self, signed_in_client, manager_client
    ):
        order_id, invoice_id = place_confirmed_order(signed_in_client)
        shipment_id = approve_shipment_for(signed_in_client, manager_client, order_id)
        signed_in_client.post(
            f"/payments/{invoice_id}/pay",
            data={
                "amount": f"{QUOTED_PRICE_VND:.0f}",
                "method_type": "cash",
                "received_by": "Nguyen Thi Lan",
            },
        )

        # The period brackets the wall clock: everything above was stamped `datetime.now()`.
        # `<input type="date">` submits a bare date, which widens to midnight, so the end bound
        # must be tomorrow for today's activity to fall inside it.
        response = manager_client.post(
            "/reports/",
            data={
                "start_date": (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d"),
                "end_date": (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d"),
            },
        )

        assert response.status_code == 200
        assert shipment_id.encode() in response.data, "shipment report missed the new shipment"
        assert invoice_id.encode() in response.data, "financial report missed the new invoice"
        assert order_id.encode() in response.data

    def test_dashboard_counts_reflect_work_in_progress(self, signed_in_client, manager_client):
        """The tiles are a projection over the other areas' state, so they must move with it."""
        order_id, _ = place_confirmed_order(signed_in_client)
        approve_shipment_for(signed_in_client, manager_client, order_id)

        summary = SmartFMSystem.instance().reporting_controller.dashboard_summary(
            branch_id="BRN-0001"
        )

        assert summary["active_shipments"] >= 1
        assert summary["pending_approvals"] == 0, "the assignment was approved, not left pending"


class TestCrossAreaAccessControl:
    """Every registered blueprint must guard its entry point.

    Registration is append-only and mechanical (`app._register_blueprints`), which makes it easy to
    add an area and forget its guard. This sweeps all four so the omission fails a test rather than
    shipping.
    """

    AREA_ENTRY_POINTS = ("/orders/", "/assignments/queue", "/payments/", "/reports/")

    def test_anonymous_visitor_is_sent_to_login_from_every_area(self, client):
        for path in self.AREA_ENTRY_POINTS:
            response = client.get(path)

            assert response.status_code == 302, f"{path} served an anonymous visitor"
            assert "/login" in response.headers["Location"]
            assert path in response.headers["Location"], f"{path} lost the post-login return target"

    def test_staff_reach_the_three_operational_areas(self, signed_in_client):
        for path in ("/orders/", "/assignments/queue", "/payments/"):
            assert signed_in_client.get(path).status_code == 200, f"{path} unreachable for staff"

    def test_staff_are_refused_management_reporting(self, signed_in_client):
        """`Role.can_view_reports` excludes branch staff, and the guard survives integration."""
        assert signed_in_client.get("/reports/").status_code == 403
