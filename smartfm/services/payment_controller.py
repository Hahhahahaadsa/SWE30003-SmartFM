"""BA3 -- Payment & Invoicing.

**Owner: Member A. Implemented at T24.**

This controller carries A2's Factory Method: it is the single place a concrete `PaymentMethod` is
constructed. That responsibility is preserved exactly, and `create_payment_method` below is where
it lives -- deliberately not a classmethod on `PaymentMethod`, because two creation points would
defeat the pattern's purpose.

Payment processing is **simulated**. The specification states the implementation need not support
real payment options and that a simple confirmation message suffices.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from smartfm.core.errors import NotFoundError
from smartfm.core.validation import Validator
from smartfm.domain.entities import Invoice, Payment
from smartfm.domain.enums import InvoiceStatus, PaymentMethodType
from smartfm.domain.payment_method import CardPayment, CashPayment, PaymentMethod
from smartfm.domain.value_objects import Receipt

if TYPE_CHECKING:  # pragma: no cover - typing only
    from smartfm.services.smartfm_system import SmartFMSystem

#: Invoice states that still owe money, so still appear on the "to settle" screen.
_OUTSTANDING = (InvoiceStatus.UNPAID, InvoiceStatus.PARTIALLY_PAID)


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
        if method_type is PaymentMethodType.CASH:
            method: PaymentMethod = CashPayment(received_by=details.get("received_by", ""))
        else:
            method = CardPayment(
                card_holder=details.get("card_holder", ""),
                card_number=details.get("card_number", ""),
                expiry=details.get("expiry", ""),
            )

        # Fail here, before any Payment exists. A strategy that validates only inside `process`
        # would leave a persisted FAILED payment behind every mistyped card number.
        method.validate_details()
        return method

    def process_payment(
        self,
        invoice_id: str,
        amount_vnd: float,
        method_type: PaymentMethodType,
        details: dict[str, str],
    ) -> Payment:
        """Settle part or all of an invoice and issue a receipt.

        The multi-aggregate workflow of A2 scenario 7.3. Order matters and is the whole point:

        1. load the invoice;
        2. **check the amount against the balance before processing** (`ensure_can_accept`), so a
           rejected amount never reaches the strategy and never produces a receipt;
        3. build the concrete strategy (Factory Method) and validate its details;
        4. process, which is where the `Receipt` is created (Strategy);
        5. record the payment on the invoice and save **both** aggregates.

        Partial payment is supported per A2 assumption A8 -- `amount_vnd` may be less than the
        balance, leaving the invoice `PARTIALLY_PAID`.

        Raises:
            NotFoundError: If the invoice does not exist.
            ValidationError: If the amount is not positive, exceeds the outstanding balance, or the
                payment details are unusable.
            ConflictError: If the invoice is already settled or cancelled.
        """
        invoice = self._system.invoices.get_or_raise(invoice_id)
        amount_vnd = Validator.positive_number(amount_vnd, "Payment amount")

        invoice.ensure_can_accept(amount_vnd)
        method = self.create_payment_method(method_type, details)

        payment = Payment(
            entity_id=self._system.payments.next_id(),
            invoice_id=invoice.id,
            amount_vnd=amount_vnd,
            method_type=method.method_type,
            created_at=self._now(),
        )
        payment.process_with(method, now=self._now())

        if payment.is_successful:
            invoice.record_payment(amount_vnd)
            self._system.invoices.update(invoice)

        # The payment is stored either way. A failed attempt is part of the audit trail, and
        # discarding it would hide the fact that settlement was tried.
        self._system.payments.add(payment)
        return payment

    def get_invoice(self, invoice_id: str) -> Invoice:
        """Return an invoice.

        Raises:
            NotFoundError: If it does not exist.
        """
        return self._system.invoices.get_or_raise(invoice_id)

    def list_outstanding_invoices(self, customer_id: str | None = None) -> list[Invoice]:
        """Return unpaid and part-paid invoices, oldest first.

        The BA1 -> BA3 hand-off, read straight from `InvoiceRepository`. BA3 therefore works against
        seeded invoices even before BA1's order flow exists, which is what the specification's
        "fully functional, even when having dependency on other areas" requires.

        Oldest first because the oldest debt is the one to chase.
        """
        invoices = self._system.invoices.find(lambda invoice: invoice.status in _OUTSTANDING)
        if customer_id:
            invoices = [item for item in invoices if item.customer_id == customer_id]
        return sorted(invoices, key=lambda item: item.issued_at)

    def list_all_invoices(self, customer_id: str | None = None) -> list[Invoice]:
        """Return every invoice, newest first.

        Settled invoices are still needed -- a receipt has to remain reachable after payment.
        """
        invoices = self._system.invoices.list_all()
        if customer_id:
            invoices = [item for item in invoices if item.customer_id == customer_id]
        return sorted(invoices, key=lambda item: item.issued_at, reverse=True)

    def list_payments_for_invoice(self, invoice_id: str) -> list[Payment]:
        """Return every payment recorded against an invoice, oldest first.

        Also the check that keeps DD-04 honest: the successful ones should sum to the invoice's
        `amount_paid_vnd`.
        """
        payments = self._system.payments.find(lambda item: item.invoice_id == invoice_id)
        return sorted(payments, key=lambda item: item.created_at)

    def get_payment(self, payment_id: str) -> Payment:
        """Return a payment.

        Raises:
            NotFoundError: If it does not exist.
        """
        return self._system.payments.get_or_raise(payment_id)

    def get_receipt(self, payment_id: str) -> Receipt:
        """Return the receipt issued for a payment.

        Raises:
            NotFoundError: If the payment does not exist, or did not complete -- an unsuccessful
                payment has no receipt, and saying so is more useful than returning None for the
                caller to trip over.
        """
        payment = self._system.payments.get_or_raise(payment_id)
        if payment.receipt is None:
            raise NotFoundError(f"Payment {payment.id} did not complete, so no receipt was issued.")
        return payment.receipt

    def _now(self) -> datetime:
        """Return the current time. Overridable in tests -- see `OrderController._now`."""
        return datetime.now()
