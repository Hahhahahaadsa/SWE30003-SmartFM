"""The `VehicleAssignment` aggregate."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from smartfm.core.errors import AuthorizationError, ConflictError
from smartfm.domain.entity import Entity
from smartfm.domain.enums import AssignmentStatus
from smartfm.domain.entities.user_account import UserAccount


class VehicleAssignment(Entity):
    """The pairing of a vehicle and a driver against an order, carrying approval state.

    A2 introduced this class to resolve the many-to-many between shipments and fleet resources and
    to hold the approval required by assumption A6. **Preserved unchanged** -- a justified
    non-change, and one implementation actively validated: with approval state, the reserved
    vehicle, the reserved driver and the decision audit all living here, there was nowhere else
    this information could have gone without smearing it across `Vehicle`, `Driver` and `Shipment`.

    `approve` takes the whole `UserAccount` rather than a role, because the assignment must record
    *who* decided, not merely that someone with the right role did.
    """

    id_prefix = "ASG"

    def __init__(
        self,
        entity_id: str,
        order_id: str,
        vehicle_id: str,
        driver_id: str,
        requested_by_user_id: str,
        requested_at: datetime,
        status: AssignmentStatus = AssignmentStatus.PENDING_APPROVAL,
        approved_by_user_id: str | None = None,
        decided_at: datetime | None = None,
        rejection_reason: str = "",
    ) -> None:
        """Initialise an assignment awaiting approval."""
        super().__init__(entity_id)
        self.order_id = order_id
        self.vehicle_id = vehicle_id
        self.driver_id = driver_id
        self.requested_by_user_id = requested_by_user_id
        self.requested_at = requested_at
        self.status = status
        self.approved_by_user_id = approved_by_user_id
        self.decided_at = decided_at
        self.rejection_reason = rejection_reason

    @property
    def is_approved(self) -> bool:
        """Return True if this assignment has been approved."""
        return self.status is AssignmentStatus.APPROVED

    @property
    def is_pending(self) -> bool:
        """Return True if this assignment is still awaiting a decision."""
        return self.status is AssignmentStatus.PENDING_APPROVAL

    def approve(self, approver: UserAccount, now: datetime | None = None) -> None:
        """Approve the assignment so a shipment can be created from it.

        Enforcing the role here as well as at the route boundary is deliberate. The route guard
        stops the wrong person reaching the page; this stops any code path -- a future API, a
        script, a test -- from approving without authority. The entity owns the invariant.

        Raises:
            ConflictError: If a decision has already been made.
            AuthorizationError: If `approver`'s role may not approve assignments.
        """
        self._require_pending("approved")
        if not approver.can_approve_assignments:
            raise AuthorizationError(
                f"{approver.full_name} holds the {approver.role.label} role, which cannot "
                f"approve vehicle assignments."
            )
        self.status = AssignmentStatus.APPROVED
        self.approved_by_user_id = approver.id
        self.decided_at = now or datetime.now()

    def reject(self, approver: UserAccount, reason: str, now: datetime | None = None) -> None:
        """Reject the assignment, recording who decided and why.

        Raises:
            ConflictError: If a decision has already been made.
            AuthorizationError: If `approver`'s role may not approve assignments.
        """
        self._require_pending("rejected")
        if not approver.can_approve_assignments:
            raise AuthorizationError(
                f"{approver.full_name} holds the {approver.role.label} role, which cannot "
                f"decide vehicle assignments."
            )
        self.status = AssignmentStatus.REJECTED
        self.approved_by_user_id = approver.id
        self.decided_at = now or datetime.now()
        self.rejection_reason = reason

    def _require_pending(self, action: str) -> None:
        """Raise `ConflictError` unless the assignment is still awaiting a decision."""
        if not self.is_pending:
            raise ConflictError(
                f"Assignment {self.id} has already been {self.status.label.lower()} "
                f"and cannot be {action}."
            )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "order_id": self.order_id,
            "vehicle_id": self.vehicle_id,
            "driver_id": self.driver_id,
            "requested_by_user_id": self.requested_by_user_id,
            "requested_at": self.requested_at.isoformat(),
            "status": self.status.value,
            "approved_by_user_id": self.approved_by_user_id,
            "decided_at": self.decided_at.isoformat() if self.decided_at else None,
            "rejection_reason": self.rejection_reason,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VehicleAssignment":
        """Rebuild an assignment from a dictionary."""
        decided_at = data.get("decided_at")
        return cls(
            entity_id=data["id"],
            order_id=data["order_id"],
            vehicle_id=data["vehicle_id"],
            driver_id=data["driver_id"],
            requested_by_user_id=data["requested_by_user_id"],
            requested_at=datetime.fromisoformat(data["requested_at"]),
            status=AssignmentStatus.parse(
                data.get("status", "pending_approval"), "Assignment status"
            ),
            approved_by_user_id=data.get("approved_by_user_id"),
            decided_at=datetime.fromisoformat(decided_at) if decided_at else None,
            rejection_reason=data.get("rejection_reason", ""),
        )
