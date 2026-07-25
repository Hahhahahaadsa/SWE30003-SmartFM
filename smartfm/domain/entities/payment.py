"""The `Payment` aggregate."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from smartfm.core.errors import ConflictError
from smartfm.domain.entity import Entity
from smartfm.domain.enums import PaymentMethodType, PaymentStatus
from smartfm.domain.payment_method import PaymentMethod
from smartfm.domain.value_objects import Receipt


class Payment(Entity):
    """A single payment transaction against an invoice.

    A2 gives `Payment` the responsibility *process payment transaction*, delegating to a
    `PaymentMethod`. That delegation is preserved exactly -- it is the Strategy pattern, and it is
    reported as a non-change.

    One responsibility did move. A2's CRC card also gives `Payment` *update invoice status*. Under
    DD-01 the invoice is a separate aggregate, so a payment updating it directly would mean one
    aggregate reaching into another's state and two objects needing to be saved by whoever happened
    to hold them. That coordination is now `PaymentController`'s, which is where a multi-aggregate
    workflow belongs (GRASP Controller). `Payment` keeps what it genuinely owns: its own outcome.

    The strategy is held only while processing. It is not persisted -- card details must not be
    written to disk -- so `method_type` records which mechanism was used and the `Receipt` carries
    the display label.
    """

    id_prefix = "PAY"

    def __init__(
        self,
        entity_id: str,
        invoice_id: str,
        amount_vnd: float,
        method_type: PaymentMethodType,
        created_at: datetime,
        status: PaymentStatus = PaymentStatus.PENDING,
        reference: str = "",
        message: str = "",
        receipt: Receipt | None = None,
    ) -> None:
        """Initialise a payment in the `PENDING` state."""
        super().__init__(entity_id)
        self.invoice_id = invoice_id
        self.amount_vnd = amount_vnd
        self.method_type = method_type
        self.created_at = created_at
        self.status = status
        self.reference = reference
        self.message = message
        self.receipt = receipt

    def process_with(self, method: PaymentMethod, now: datetime | None = None) -> None:
        """Run the payment through `method` and record the outcome.

        Delegation, not calculation: this method never decides *how* a mechanism settles, which is
        what keeps a new payment type from requiring a change here (Open-Closed).

        Raises:
            ConflictError: If this payment has already been processed.
            ValidationError: If the mechanism's details are invalid (raised by the strategy).
        """
        if self.status is not PaymentStatus.PENDING:
            raise ConflictError(
                f"Payment {self.id} has already been processed ({self.status.label.lower()})."
            )

        result = method.process(self.amount_vnd, self.id)
        self.reference = result.reference
        self.message = result.message
        self.status = PaymentStatus.COMPLETED if result.successful else PaymentStatus.FAILED

        if result.successful:
            self.receipt = Receipt(
                receipt_id=f"RCP-{self.id.split('-')[-1]}",
                payment_id=self.id,
                invoice_id=self.invoice_id,
                amount_vnd=self.amount_vnd,
                method_label=method.label,
                issued_at=now or datetime.now(),
                message=result.message,
            )

    @property
    def is_successful(self) -> bool:
        """Return True if the payment completed."""
        return self.status is PaymentStatus.COMPLETED

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "invoice_id": self.invoice_id,
            "amount_vnd": self.amount_vnd,
            "method_type": self.method_type.value,
            "created_at": self.created_at.isoformat(),
            "status": self.status.value,
            "reference": self.reference,
            "message": self.message,
            "receipt": self.receipt.to_dict() if self.receipt else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Payment":
        """Rebuild a payment from a dictionary."""
        receipt_data = data.get("receipt")
        return cls(
            entity_id=data["id"],
            invoice_id=data["invoice_id"],
            amount_vnd=float(data["amount_vnd"]),
            method_type=PaymentMethodType.parse(data["method_type"], "Payment method"),
            created_at=datetime.fromisoformat(data["created_at"]),
            status=PaymentStatus.parse(data.get("status", "pending"), "Payment status"),
            reference=data.get("reference", ""),
            message=data.get("message", ""),
            receipt=Receipt.from_dict(receipt_data) if receipt_data else None,
        )
