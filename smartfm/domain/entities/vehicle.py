"""The `Vehicle` aggregate."""

from __future__ import annotations

from typing import Any

from smartfm.core.errors import ConflictError
from smartfm.core.validation import Validator
from smartfm.domain.entity import Entity
from smartfm.domain.enums import VehicleStatus
from smartfm.domain.value_objects import Cargo, VehicleType


class Vehicle(Entity):
    """A transport asset used to execute shipments.

    Availability was described in A2 in prose (*report availability*) but never given values. The
    detailed design makes it a `VehicleStatus` enumeration -- recorded as an omission in the A2
    design for Area II of the report.

    `reserve` and `release` are guarded (DD-09): a vehicle cannot be double-booked, because the
    entity itself refuses, not because a controller remembered to check. That is the invariant
    the case study's "double bookings" complaint is about.
    """

    id_prefix = "VEH"

    def __init__(
        self,
        entity_id: str,
        registration_number: str,
        branch_id: str,
        vehicle_type: VehicleType,
        status: VehicleStatus = VehicleStatus.AVAILABLE,
    ) -> None:
        """Initialise a vehicle."""
        super().__init__(entity_id)
        self.registration_number = Validator.required_text(
            registration_number, "Registration number", max_length=20
        ).upper()
        self.branch_id = Validator.required_text(branch_id, "Branch")
        self.vehicle_type = vehicle_type
        self.status = status

    @property
    def is_available(self) -> bool:
        """Return True if this vehicle can currently be assigned."""
        return self.status is VehicleStatus.AVAILABLE

    def can_carry(self, cargo: Cargo) -> bool:
        """Return True if this vehicle's category can physically take `cargo`."""
        return self.vehicle_type.can_carry(cargo)

    def reserve(self) -> None:
        """Mark the vehicle as assigned.

        Raises:
            ConflictError: If it is already assigned or under maintenance.
        """
        if self.status is not VehicleStatus.AVAILABLE:
            raise ConflictError(
                f"Vehicle {self.registration_number} is {self.status.label.lower()} "
                f"and cannot be assigned."
            )
        self.status = VehicleStatus.ASSIGNED

    def release(self) -> None:
        """Return the vehicle to the available pool.

        Deliberately not guarded: releasing an already-available vehicle is harmless, and making it
        raise would force every caller to check first. Maintenance is preserved, because releasing
        a shipment must not silently return a vehicle that is off the road.
        """
        if self.status is VehicleStatus.ASSIGNED:
            self.status = VehicleStatus.AVAILABLE

    def send_to_maintenance(self) -> None:
        """Take the vehicle off the road.

        Raises:
            ConflictError: If it is currently on an assignment.
        """
        if self.status is VehicleStatus.ASSIGNED:
            raise ConflictError(
                f"Vehicle {self.registration_number} is on an active assignment. "
                f"Complete or cancel it first."
            )
        self.status = VehicleStatus.MAINTENANCE

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "registration_number": self.registration_number,
            "branch_id": self.branch_id,
            "vehicle_type": self.vehicle_type.to_dict(),
            "status": self.status.value,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Vehicle":
        """Rebuild a vehicle from a dictionary."""
        return cls(
            entity_id=data["id"],
            registration_number=data["registration_number"],
            branch_id=data["branch_id"],
            vehicle_type=VehicleType.from_dict(data["vehicle_type"]),
            status=VehicleStatus.parse(data.get("status", "available"), "Vehicle status"),
        )
