"""Data-holder classes.

Assignment 2 explicitly separates *normal classes* from *data-holder (struct-like) classes*
following Riel's heuristics, and flags the latter as a deliberate, limited trade-off. The detailed
design preserves that distinction and gives it teeth: every data holder here is a **frozen
dataclass**, so it is immutable and compared by value.

That is stronger than A2 promised. A mutable "data holder" shared between two aggregates is an
aliasing bug waiting to happen -- change a `Cargo` on an order and you would silently change the
quotation that priced it. Freezing them makes that impossible, and it is what justifies embedding
them inside their owning aggregate rather than giving each its own repository (DD-01).

Validation happens in `__post_init__`, so an invalid value object cannot be constructed at all.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from smartfm.core.errors import ValidationError
from smartfm.core.validation import Validator
from smartfm.domain.enums import ReportType, ShipmentStatus


@dataclass(frozen=True)
class Address:
    """A postal address, used by customers, branches, pickup points and delivery points."""

    street: str
    ward: str
    district: str
    city: str
    province: str = ""
    postcode: str = ""
    country: str = "Vietnam"

    def __post_init__(self) -> None:
        """Reject an address missing any part needed to actually reach the location."""
        Validator.required_text(self.street, "Street")
        Validator.required_text(self.ward, "Ward/Suburb")
        Validator.required_text(self.district, "District")
        Validator.required_text(self.city, "City")

    @property
    def single_line(self) -> str:
        """Return the address as one comma-separated line, for display and screenshots."""
        parts = [self.street, self.ward, self.district, self.city, self.province, self.country]
        return ", ".join(part for part in parts if part)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary."""
        return {
            "street": self.street,
            "ward": self.ward,
            "district": self.district,
            "city": self.city,
            "province": self.province,
            "postcode": self.postcode,
            "country": self.country,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Address":
        """Rebuild an address from a dictionary."""
        return cls(
            street=data["street"],
            ward=data["ward"],
            district=data["district"],
            city=data["city"],
            province=data.get("province", ""),
            postcode=data.get("postcode", ""),
            country=data.get("country", "Vietnam"),
        )


@dataclass(frozen=True)
class VehicleType:
    """The operational characteristics of a vehicle category.

    A2 lists this as a data holder. It is embedded in the `Vehicle` that has it rather than being
    an aggregate of its own: a vehicle type has no independent lifecycle, and denormalising it
    keeps the fleet record self-contained. `CATALOGUE` below is the fixed set of categories the
    quotation logic chooses between.
    """

    code: str
    name: str
    max_payload_kg: float
    max_volume_m3: float
    refrigerated: bool = False
    base_rate_vnd: float = 0.0

    def __post_init__(self) -> None:
        """Reject a type that could never carry anything."""
        Validator.required_text(self.code, "Vehicle type code")
        Validator.required_text(self.name, "Vehicle type name")
        Validator.positive_number(self.max_payload_kg, "Maximum payload")
        Validator.positive_number(self.max_volume_m3, "Maximum volume")

    def can_carry(self, cargo: "Cargo") -> bool:
        """Return True if this vehicle category can physically take `cargo`."""
        if cargo.total_weight_kg > self.max_payload_kg:
            return False
        if cargo.total_volume_m3 > self.max_volume_m3:
            return False
        if cargo.requires_refrigeration and not self.refrigerated:
            return False
        return True

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary."""
        return {
            "code": self.code,
            "name": self.name,
            "max_payload_kg": self.max_payload_kg,
            "max_volume_m3": self.max_volume_m3,
            "refrigerated": self.refrigerated,
            "base_rate_vnd": self.base_rate_vnd,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VehicleType":
        """Rebuild a vehicle type from a dictionary."""
        return cls(
            code=data["code"],
            name=data["name"],
            max_payload_kg=float(data["max_payload_kg"]),
            max_volume_m3=float(data["max_volume_m3"]),
            refrigerated=bool(data.get("refrigerated", False)),
            base_rate_vnd=float(data.get("base_rate_vnd", 0.0)),
        )


#: The fleet's vehicle categories, smallest first so `select_for` returns the cheapest that fits.
#: A module-level constant rather than a repository: these are reference data, not an aggregate
#: with a lifecycle, and `Quotation` needs them without a persistence dependency (DD-01).
VEHICLE_TYPE_CATALOGUE: tuple[VehicleType, ...] = (
    VehicleType("VAN", "Delivery Van", 1_000, 6, False, 450_000),
    VehicleType("TRUCK_S", "Small Truck", 3_500, 18, False, 900_000),
    VehicleType("TRUCK_M", "Medium Truck", 8_000, 40, False, 1_600_000),
    VehicleType("REEFER", "Refrigerated Truck", 6_000, 32, True, 2_400_000),
    VehicleType("TRUCK_L", "Large Truck", 15_000, 70, False, 2_800_000),
)


def select_vehicle_type(cargo: "Cargo") -> VehicleType:
    """Return the cheapest catalogue vehicle type that can carry `cargo`.

    Raises:
        ValidationError: If no vehicle in the fleet can take it -- a real business answer
            ("we cannot ship this"), not a system failure.
    """
    for vehicle_type in sorted(VEHICLE_TYPE_CATALOGUE, key=lambda item: item.base_rate_vnd):
        if vehicle_type.can_carry(cargo):
            return vehicle_type
    raise ValidationError(
        "No vehicle in the fleet can carry this cargo. Reduce the weight, volume or quantity."
    )


@dataclass(frozen=True)
class Cargo:
    """The goods to be shipped, and the handling they require."""

    description: str
    weight_kg: float
    volume_m3: float
    quantity: int = 1
    fragile: bool = False
    hazardous: bool = False
    requires_refrigeration: bool = False

    def __post_init__(self) -> None:
        """Reject cargo that is unnamed, weightless, or of non-positive quantity."""
        Validator.required_text(self.description, "Cargo description", max_length=300)
        Validator.positive_number(self.weight_kg, "Cargo weight (kg)")
        Validator.positive_number(self.volume_m3, "Cargo volume (m3)")
        Validator.positive_int(self.quantity, "Quantity")

    @property
    def total_weight_kg(self) -> float:
        """Return the weight of the whole consignment."""
        return self.weight_kg * self.quantity

    @property
    def total_volume_m3(self) -> float:
        """Return the volume of the whole consignment."""
        return self.volume_m3 * self.quantity

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary."""
        return {
            "description": self.description,
            "weight_kg": self.weight_kg,
            "volume_m3": self.volume_m3,
            "quantity": self.quantity,
            "fragile": self.fragile,
            "hazardous": self.hazardous,
            "requires_refrigeration": self.requires_refrigeration,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Cargo":
        """Rebuild cargo from a dictionary."""
        return cls(
            description=data["description"],
            weight_kg=float(data["weight_kg"]),
            volume_m3=float(data["volume_m3"]),
            quantity=int(data.get("quantity", 1)),
            fragile=bool(data.get("fragile", False)),
            hazardous=bool(data.get("hazardous", False)),
            requires_refrigeration=bool(data.get("requires_refrigeration", False)),
        )


@dataclass(frozen=True)
class Schedule:
    """The planned pickup and delivery times for a shipment."""

    pickup_at: datetime
    delivery_at: datetime

    def __post_init__(self) -> None:
        """Reject a schedule that delivers before it collects."""
        if self.pickup_at >= self.delivery_at:
            raise ValidationError("Delivery time must be after pickup time.", "delivery_at")

    @property
    def duration_hours(self) -> float:
        """Return the planned journey length in hours."""
        return (self.delivery_at - self.pickup_at).total_seconds() / 3600

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary."""
        return {
            "pickup_at": self.pickup_at.isoformat(),
            "delivery_at": self.delivery_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Schedule":
        """Rebuild a schedule from a dictionary."""
        return cls(
            pickup_at=datetime.fromisoformat(data["pickup_at"]),
            delivery_at=datetime.fromisoformat(data["delivery_at"]),
        )


@dataclass(frozen=True)
class TrackingUpdate:
    """A single tracking event recorded during transport.

    A2 keeps shipment progress as a series of these records rather than a real-time subsystem, and
    deferred the Observer pattern. Both decisions are preserved -- see DD-09.
    """

    recorded_at: datetime
    status: ShipmentStatus
    location: str
    remarks: str = ""

    def __post_init__(self) -> None:
        """Reject an update that does not say where the shipment is."""
        Validator.required_text(self.location, "Location")

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary."""
        return {
            "recorded_at": self.recorded_at.isoformat(),
            "status": self.status.value,
            "location": self.location,
            "remarks": self.remarks,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TrackingUpdate":
        """Rebuild a tracking update from a dictionary."""
        return cls(
            recorded_at=datetime.fromisoformat(data["recorded_at"]),
            status=ShipmentStatus.parse(data["status"]),
            location=data["location"],
            remarks=data.get("remarks", ""),
        )


@dataclass(frozen=True)
class Receipt:
    """Proof that a payment was processed.

    Issued for every completed payment (A2 assumption A7). Embedded in its `Payment` rather than
    stored separately: a receipt has no life of its own.
    """

    receipt_id: str
    payment_id: str
    invoice_id: str
    amount_vnd: float
    method_label: str
    issued_at: datetime
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary."""
        return {
            "receipt_id": self.receipt_id,
            "payment_id": self.payment_id,
            "invoice_id": self.invoice_id,
            "amount_vnd": self.amount_vnd,
            "method_label": self.method_label,
            "issued_at": self.issued_at.isoformat(),
            "message": self.message,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Receipt":
        """Rebuild a receipt from a dictionary."""
        return cls(
            receipt_id=data["receipt_id"],
            payment_id=data["payment_id"],
            invoice_id=data["invoice_id"],
            amount_vnd=float(data["amount_vnd"]),
            method_label=data["method_label"],
            issued_at=datetime.fromisoformat(data["issued_at"]),
            message=data.get("message", ""),
        )


@dataclass(frozen=True)
class Report:
    """A generated operational or financial report.

    Produced by `ReportingController` and not persisted: a report is a view of data that already
    exists, so storing it would create a second copy that can go stale. `rows` and `totals` are
    left as open structures because each report type summarises different things.
    """

    report_type: ReportType
    period_start: datetime
    period_end: datetime
    generated_at: datetime
    rows: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    totals: dict[str, Any] = field(default_factory=dict)

    @property
    def title(self) -> str:
        """Return a display title, e.g. `Financial Report`."""
        return f"{self.report_type.label} Report"

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary."""
        return {
            "report_type": self.report_type.value,
            "period_start": self.period_start.isoformat(),
            "period_end": self.period_end.isoformat(),
            "generated_at": self.generated_at.isoformat(),
            "rows": list(self.rows),
            "totals": dict(self.totals),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Report":
        """Rebuild a report from a dictionary."""
        return cls(
            report_type=ReportType.parse(data["report_type"]),
            period_start=datetime.fromisoformat(data["period_start"]),
            period_end=datetime.fromisoformat(data["period_end"]),
            generated_at=datetime.fromisoformat(data["generated_at"]),
            rows=tuple(data.get("rows", ())),
            totals=dict(data.get("totals", {})),
        )
