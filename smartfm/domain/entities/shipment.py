"""The `Shipment` aggregate."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from smartfm.core.errors import ConflictError
from smartfm.core.validation import Validator
from smartfm.domain.entity import Entity
from smartfm.domain.enums import ShipmentStatus
from smartfm.domain.value_objects import Schedule, TrackingUpdate

#: Legal `ShipmentStatus` transitions -- the physical counterpart to `Order`'s table (DD-09).
_ALLOWED_TRANSITIONS: dict[ShipmentStatus, frozenset[ShipmentStatus]] = {
    ShipmentStatus.SCHEDULED: frozenset({ShipmentStatus.PICKED_UP, ShipmentStatus.CANCELLED}),
    ShipmentStatus.PICKED_UP: frozenset({ShipmentStatus.IN_TRANSIT, ShipmentStatus.CANCELLED}),
    ShipmentStatus.IN_TRANSIT: frozenset({ShipmentStatus.DELIVERED, ShipmentStatus.CANCELLED}),
    ShipmentStatus.DELIVERED: frozenset(),
    ShipmentStatus.CANCELLED: frozenset(),
}


class Shipment(Entity):
    """The physical execution of an order, and its tracking history.

    A2 assumption A5 separates request from execution, and models progress as a series of tracking
    records rather than a real-time subsystem. Both preserved.

    This is the one aggregate that **composes** rather than references: the `Schedule` and the
    `TrackingUpdate` list are stored inside the shipment, not given repositories of their own. That
    is consistent with DD-01 rather than an exception to it -- neither has an independent lifecycle
    or is queried on its own. A tracking update exists only as part of a shipment's history, and
    the filled-diamond composition in the A2 class diagram is exactly right.

    The dossier flagged the unbounded list as a concern (item M3). Accepted for this scope: a
    shipment accrues a handful of updates over its life, not thousands. If shipments were ever
    tracked continuously by telematics, the list would need to become its own aggregate -- noted as
    future work, alongside the Observer pattern A2 already deferred.
    """

    id_prefix = "SHP"

    def __init__(
        self,
        entity_id: str,
        order_id: str,
        assignment_id: str,
        schedule: Schedule,
        created_at: datetime,
        status: ShipmentStatus = ShipmentStatus.SCHEDULED,
        tracking_updates: list[TrackingUpdate] | None = None,
    ) -> None:
        """Initialise a shipment in the `SCHEDULED` state."""
        super().__init__(entity_id)
        self.order_id = order_id
        self.assignment_id = assignment_id
        self.schedule = schedule
        self.created_at = created_at
        self.status = status
        self._tracking_updates: list[TrackingUpdate] = list(tracking_updates or [])

    @property
    def tracking_updates(self) -> tuple[TrackingUpdate, ...]:
        """Return the tracking history, oldest first.

        A tuple, not the internal list: handing out the list would let a caller append to it
        directly and bypass `add_tracking_update`, which is what keeps status and history in step.
        """
        return tuple(self._tracking_updates)

    @property
    def latest_update(self) -> TrackingUpdate | None:
        """Return the most recent tracking update, or None if none has been recorded."""
        return self._tracking_updates[-1] if self._tracking_updates else None

    def add_tracking_update(
        self,
        status: ShipmentStatus,
        location: str,
        remarks: str = "",
        now: datetime | None = None,
    ) -> TrackingUpdate:
        """Record progress and move the shipment to `status`.

        Status and history advance together by construction, so the shipment's status is always
        the status of its most recent update.

        Raises:
            ConflictError: If the transition is not permitted from the current status.
            ValidationError: If no location was given.
        """
        if status not in _ALLOWED_TRANSITIONS[self.status]:
            raise ConflictError(
                f"Shipment {self.id} is {self.status.label.lower()} and cannot become "
                f"{status.label.lower()}."
            )
        location = Validator.required_text(location, "Location")
        update = TrackingUpdate(
            recorded_at=now or datetime.now(),
            status=status,
            location=location,
            remarks=Validator.optional_text(remarks, "Remarks", max_length=300),
        )
        self._tracking_updates.append(update)
        self.status = status
        return update

    @property
    def is_delivered(self) -> bool:
        """Return True if the shipment has been delivered."""
        return self.status is ShipmentStatus.DELIVERED

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "order_id": self.order_id,
            "assignment_id": self.assignment_id,
            "schedule": self.schedule.to_dict(),
            "created_at": self.created_at.isoformat(),
            "status": self.status.value,
            "tracking_updates": [update.to_dict() for update in self._tracking_updates],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Shipment":
        """Rebuild a shipment, including its full tracking history."""
        return cls(
            entity_id=data["id"],
            order_id=data["order_id"],
            assignment_id=data["assignment_id"],
            schedule=Schedule.from_dict(data["schedule"]),
            created_at=datetime.fromisoformat(data["created_at"]),
            status=ShipmentStatus.parse(data.get("status", "scheduled"), "Shipment status"),
            tracking_updates=[
                TrackingUpdate.from_dict(item) for item in data.get("tracking_updates", [])
            ],
        )
