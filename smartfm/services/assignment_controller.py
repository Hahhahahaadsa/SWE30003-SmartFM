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

from smartfm.domain.entities import Driver, Shipment, Vehicle, VehicleAssignment
from smartfm.domain.enums import ShipmentStatus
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
        raise NotImplementedError("T22 -- Member B")

    def find_available_drivers(self, branch_id: str) -> list[Driver]:
        """Return the branch's available drivers."""
        raise NotImplementedError("T22 -- Member B")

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
        raise NotImplementedError("T22 -- Member B")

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
        raise NotImplementedError("T22 -- Member B")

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
        raise NotImplementedError("T22 -- Member B")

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
        raise NotImplementedError("T22 -- Member B")

    def get_assignment(self, assignment_id: str) -> VehicleAssignment:
        """Return an assignment.

        Raises:
            NotFoundError: If it does not exist.
        """
        raise NotImplementedError("T22 -- Member B")

    def list_pending_approvals(self, branch_id: str | None = None) -> list[VehicleAssignment]:
        """Return assignments awaiting a decision -- the manager's approval queue."""
        raise NotImplementedError("T22 -- Member B")

    def get_shipment_for_order(self, order_id: str) -> Shipment | None:
        """Return the shipment executing an order, or None if none has been created."""
        raise NotImplementedError("T22 -- Member B")

    def list_shipments(self, branch_id: str | None = None) -> list[Shipment]:
        """Return shipments, newest first, optionally restricted to one branch."""
        raise NotImplementedError("T22 -- Member B")

    def _now(self) -> datetime:
        """Return the current time. Overridable in tests -- see `OrderController._now`."""
        return datetime.now()
