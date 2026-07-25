"""The `Quotation` aggregate."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from smartfm.domain.entity import Entity
from smartfm.domain.value_objects import Cargo, VehicleType, select_vehicle_type

#: Pricing coefficients. Module constants rather than magic numbers inside the formula, so the
#: rate card is visible in one place and adjustable without reading the calculation.
_RATE_PER_KG_VND = 1_200.0
_RATE_PER_M3_VND = 85_000.0
_FRAGILE_SURCHARGE = 0.10
_HAZARDOUS_SURCHARGE = 0.25
_QUOTE_VALID_DAYS = 7


class Quotation(Entity):
    """A non-binding estimated shipment cost.

    **Pricing stays here** -- see DD-03. A2's CRC card already assigns `Quotation` the
    responsibility *calculate estimated cost*, collaborating with `Cargo` and `VehicleType`, and
    implementation gave no reason to move it. `Quotation` is the Information Expert: it holds the
    only two inputs the formula needs.

    A `PricingStrategy` collaborator was considered and rejected. Strategy earns its place when a
    family of algorithms must vary independently of the client; SmartFM has one pricing rule and
    the case study identifies no second one. Adding an abstraction with a single implementation
    would be speculative generality. Because the formula is one cohesive method, extracting
    Strategy later stays a local refactoring -- reported as a justified non-change.
    """

    id_prefix = "QUO"

    def __init__(
        self,
        entity_id: str,
        customer_id: str,
        cargo: Cargo,
        vehicle_type: VehicleType,
        estimated_cost_vnd: float,
        created_at: datetime,
        valid_until: datetime,
    ) -> None:
        """Initialise a quotation. Prefer `create`, which derives the cost and the validity."""
        super().__init__(entity_id)
        self.customer_id = customer_id
        self.cargo = cargo
        self.vehicle_type = vehicle_type
        self.estimated_cost_vnd = estimated_cost_vnd
        self.created_at = created_at
        self.valid_until = valid_until

    @classmethod
    def create(
        cls,
        entity_id: str,
        customer_id: str,
        cargo: Cargo,
        now: datetime | None = None,
    ) -> "Quotation":
        """Quote for `cargo`: select a suitable vehicle type, then price it.

        Raises:
            ValidationError: If no vehicle in the fleet can carry the cargo.
        """
        now = now or datetime.now()
        vehicle_type = select_vehicle_type(cargo)
        return cls(
            entity_id=entity_id,
            customer_id=customer_id,
            cargo=cargo,
            vehicle_type=vehicle_type,
            estimated_cost_vnd=cls.calculate_estimated_cost(cargo, vehicle_type),
            created_at=now,
            valid_until=now + timedelta(days=_QUOTE_VALID_DAYS),
        )

    @staticmethod
    def calculate_estimated_cost(cargo: Cargo, vehicle_type: VehicleType) -> float:
        """Return the estimated cost in VND.

        Base hire rate for the vehicle category, plus weight and volume components, plus handling
        surcharges for fragile and hazardous goods. Rounded to the nearest thousand dong, which is
        how logistics prices are actually quoted in Vietnam.

        Distance is not a factor: the A1 SRS does not specify a route or distance input, so pricing
        it would be inventing a requirement. Logged as open item DD-12.
        """
        base = vehicle_type.base_rate_vnd
        base += cargo.total_weight_kg * _RATE_PER_KG_VND
        base += cargo.total_volume_m3 * _RATE_PER_M3_VND

        surcharge = 0.0
        if cargo.fragile:
            surcharge += _FRAGILE_SURCHARGE
        if cargo.hazardous:
            surcharge += _HAZARDOUS_SURCHARGE

        return round(base * (1 + surcharge), -3)

    def is_valid_at(self, moment: datetime) -> bool:
        """Return True if the quotation has not expired at `moment`."""
        return moment <= self.valid_until

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "customer_id": self.customer_id,
            "cargo": self.cargo.to_dict(),
            "vehicle_type": self.vehicle_type.to_dict(),
            "estimated_cost_vnd": self.estimated_cost_vnd,
            "created_at": self.created_at.isoformat(),
            "valid_until": self.valid_until.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Quotation":
        """Rebuild a quotation from a dictionary."""
        return cls(
            entity_id=data["id"],
            customer_id=data["customer_id"],
            cargo=Cargo.from_dict(data["cargo"]),
            vehicle_type=VehicleType.from_dict(data["vehicle_type"]),
            estimated_cost_vnd=float(data["estimated_cost_vnd"]),
            created_at=datetime.fromisoformat(data["created_at"]),
            valid_until=datetime.fromisoformat(data["valid_until"]),
        )
