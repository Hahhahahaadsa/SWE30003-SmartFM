"""BA2 -- Vehicle & Driver Assignment, and Shipment tracking.

**Frozen contract (T3). Owner: Member B.** See `order_controller.py` for the implementation rules
that apply to every controller.

Preserved from A2: this controller finds available resources, creates the `VehicleAssignment`,
obtains manager approval (assumption A6), and creates the `Shipment` once approved. What changed is
that `Branch` no longer holds its own fleet, so resource lookup is a repository query rather than
`branch.find_available_resources()` -- see DD-01, and Part I Sec.I.3.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from smartfm.core.errors import ConflictError, ValidationError
from smartfm.core.validation import Validator
from smartfm.domain.entities import Driver, Shipment, Vehicle, VehicleAssignment
from smartfm.domain.enums import AssignmentStatus, OrderStatus, ShipmentStatus
from smartfm.domain.value_objects import Schedule, TrackingUpdate

if TYPE_CHECKING:  # pragma: no cover - typing only
    from smartfm.services.smartfm_system import SmartFMSystem


class AssignmentController:
    """Coordinates resource allocation, approval, shipment creation and tracking."""

    def __init__(self, system: "SmartFMSystem") -> None:
        """Receive the composition root, which supplies the repositories this controller needs."""
        self._system = system

    def find_available_vehicles(self, branch_id: str, order_id: str) -> list[Vehicle]:
        """Return branch vehicles that are available *and* able to carry the order's cargo.

        Both conditions matter: an available van cannot take eight tonnes. Filter on
        `vehicle.is_available` and `vehicle.can_carry(order.cargo)` -- the capability rule already
        lives on `VehicleType`, so do not re-derive it here.

        Raises:
            NotFoundError: If the order does not exist.
        """
        order = self._system.orders.get_or_raise(order_id)
        return self._system.vehicles.find(
            lambda v: v.branch_id == branch_id
            and v.is_available
            and v.can_carry(order.cargo)
        )

    def find_available_drivers(self, branch_id: str) -> list[Driver]:
        """Return the branch's available drivers."""
        return self._system.drivers.find(
            lambda d: d.branch_id == branch_id and d.is_available
        )

    def create_assignment(
        self,
        order_id: str,
        vehicle_id: str,
        driver_id: str,
        requested_by_user_id: str,
    ) -> VehicleAssignment:
        """Pair a vehicle and driver against an order, pending approval.

        Reserve both resources here, not on approval. Reserving late leaves a window in which two
        staff members can propose the same vehicle -- which is exactly the "double bookings"
        complaint in the case study. `Vehicle.reserve` and `Driver.reserve` raise if either is
        already taken, so the second request fails loudly.

        Raises:
            NotFoundError: If the order, vehicle or driver does not exist.
            ConflictError: If the order is not confirmed, or either resource is unavailable.
            ValidationError: If the vehicle cannot carry the order's cargo.
        """
        order = self._system.orders.get_or_raise(order_id)
        vehicle = self._system.vehicles.get_or_raise(vehicle_id)
        driver = self._system.drivers.get_or_raise(driver_id)
        self._system.users.get_or_raise(requested_by_user_id)

        if order.status is not OrderStatus.CONFIRMED:
            raise ConflictError(
                f"Order {order_id} is {order.status.label.lower()} and must be confirmed "
                f"before assignment."
            )

        if not vehicle.can_carry(order.cargo):
            raise ValidationError(
                f"Vehicle {vehicle.registration_number} cannot carry the cargo of order {order_id}.",
                "vehicle_id",
            )

        # Reserve resources (raises ConflictError if not available)
        vehicle.reserve()
        driver.reserve()

        assignment = VehicleAssignment(
            entity_id=self._system.assignments.next_id(),
            order_id=order_id,
            vehicle_id=vehicle_id,
            driver_id=driver_id,
            requested_by_user_id=requested_by_user_id,
            requested_at=self._now(),
        )

        self._system.vehicles.update(vehicle)
        self._system.drivers.update(driver)
        self._system.assignments.add(assignment)

        return assignment

    def approve_assignment(
        self,
        assignment_id: str,
        approver_user_id: str,
        schedule: Schedule,
    ) -> Shipment:
        """Approve an assignment and create the shipment that executes it.

        `VehicleAssignment.approve` enforces the role and the state guard (DD-09); this method
        coordinates the three aggregates that change -- the assignment, the order (`mark_assigned`),
        and the new shipment.

        Raises:
            NotFoundError: If the assignment or approver does not exist.
            ConflictError: If a decision has already been made.
            AuthorizationError: If the approver's role may not approve assignments.
        """
        assignment = self._system.assignments.get_or_raise(assignment_id)
        approver = self._system.users.get_or_raise(approver_user_id)

        assignment.approve(approver, now=self._now())

        order = self._system.orders.get_or_raise(assignment.order_id)
        order.mark_assigned()

        shipment = Shipment(
            entity_id=self._system.shipments.next_id(),
            order_id=order.id,
            assignment_id=assignment.id,
            schedule=schedule,
            created_at=self._now(),
        )

        self._system.assignments.update(assignment)
        self._system.orders.update(order)
        self._system.shipments.add(shipment)

        return shipment

    def reject_assignment(
        self,
        assignment_id: str,
        approver_user_id: str,
        reason: str,
    ) -> VehicleAssignment:
        """Reject an assignment and release the reserved vehicle and driver.

        Releasing is the point: a rejected assignment that holds its resources takes them out of
        service permanently. Resolves open item DD-14 in the affirmative.

        Raises:
            NotFoundError: If the assignment or approver does not exist.
            ConflictError: If a decision has already been made.
            AuthorizationError: If the approver's role may not decide assignments.
        """
        assignment = self._system.assignments.get_or_raise(assignment_id)
        approver = self._system.users.get_or_raise(approver_user_id)

        assignment.reject(approver, reason, now=self._now())

        vehicle = self._system.vehicles.get_or_raise(assignment.vehicle_id)
        driver = self._system.drivers.get_or_raise(assignment.driver_id)

        vehicle.release()
        driver.release()

        self._system.vehicles.update(vehicle)
        self._system.drivers.update(driver)
        self._system.assignments.update(assignment)

        return assignment

    def record_tracking_update(
        self,
        shipment_id: str,
        status: ShipmentStatus,
        location: str,
        remarks: str = "",
    ) -> TrackingUpdate:
        """Append a tracking update to a shipment and advance its status.

        On `DELIVERED`, also mark the order delivered and release the vehicle and driver -- a
        shipment that completes without freeing its resources silently shrinks the fleet.

        Raises:
            NotFoundError: If the shipment does not exist.
            ConflictError: If the status transition is not permitted.
            ValidationError: If no location was given.
        """
        shipment = self._system.shipments.get_or_raise(shipment_id)
        order = self._system.orders.get_or_raise(shipment.order_id)

        update = shipment.add_tracking_update(status, location, remarks, now=self._now())
        self._system.shipments.update(shipment)

        if status == ShipmentStatus.IN_TRANSIT:
            order.mark_in_transit()
            self._system.orders.update(order)
        elif status == ShipmentStatus.DELIVERED:
            order.mark_delivered()
            self._system.orders.update(order)

            assignment = self._system.assignments.get_or_raise(shipment.assignment_id)
            vehicle = self._system.vehicles.get_or_raise(assignment.vehicle_id)
            driver = self._system.drivers.get_or_raise(assignment.driver_id)
            vehicle.release()
            driver.release()
            self._system.vehicles.update(vehicle)
            self._system.drivers.update(driver)
        elif status == ShipmentStatus.CANCELLED:
            order.cancel()
            self._system.orders.update(order)

            assignment = self._system.assignments.get_or_raise(shipment.assignment_id)
            vehicle = self._system.vehicles.get_or_raise(assignment.vehicle_id)
            driver = self._system.drivers.get_or_raise(assignment.driver_id)
            vehicle.release()
            driver.release()
            self._system.vehicles.update(vehicle)
            self._system.drivers.update(driver)

        return update

    def get_assignment(self, assignment_id: str) -> VehicleAssignment:
        """Return an assignment.

        Raises:
            NotFoundError: If it does not exist.
        """
        return self._system.assignments.get_or_raise(assignment_id)

    def list_pending_approvals(self, branch_id: str | None = None) -> list[VehicleAssignment]:
        """Return assignments awaiting a decision -- the manager's approval queue."""
        assignments = self._system.assignments.find(
            lambda a: a.status == AssignmentStatus.PENDING_APPROVAL
        )
        if branch_id:
            filtered = []
            for a in assignments:
                order = self._system.orders.get(a.order_id)
                if order and order.branch_id == branch_id:
                    filtered.append(a)
            assignments = filtered
        return sorted(assignments, key=lambda a: a.requested_at, reverse=True)

    def get_shipment_for_order(self, order_id: str) -> Shipment | None:
        """Return the shipment executing an order, or None if none has been created."""
        return self._system.shipments.find_one(lambda s: s.order_id == order_id)

    def list_shipments(self, branch_id: str | None = None) -> list[Shipment]:
        """Return shipments, newest first, optionally restricted to one branch."""
        shipments = self._system.shipments.list_all()
        if branch_id:
            filtered = []
            for s in shipments:
                order = self._system.orders.get(s.order_id)
                if order and order.branch_id == branch_id:
                    filtered.append(s)
            shipments = filtered
        return sorted(shipments, key=lambda s: s.created_at, reverse=True)

    def _now(self) -> datetime:
        """Return the current time. Overridable in tests -- see `OrderController._now`."""
        return datetime.now()
