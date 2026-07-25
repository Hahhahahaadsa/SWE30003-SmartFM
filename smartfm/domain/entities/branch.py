"""The `Branch` aggregate."""

from __future__ import annotations

from typing import Any

from smartfm.core.validation import Validator
from smartfm.domain.entity import Entity
from smartfm.domain.value_objects import Address


class Branch(Entity):
    """An ABC-Trans operating location (A2 assumption A2: roughly 20 of them).

    This class carries the clearest change from Assignment 2, and DD-01 records the reasoning.
    A2 gives `Branch` four "knows" responsibilities -- its vehicles, drivers, staff and orders --
    drawn as composition. Here it holds none of them.

    The relationship itself is unchanged and still appears in the class diagram with its
    multiplicity. What changed is how it is realised: from a stored object graph to a derived
    query, `VehicleRepository.find_by_branch(branch.id)`. Keeping the graph would mean loading a
    branch pulled in its entire fleet, staff list and order history, and saving one rewrote all of
    it; it would also let any holder of a `Branch` reach a `Payment` in four hops, which is the
    chain the Law of Demeter exists to prevent.

    What remains is what a branch genuinely *is*: a named, contactable location.
    """

    id_prefix = "BRN"

    def __init__(
        self,
        entity_id: str,
        name: str,
        address: Address,
        phone: str,
        is_head_office: bool = False,
    ) -> None:
        """Initialise a branch."""
        super().__init__(entity_id)
        self.name = Validator.required_text(name, "Branch name")
        self.address = address
        self.phone = Validator.required_text(phone, "Branch phone", max_length=20)
        self.is_head_office = is_head_office

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "name": self.name,
            "address": self.address.to_dict(),
            "phone": self.phone,
            "is_head_office": self.is_head_office,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Branch":
        """Rebuild a branch from a dictionary."""
        return cls(
            entity_id=data["id"],
            name=data["name"],
            address=Address.from_dict(data["address"]),
            phone=data["phone"],
            is_head_office=bool(data.get("is_head_office", False)),
        )
