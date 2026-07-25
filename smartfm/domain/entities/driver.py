"""The `Driver` aggregate."""

from __future__ import annotations

from typing import Any

from smartfm.core.errors import ConflictError
from smartfm.core.validation import Validator
from smartfm.domain.entity import Entity
from smartfm.domain.enums import DriverStatus


class Driver(Entity):
    """An employee who transports shipments.

    A2 discarded a shared `Person` superclass over `Customer`, `Driver` and `UserAccount`, on the
    grounds that a common parent would be thin and would increase coupling. **Preserved
    unchanged** -- a justified non-change. Implementation confirmed the judgement: the three share
    only a name, and the fields that matter (licence number, company name, password hash) have
    nothing in common.

    Like `Vehicle`, availability was unenumerated in A2 and is now a `DriverStatus`.
    """

    id_prefix = "DRV"

    def __init__(
        self,
        entity_id: str,
        full_name: str,
        licence_number: str,
        branch_id: str,
        phone: str = "",
        status: DriverStatus = DriverStatus.AVAILABLE,
    ) -> None:
        """Initialise a driver."""
        super().__init__(entity_id)
        self.full_name = Validator.required_text(full_name, "Driver name")
        self.licence_number = Validator.required_text(
            licence_number, "Licence number", max_length=30
        ).upper()
        self.branch_id = Validator.required_text(branch_id, "Branch")
        self.phone = Validator.optional_text(phone, "Phone number", max_length=20)
        self.status = status

    @property
    def is_available(self) -> bool:
        """Return True if this driver can currently be assigned."""
        return self.status is DriverStatus.AVAILABLE

    def reserve(self) -> None:
        """Mark the driver as assigned.

        Raises:
            ConflictError: If they are already assigned or off duty.
        """
        if self.status is not DriverStatus.AVAILABLE:
            raise ConflictError(
                f"Driver {self.full_name} is {self.status.label.lower()} and cannot be assigned."
            )
        self.status = DriverStatus.ASSIGNED

    def release(self) -> None:
        """Return the driver to the available pool. Off-duty status is preserved."""
        if self.status is DriverStatus.ASSIGNED:
            self.status = DriverStatus.AVAILABLE

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "full_name": self.full_name,
            "licence_number": self.licence_number,
            "branch_id": self.branch_id,
            "phone": self.phone,
            "status": self.status.value,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Driver":
        """Rebuild a driver from a dictionary."""
        return cls(
            entity_id=data["id"],
            full_name=data["full_name"],
            licence_number=data["licence_number"],
            branch_id=data["branch_id"],
            phone=data.get("phone", ""),
            status=DriverStatus.parse(data.get("status", "available"), "Driver status"),
        )
