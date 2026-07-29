"""BA2 -- Vehicle & Driver Assignment, and Shipment tracking routes.

Owner: Member B (T23). Approval guard added by Member A at T31.

Approving or rejecting an assignment is restricted to the roles for which
`Role.can_approve_assignments` is true. The guard sits at the route boundary *and* inside
`VehicleAssignment.approve`, which is what DD-09 asks for: the entity owns the invariant so it
cannot be bypassed by another caller, and the route states the same rule in the place that decides
the HTTP status. Without the route guard the entity's refusal was caught by this module's own
`except DomainError` and re-rendered as a 200 -- the assignment was correctly left pending, but the
response claimed success.
"""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for

from smartfm.core.errors import DomainError
from smartfm.core.session import current_user, login_required, roles_required
from smartfm.core.validation import Validator
from smartfm.domain.enums import Role, ShipmentStatus
from smartfm.domain.value_objects import Schedule
from smartfm.services.smartfm_system import SmartFMSystem

blueprint = Blueprint("assignment", __name__)

# Derived from the enum rather than listed here, for the same reason as `reporting_routes`:
# `Role.can_approve_assignments` is the single authority, and `queue.html` already asks it directly
# when deciding whether to offer the approve link. A second list would let the two drift apart.
_APPROVER_ROLES = tuple(role for role in Role if role.can_approve_assignments)


@blueprint.route("/queue")
@login_required
def queue():
    """Show the work queue: unassigned orders, pending approvals, active shipments."""
    system = SmartFMSystem.instance()
    user = current_user()
    branch_id = user.branch_id if user.role.value != "administrator" else None

    unassigned_orders = system.order_controller.list_confirmed_unassigned(branch_id)
    pending_assignments = system.assignment_controller.list_pending_approvals(branch_id)
    shipments = system.assignment_controller.list_shipments(branch_id)

    # Pre-load maps for rendering
    customers = {c.id: c for c in system.customers.list_all()}
    orders = {o.id: o for o in system.order_controller.list_orders(branch_id)}
    vehicles = {v.id: v for v in system.vehicles.list_all()}
    drivers = {d.id: d for d in system.drivers.list_all()}
    users = {u.id: u for u in system.users.list_all()}

    return render_template(
        "assignment/queue.html",
        unassigned_orders=unassigned_orders,
        pending_assignments=pending_assignments,
        shipments=shipments,
        customers=customers,
        orders=orders,
        vehicles=vehicles,
        drivers=drivers,
        users=users,
    )


@blueprint.route("/<order_id>/assign", methods=["GET", "POST"])
@login_required
def assign_resources(order_id: str):
    """Assign a vehicle and driver to a confirmed order."""
    system = SmartFMSystem.instance()
    user = current_user()
    branch_id = user.branch_id

    order = system.order_controller.get_order(order_id)
    customer = system.customers.get(order.customer_id)

    available_vehicles = system.assignment_controller.find_available_vehicles(branch_id, order_id)
    available_drivers = system.assignment_controller.find_available_drivers(branch_id)

    submitted = {}
    error = None

    if request.method == "POST":
        submitted = request.form.to_dict()
        try:
            vehicle_id = Validator.required_text(request.form.get("vehicle_id"), "Vehicle")
            driver_id = Validator.required_text(request.form.get("driver_id"), "Driver")

            assignment = system.assignment_controller.create_assignment(
                order_id=order_id,
                vehicle_id=vehicle_id,
                driver_id=driver_id,
                requested_by_user_id=user.id,
            )

            flash(f"Vehicle assignment {assignment.id} proposed and pending approval.", "success")
            return redirect(url_for("assignment.queue"))
        except DomainError as err:
            error = err

    return render_template(
        "assignment/assign_form.html",
        order=order,
        customer=customer,
        available_vehicles=available_vehicles,
        available_drivers=available_drivers,
        submitted=submitted,
        error=error,
    )


@blueprint.route("/assignment/<assignment_id>/approve", methods=["GET", "POST"])
@roles_required(*_APPROVER_ROLES)
def approve(assignment_id: str):
    """Approve assignment form and action. Managers only (A2 assumption A6)."""
    system = SmartFMSystem.instance()
    user = current_user()
    assignment = system.assignment_controller.get_assignment(assignment_id)
    order = system.order_controller.get_order(assignment.order_id)
    vehicle = system.vehicles.get(assignment.vehicle_id)
    driver = system.drivers.get(assignment.driver_id)

    submitted = {}
    error = None

    if request.method == "POST":
        submitted = request.form.to_dict()
        try:
            pickup_at = Validator.iso_datetime(request.form.get("pickup_at"), "Pickup time")
            delivery_at = Validator.iso_datetime(request.form.get("delivery_at"), "Delivery time")

            schedule = Schedule(pickup_at=pickup_at, delivery_at=delivery_at)

            shipment = system.assignment_controller.approve_assignment(
                assignment_id=assignment_id,
                approver_user_id=user.id,
                schedule=schedule,
            )

            flash(f"Assignment approved. Shipment {shipment.id} created.", "success")
            return redirect(url_for("assignment.queue"))
        except DomainError as err:
            error = err

    return render_template(
        "assignment/approve_form.html",
        assignment=assignment,
        order=order,
        vehicle=vehicle,
        driver=driver,
        submitted=submitted,
        error=error,
    )


@blueprint.route("/assignment/<assignment_id>/reject", methods=["POST"])
@roles_required(*_APPROVER_ROLES)
def reject(assignment_id: str):
    """Reject assignment. Managers only -- rejecting is a decision, like approving."""
    system = SmartFMSystem.instance()
    user = current_user()
    reason = Validator.required_text(request.form.get("reason"), "Rejection reason")

    try:
        system.assignment_controller.reject_assignment(
            assignment_id=assignment_id,
            approver_user_id=user.id,
            reason=reason,
        )
        flash("Assignment rejected.", "info")
    except DomainError as err:
        flash(err.message, "error")

    return redirect(url_for("assignment.queue"))


@blueprint.route("/shipments/<shipment_id>", methods=["GET", "POST"])
@login_required
def shipment_detail(shipment_id: str):
    """Show shipment tracking history and form to add tracking updates."""
    system = SmartFMSystem.instance()
    shipment = system.shipments.get_or_raise(shipment_id)
    order = system.order_controller.get_order(shipment.order_id)
    customer = system.customers.get(order.customer_id)
    assignment = system.assignment_controller.get_assignment(shipment.assignment_id)
    vehicle = system.vehicles.get(assignment.vehicle_id)
    driver = system.drivers.get(assignment.driver_id)

    submitted = {}
    error = None

    if request.method == "POST":
        submitted = request.form.to_dict()
        try:
            status = Validator.enum_member(
                request.form.get("status"), ShipmentStatus, "Shipment status"
            )
            location = Validator.required_text(request.form.get("location"), "Location")
            remarks = request.form.get("remarks", "")

            system.assignment_controller.record_tracking_update(
                shipment_id=shipment_id,
                status=status,
                location=location,
                remarks=remarks,
            )

            flash("Tracking update added.", "success")
            return redirect(url_for("assignment.shipment_detail", shipment_id=shipment_id))
        except DomainError as err:
            error = err

    # Form options
    statuses = [s for s in ShipmentStatus if s not in (ShipmentStatus.SCHEDULED,)]

    return render_template(
        "assignment/shipment_detail.html",
        shipment=shipment,
        order=order,
        customer=customer,
        vehicle=vehicle,
        driver=driver,
        statuses=statuses,
        submitted=submitted,
        error=error,
    )
