"""Cross-area integration scenario tests (T31).

Covers the four verification scenarios end-to-end:
1. Quotation & Order Placement
2. Vehicle/Driver Assignment & Approval
3. Payment & Invoicing
4. Period Reporting & Statistics
"""

from __future__ import annotations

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
from tests.conftest import at, make_address, make_cargo

MANAGER_ID = "USR-0004"  # hcm.manager, the seeded Branch Manager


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
    assert quotation.estimated_cost_vnd == 1_750_000.0  # calculated price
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
    assert invoice.billed_amount_vnd == 1_750_000.0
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
        amount_vnd=1_750_000.0,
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
    assert fin_report.totals["total_billed_vnd"] >= 1_750_000.0
    assert fin_report.totals["total_received_vnd"] >= 1_750_000.0

    # 3. Check the dashboard summary. `dashboard_summary` returns a plain dict, not a Report --
    # the tiles are a projection with no period, so it has no rows or totals to carry.
    dash = rep_ctrl.dashboard_summary(branch_id="BRN-0001")
    assert dash["active_shipments"] == 0, "the shipment was delivered, so none remain active"
    assert dash["pending_approvals"] == 0
