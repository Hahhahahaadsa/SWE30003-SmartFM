"""BA3 -- Payment & Invoicing.

**Frozen contract (T3). Owner: Member A**, implemented at T24.

This controller carries A2's Factory Method: it is the single place a concrete `PaymentMethod` is
constructed. That responsibility is preserved exactly, and `create_payment_method` below is where it
lives -- deliberately not a classmethod on `PaymentMethod`, because two creation points would defeat
the pattern's purpose.

Payment processing is **simulated**. The specification states the implementation need not support
real payment options and that a simple confirmation message suffices.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from smartfm.domain.entities import Invoice, Payment
from smartfm.domain.enums import PaymentMethodType
from smartfm.domain.payment_method import PaymentMethod
from smartfm.domain.value_objects import Receipt

if TYPE_CHECKING:  # pragma: no cover - typing only
    from smartfm.services.smartfm_system import SmartFMSystem


class PaymentController:
    """Coordinates invoice settlement across payment methods."""

    def __init__(self, system: "SmartFMSystem") -> None:
        """Receive the composition root, which supplies the repositories this controller needs."""
        self._system = system

    def create_payment_method(
        self,
        method_type: PaymentMethodType,
        details: dict[str, str],
    ) -> PaymentMethod:
        """Construct the concrete strategy for `method_type`.

        **The Factory Method (A2 design patterns), preserved unchanged.** The mapping from an
        enumeration value to a concrete class exists in one place, so adding a mechanism means a new
        subclass and one branch here -- not hunting conditionals across `Payment` and `Invoice`.

        Args:
            method_type: Which mechanism to build.
            details: Raw form fields. Each strategy validates its own, so this method does not need
                to know what a card needs versus what cash needs.

        Raises:
            ValidationError: If the details are unusable for the chosen mechanism.
        """
        raise NotImplementedError("T24 -- Member A")

    def process_payment(
        self,
        invoice_id: str,
        amount_vnd: float,
        method_type: PaymentMethodType,
        details: dict[str, str],
    ) -> Payment:
        """Settle part or all of an invoice and issue a receipt.

        The multi-aggregate workflow of A2 scenario 7.3, now spanning three saves. Order matters:
        validate the amount against the invoice balance *before* processing, so a rejected amount
        never produces a receipt. Then process through the strategy, record the payment on the
        invoice (`Invoice.record_payment`, DD-04), and save both.

        Partial payment is supported per A2 assumption A8 -- `amount_vnd` may be less than the
        balance, leaving the invoice `PARTIALLY_PAID`.

        Raises:
            NotFoundError: If the invoice does not exist.
            ValidationError: If the amount is not positive or exceeds the outstanding balance.
            ConflictError: If the invoice is already settled or cancelled.
        """
        raise NotImplementedError("T24 -- Member A")

    def get_invoice(self, invoice_id: str) -> Invoice:
        """Return an invoice.

        Raises:
            NotFoundError: If it does not exist.
        """
        raise NotImplementedError("T24 -- Member A")

    def list_outstanding_invoices(self, customer_id: str | None = None) -> list[Invoice]:
        """Return unpaid and part-paid invoices, oldest first.

        The BA1 -> BA3 hand-off, read straight from `InvoiceRepository`. BA3 therefore works against
        seeded invoices even before BA1's order flow exists, which is what the specification's
        "fully functional, even when having dependency on other areas" requires.
        """
        raise NotImplementedError("T24 -- Member A")

    def list_payments_for_invoice(self, invoice_id: str) -> list[Payment]:
        """Return every payment recorded against an invoice, oldest first.

        Also the check that keeps DD-04 honest: these should sum to the invoice's `amount_paid_vnd`.
        """
        raise NotImplementedError("T24 -- Member A")

    def get_receipt(self, payment_id: str) -> Receipt:
        """Return the receipt issued for a payment.

        Raises:
            NotFoundError: If the payment does not exist or did not complete.
        """
        raise NotImplementedError("T24 -- Member A")

    def _now(self) -> datetime:
        """Return the current time. Overridable in tests -- see `OrderController._now`."""
        return datetime.now()
