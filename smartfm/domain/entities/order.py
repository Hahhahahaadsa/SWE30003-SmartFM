"""The `Order` aggregate."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from smartfm.core.errors import ConflictError
from smartfm.core.validation import Validator
from smartfm.domain.entity import Entity
from smartfm.domain.enums import OrderStatus
from smartfm.domain.value_objects import Address, Cargo

#: Legal `OrderStatus` transitions. A table rather than scattered `if` statements: the lifecycle is
#: then readable in one place, and adding a state cannot miss a guard somewhere else (DD-09).
_ALLOWED_TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.DRAFT: frozenset({OrderStatus.QUOTED, OrderStatus.CANCELLED}),
    OrderStatus.QUOTED: frozenset({OrderStatus.CONFIRMED, OrderStatus.CANCELLED}),
    OrderStatus.CONFIRMED: frozenset({OrderStatus.ASSIGNED, OrderStatus.CANCELLED}),
    OrderStatus.ASSIGNED: frozenset({OrderStatus.IN_TRANSIT, OrderStatus.CANCELLED}),
    OrderStatus.IN_TRANSIT: frozenset({OrderStatus.DELIVERED}),
    OrderStatus.DELIVERED: frozenset(),
    OrderStatus.CANCELLED: frozenset(),
}


class Order(Entity):
    """A formal customer request for shipment services, before physical execution.

    A2 assumption A5 keeps `Order` and `Shipment` distinct -- the order captures the request, the
    shipment its physical execution and tracking. **Preserved unchanged**: implementation
    reinforced it, because the two have genuinely different lifecycles (an order is cancellable
    until assigned; a shipment accrues tracking updates).

    The transition table replaces what a full State pattern would express. A2 Sec.5.1 recorded that
    State was considered and deferred as premature for a high-level design; that deferral is
    upheld (DD-09). Eleven classes to express a fixed seven-state lifecycle would be complexity
    without benefit, but leaving transitions unguarded would let a controller drive an order into
    an illegal state -- the table is the minimum that makes the deferral safe.
    """

    id_prefix = "ORD"

    def __init__(
        self,
        entity_id: str,
        customer_id: str,
        branch_id: str,
        cargo: Cargo,
        pickup_address: Address,
        delivery_address: Address,
        created_at: datetime,
        quotation_id: str | None = None,
        invoice_id: str | None = None,
        handled_by_user_id: str | None = None,
        status: OrderStatus = OrderStatus.DRAFT,
    ) -> None:
        """Initialise an order."""
        super().__init__(entity_id)
        self.customer_id = Validator.required_text(customer_id, "Customer")
        self.branch_id = Validator.required_text(branch_id, "Branch")
        self.cargo = cargo
        self.pickup_address = pickup_address
        self.delivery_address = delivery_address
        self.created_at = created_at
        self.quotation_id = quotation_id
        self.invoice_id = invoice_id
        self.handled_by_user_id = handled_by_user_id
        self.status = status

    @property
    def is_cancellable(self) -> bool:
        """Return True if the order can still be cancelled."""
        return OrderStatus.CANCELLED in _ALLOWED_TRANSITIONS[self.status]

    def _transition_to(self, target: OrderStatus) -> None:
        """Move to `target`, or raise `ConflictError` if that transition is not permitted."""
        if target not in _ALLOWED_TRANSITIONS[self.status]:
            raise ConflictError(
                f"Order {self.id} is {self.status.label.lower()} and cannot become "
                f"{target.label.lower()}."
            )
        self.status = target

    def attach_quotation(self, quotation_id: str) -> None:
        """Record the quotation that priced this order and move it to `QUOTED`."""
        self.quotation_id = quotation_id
        self._transition_to(OrderStatus.QUOTED)

    def confirm(self, invoice_id: str) -> None:
        """Confirm the order against its raised invoice.

        Raises:
            ConflictError: Unless the order has been quoted.
        """
        self._transition_to(OrderStatus.CONFIRMED)
        self.invoice_id = invoice_id

    def mark_assigned(self) -> None:
        """Record that a vehicle and driver have been approved for this order."""
        self._transition_to(OrderStatus.ASSIGNED)

    def mark_in_transit(self) -> None:
        """Record that the shipment has departed."""
        self._transition_to(OrderStatus.IN_TRANSIT)

    def mark_delivered(self) -> None:
        """Record that the shipment has been delivered."""
        self._transition_to(OrderStatus.DELIVERED)

    def cancel(self) -> None:
        """Cancel the order.

        Supports the "change of mind" flow the marksheet requires evidence of (Area VI).

        Raises:
            ConflictError: If the order is already delivered or cancelled.
        """
        self._transition_to(OrderStatus.CANCELLED)

    def update_cargo(self, cargo: Cargo) -> None:
        """Replace the cargo details.

        Raises:
            ConflictError: Once the order is confirmed. Re-specifying cargo after confirmation
                would invalidate the quotation the customer accepted and the invoice raised from
                it, so the correct action is to cancel and re-order.
        """
        if self.status not in (OrderStatus.DRAFT, OrderStatus.QUOTED):
            raise ConflictError(
                f"Order {self.id} is {self.status.label.lower()}; its cargo can no longer be "
                f"changed. Cancel it and place a new order instead."
            )
        self.cargo = cargo
        self.quotation_id = None
        self.status = OrderStatus.DRAFT

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "customer_id": self.customer_id,
            "branch_id": self.branch_id,
            "cargo": self.cargo.to_dict(),
            "pickup_address": self.pickup_address.to_dict(),
            "delivery_address": self.delivery_address.to_dict(),
            "created_at": self.created_at.isoformat(),
            "quotation_id": self.quotation_id,
            "invoice_id": self.invoice_id,
            "handled_by_user_id": self.handled_by_user_id,
            "status": self.status.value,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Order":
        """Rebuild an order from a dictionary."""
        return cls(
            entity_id=data["id"],
            customer_id=data["customer_id"],
            branch_id=data["branch_id"],
            cargo=Cargo.from_dict(data["cargo"]),
            pickup_address=Address.from_dict(data["pickup_address"]),
            delivery_address=Address.from_dict(data["delivery_address"]),
            created_at=datetime.fromisoformat(data["created_at"]),
            quotation_id=data.get("quotation_id"),
            invoice_id=data.get("invoice_id"),
            handled_by_user_id=data.get("handled_by_user_id"),
            status=OrderStatus.parse(data.get("status", "draft"), "Order status"),
        )
