"""The `Invoice` aggregate."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from smartfm.core.errors import ConflictError, ValidationError
from smartfm.domain.entity import Entity
from smartfm.domain.enums import InvoiceStatus

#: Rounding tolerance in VND. Float arithmetic over repeated partial payments can leave a residue
#: of a few millionths; without this an invoice could be left "unpaid" by 1e-9 dong.
_SETTLEMENT_TOLERANCE = 0.5


class Invoice(Entity):
    """A billing document issued for a confirmed order.

    **Balance logic lives here** -- see DD-04. A2 assumption A8 allows an invoice to be settled by
    one or more payments, so the outstanding balance is `billed - paid`. Under DD-01 each `Payment`
    is a separate aggregate, so this entity cannot sum its payments without a repository -- and
    letting a domain entity hold a repository would invert the dependency the layering exists to
    protect.

    The resolution is a stored `amount_paid` that `record_payment` maintains, keeping the invariant
    inside the entity: an invoice can never be over-paid, and its status can never disagree with
    its balance. `PaymentController` orchestrates -- it creates the `Payment`, processes it through
    the strategy, then calls `record_payment` and saves both aggregates.

    The trade-off is that `amount_paid` is derived data stored redundantly and could in principle
    drift from the payment records. Accepted for the same reason ledgers carry running balances;
    `tests/test_invoice.py` asserts that the two agree.
    """

    id_prefix = "INV"

    def __init__(
        self,
        entity_id: str,
        order_id: str,
        customer_id: str,
        billed_amount_vnd: float,
        issued_at: datetime,
        amount_paid_vnd: float = 0.0,
        status: InvoiceStatus = InvoiceStatus.UNPAID,
    ) -> None:
        """Initialise an invoice."""
        super().__init__(entity_id)
        self.order_id = order_id
        self.customer_id = customer_id
        if billed_amount_vnd <= 0:
            raise ValidationError("Billed amount must be greater than zero.", "billed_amount_vnd")
        self.billed_amount_vnd = billed_amount_vnd
        self.issued_at = issued_at
        self.amount_paid_vnd = amount_paid_vnd
        self.status = status

    @property
    def balance_vnd(self) -> float:
        """Return the amount still outstanding."""
        return round(self.billed_amount_vnd - self.amount_paid_vnd, 2)

    @property
    def is_settled(self) -> bool:
        """Return True if nothing further is owed."""
        return self.status is InvoiceStatus.PAID

    def ensure_can_accept(self, amount_vnd: float) -> None:
        """Raise unless a payment of `amount_vnd` could be applied to this invoice.

        Separate from `record_payment` so a caller can check *before* doing work that must not
        happen on a rejected payment. `PaymentController` uses it to reject an invalid amount
        before the strategy runs, so a refused payment can never produce a receipt.

        `record_payment` calls this too, so the rule lives in one place and the entity stays the
        authority regardless of whether a caller remembered to check first.

        Raises:
            ValidationError: If the amount is not positive, or exceeds the outstanding balance.
            ConflictError: If the invoice is already settled or cancelled.
        """
        if self.status is InvoiceStatus.CANCELLED:
            raise ConflictError(f"Invoice {self.id} has been cancelled and cannot take payments.")
        if self.status is InvoiceStatus.PAID:
            raise ConflictError(f"Invoice {self.id} is already fully paid.")
        if amount_vnd <= 0:
            raise ValidationError("Payment amount must be greater than zero.", "amount")
        if amount_vnd - self.balance_vnd > _SETTLEMENT_TOLERANCE:
            raise ValidationError(
                f"Payment of {amount_vnd:,.0f} VND exceeds the outstanding balance of "
                f"{self.balance_vnd:,.0f} VND.",
                "amount",
            )

    def record_payment(self, amount_vnd: float) -> None:
        """Apply a payment of `amount_vnd` and update the status.

        Raises:
            ValidationError: If the amount is not positive, or exceeds the outstanding balance.
            ConflictError: If the invoice is already settled or cancelled.
        """
        self.ensure_can_accept(amount_vnd)
        self.amount_paid_vnd = round(self.amount_paid_vnd + amount_vnd, 2)
        if self.balance_vnd <= _SETTLEMENT_TOLERANCE:
            self.status = InvoiceStatus.PAID
        else:
            self.status = InvoiceStatus.PARTIALLY_PAID

    def cancel(self) -> None:
        """Cancel the invoice.

        Raises:
            ConflictError: If any payment has already been taken against it -- cancelling a
                part-paid invoice would strand the money, so it must be refunded first (a flow
                outside the scope of this implementation).
        """
        if self.amount_paid_vnd > 0:
            raise ConflictError(
                f"Invoice {self.id} has payments recorded against it and cannot be cancelled."
            )
        self.status = InvoiceStatus.CANCELLED

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "order_id": self.order_id,
            "customer_id": self.customer_id,
            "billed_amount_vnd": self.billed_amount_vnd,
            "amount_paid_vnd": self.amount_paid_vnd,
            "issued_at": self.issued_at.isoformat(),
            "status": self.status.value,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Invoice":
        """Rebuild an invoice from a dictionary."""
        return cls(
            entity_id=data["id"],
            order_id=data["order_id"],
            customer_id=data["customer_id"],
            billed_amount_vnd=float(data["billed_amount_vnd"]),
            issued_at=datetime.fromisoformat(data["issued_at"]),
            amount_paid_vnd=float(data.get("amount_paid_vnd", 0.0)),
            status=InvoiceStatus.parse(data.get("status", "unpaid"), "Invoice status"),
        )
