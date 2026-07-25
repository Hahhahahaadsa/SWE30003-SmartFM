"""Typed enumerations for SmartFM.

See docs/DECISIONS.md DD-08. Assignment 2 modelled *order status* and similar as attribute values,
following the RDD guideline "model attribute values, not attributes". The detailed design keeps
them as values but gives them a name and a type. That is a refinement, not a reversal.

The gain is at the system boundary: `parse` turns an unrecognised string from a form into a
`ValidationError` with the list of valid options, instead of letting a bad status propagate into
persisted data.

`ShipmentStatus`, `VehicleStatus` and `DriverStatus` are new. A2 referred to shipment progress and
resource availability in prose but never enumerated the values -- recorded as an omission in the
A2 design for Area II of the report.
"""

from __future__ import annotations

from enum import Enum
from typing import TypeVar

from smartfm.core.errors import ValidationError

E = TypeVar("E", bound="CodedEnum")


class CodedEnum(Enum):
    """Base for SmartFM enumerations, adding parsing and a display label.

    Members carry lower-case-with-underscores values because those are what get written to JSON and
    submitted by HTML forms; `label` derives the human-readable form so the two never drift.
    """

    @classmethod
    def parse(cls: type[E], value: object, field: str | None = None) -> E:
        """Return the member matching `value`, or raise `ValidationError`.

        Accepts either the stored value (`in_transit`) or the member name (`IN_TRANSIT`), so route
        handlers and JSON files can each use whichever is natural.
        """
        label = field or cls.__name__
        if value is None:
            raise ValidationError(f"{label} is required.", field)
        if isinstance(value, cls):
            return value
        text = str(value).strip()
        for member in cls:
            if member.value == text or member.name == text.upper():
                return member
        options = ", ".join(member.value for member in cls)
        raise ValidationError(f"{label} must be one of: {options}.", field)

    @property
    def label(self) -> str:
        """Return the member formatted for display, e.g. `in_transit` -> `In Transit`."""
        return self.value.replace("_", " ").title()

    def __str__(self) -> str:
        return self.value


class Role(CodedEnum):
    """Staff roles.

    A2 simplification: the several staff categories are a role held by a single `UserAccount`,
    not a class per role. Preserved unchanged -- a justified non-change (delay inheritance).
    """

    BRANCH_STAFF = "branch_staff"
    FLEET_MANAGER = "fleet_manager"
    BRANCH_MANAGER = "branch_manager"
    HEAD_OFFICE_MANAGER = "head_office_manager"
    ADMINISTRATOR = "administrator"

    @property
    def can_approve_assignments(self) -> bool:
        """Return True if this role may approve a vehicle assignment (A2 assumption A6)."""
        return self in _APPROVER_ROLES

    @property
    def can_view_reports(self) -> bool:
        """Return True if this role may generate management reports."""
        return self in _REPORT_ROLES


_APPROVER_ROLES = frozenset(
    {Role.FLEET_MANAGER, Role.BRANCH_MANAGER, Role.HEAD_OFFICE_MANAGER, Role.ADMINISTRATOR}
)

_REPORT_ROLES = frozenset(
    {Role.BRANCH_MANAGER, Role.HEAD_OFFICE_MANAGER, Role.FLEET_MANAGER, Role.ADMINISTRATOR}
)


class OrderStatus(CodedEnum):
    """Lifecycle of a shipment order (the request, not its physical execution)."""

    DRAFT = "draft"
    QUOTED = "quoted"
    CONFIRMED = "confirmed"
    ASSIGNED = "assigned"
    IN_TRANSIT = "in_transit"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class InvoiceStatus(CodedEnum):
    """Settlement state of an invoice.

    `PARTIALLY_PAID` exists because A2 assumption A8 supports partial payment (DD-04).
    """

    UNPAID = "unpaid"
    PARTIALLY_PAID = "partially_paid"
    PAID = "paid"
    CANCELLED = "cancelled"


class PaymentStatus(CodedEnum):
    """Outcome of a single payment attempt."""

    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"


class PaymentMethodType(CodedEnum):
    """Supported payment mechanisms.

    A2 simplification: cash and card only, behind a common abstraction so more can be added.
    """

    CASH = "cash"
    CARD = "card"


class AssignmentStatus(CodedEnum):
    """Approval state of a vehicle/driver assignment (A2 assumption A6)."""

    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"


class ShipmentStatus(CodedEnum):
    """Physical progress of a shipment. New in the detailed design -- see module docstring."""

    SCHEDULED = "scheduled"
    PICKED_UP = "picked_up"
    IN_TRANSIT = "in_transit"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class VehicleStatus(CodedEnum):
    """Availability of a vehicle. New in the detailed design."""

    AVAILABLE = "available"
    ASSIGNED = "assigned"
    MAINTENANCE = "maintenance"


class DriverStatus(CodedEnum):
    """Availability of a driver. New in the detailed design."""

    AVAILABLE = "available"
    ASSIGNED = "assigned"
    OFF_DUTY = "off_duty"


class ReportType(CodedEnum):
    """Report categories, matching A2's `ReportingController` responsibilities."""

    SHIPMENT = "shipment"
    RESOURCE_UTILISATION = "resource_utilisation"
    FINANCIAL = "financial"
