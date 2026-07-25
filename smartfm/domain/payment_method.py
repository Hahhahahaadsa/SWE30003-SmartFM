"""The payment-method Strategy family.

Assignment 2 justified Strategy here, and the detailed design keeps it unchanged -- a *non-change*
reported in Part I. Neither persistence nor the web UI gave any reason to alter it: `Payment` still
holds a `PaymentMethod` and delegates, so a new mechanism is a new subclass and nothing else
changes (Open-Closed).

The companion Factory Method lives on `PaymentController`, which is the single place a concrete
strategy is constructed. It is deliberately *not* here: A2 assigned that responsibility to the
controller, and putting a `create()` classmethod on `PaymentMethod` as well would give the design
two creation points, which is the exact scattering the pattern exists to prevent.

Processing is **simulated**. The specification states the implementation need not support real
payment options and that "some simple message will be sufficient".
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from smartfm.core.errors import ValidationError
from smartfm.core.validation import Validator
from smartfm.domain.enums import PaymentMethodType


@dataclass(frozen=True)
class PaymentResult:
    """The outcome of a simulated payment attempt.

    A value object rather than a bare bool: the reference and message are what the receipt and the
    confirmation screen display, and returning them together keeps the strategy's contract honest.
    """

    successful: bool
    reference: str
    message: str


class PaymentMethod(ABC):
    """Abstract payment mechanism.

    Never instantiated directly, satisfying the A2 heuristic that base classes are abstractions.
    Subclasses supply their own validation rules and their own simulated processing.
    """

    @property
    @abstractmethod
    def method_type(self) -> PaymentMethodType:
        """Return the enumeration member identifying this mechanism."""

    @property
    def label(self) -> str:
        """Return the mechanism's display name."""
        return self.method_type.label

    @abstractmethod
    def validate_details(self) -> None:
        """Raise `ValidationError` if the details captured for this payment are unusable."""

    @abstractmethod
    def process(self, amount_vnd: float, reference: str) -> PaymentResult:
        """Simulate settling `amount_vnd` and return the outcome.

        Args:
            amount_vnd: Amount to settle. Assumed already validated against the invoice balance
                by `Invoice.record_payment`.
            reference: The payment id, used to build a traceable transaction reference.
        """


class CashPayment(PaymentMethod):
    """Cash taken at a branch counter."""

    def __init__(self, received_by: str) -> None:
        """Initialise the strategy.

        Args:
            received_by: Name of the staff member accepting the cash. Cash has no external
                processor, so the accountable person *is* the audit trail.
        """
        self.received_by = received_by

    @property
    def method_type(self) -> PaymentMethodType:
        """Return `PaymentMethodType.CASH`."""
        return PaymentMethodType.CASH

    def validate_details(self) -> None:
        """Raise unless a receiving staff member was named."""
        Validator.required_text(self.received_by, "Received by")

    def process(self, amount_vnd: float, reference: str) -> PaymentResult:
        """Simulate accepting cash. Always succeeds -- the money is physically in hand."""
        self.validate_details()
        return PaymentResult(
            successful=True,
            reference=f"CASH-{reference}",
            message=f"Cash payment of {amount_vnd:,.0f} VND received by {self.received_by}.",
        )


class CardPayment(PaymentMethod):
    """Card payment which, in production, a third-party processor would settle (A2 assumption A7).

    Only the last four digits are retained. Storing a full card number in a JSON file would be
    indefensible even in coursework, and nothing downstream needs it.
    """

    def __init__(self, card_holder: str, card_number: str, expiry: str) -> None:
        """Initialise the strategy.

        Args:
            card_holder: Name printed on the card.
            card_number: Card number as entered. Only the last four digits are kept.
            expiry: Expiry in MM/YY form.
        """
        self.card_holder = card_holder
        self.card_last4 = str(card_number or "").strip()[-4:]
        self.expiry = expiry
        self._card_number = str(card_number or "").strip()

    @property
    def method_type(self) -> PaymentMethodType:
        """Return `PaymentMethodType.CARD`."""
        return PaymentMethodType.CARD

    def validate_details(self) -> None:
        """Raise unless the holder, number and expiry are all plausible."""
        Validator.required_text(self.card_holder, "Card holder name")
        digits = "".join(char for char in self._card_number if char.isdigit())
        if len(digits) < 13 or len(digits) > 19:
            raise ValidationError("Card number must be between 13 and 19 digits.", "card_number")
        expiry = Validator.required_text(self.expiry, "Expiry date", max_length=5)
        month, _, year = expiry.partition("/")
        if not (month.isdigit() and year.isdigit() and len(month) == 2 and len(year) == 2):
            raise ValidationError("Expiry date must be in MM/YY format.", "expiry")
        if not 1 <= int(month) <= 12:
            raise ValidationError("Expiry month must be between 01 and 12.", "expiry")

    def process(self, amount_vnd: float, reference: str) -> PaymentResult:
        """Simulate authorising the card. No transaction is performed (see module docstring)."""
        self.validate_details()
        return PaymentResult(
            successful=True,
            reference=f"CARD-{reference}",
            message=(
                f"Card payment of {amount_vnd:,.0f} VND simulated successfully "
                f"(card ending {self.card_last4}). No real transaction was performed."
            ),
        )
