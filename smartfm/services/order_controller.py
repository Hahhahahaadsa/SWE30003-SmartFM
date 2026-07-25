"""BA1 -- Order & Quotation.

**Frozen contract (T3). Owner: Member B.** The signatures and docstrings below are the M0 contract:
the route layer and the tests code against them, so they must not change without a `DECISIONS.md`
entry and Member A's review (IMPLEMENTATION_PLAN.md Sec.10, contract-drift protocol).

Preserved from A2: `OrderController` coordinates the place-order and quotation use cases, keeping
workflow logic out of `Order`, `Quotation` and `Invoice`. What changed is that it reaches its
aggregates through repositories rather than assuming they are in memory (Part I Sec.I.3).

Implementation rules for this class:

* Never mutate an aggregate without saving it in the same method. A half-saved workflow is worse
  than a failed one.
* Never import another controller. Areas communicate through persisted state (IMPLEMENTATION_PLAN
  Sec.3), which is what keeps the four workstreams independent.
* Validate at the route boundary with `Validator`; assume inputs here are already coerced to the
  right types. Business *rules* (can this order still be cancelled?) belong on the entity.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from smartfm.domain.entities import Customer, Invoice, Order, Quotation
from smartfm.domain.value_objects import Address, Cargo

if TYPE_CHECKING:  # pragma: no cover - typing only
    from smartfm.services.smartfm_system import SmartFMSystem


class OrderController:
    """Coordinates quotation, order placement, confirmation and invoicing."""

    def __init__(self, system: "SmartFMSystem") -> None:
        """Receive the composition root, which supplies the repositories this controller needs.

        Constructor injection rather than a global lookup: it is what makes the controller testable
        against a temporary store, and it keeps the dependency visible in the signature.
        """
        self._system = system

    def request_quotation(self, customer_id: str, cargo: Cargo) -> Quotation:
        """Price `cargo` for a customer and persist the resulting quotation.

        Delegates the calculation to `Quotation.create`, which selects a suitable vehicle type and
        applies the rate card (DD-03). This method's job is only to allocate the id, confirm the
        customer exists, and save.

        Raises:
            NotFoundError: If the customer does not exist.
            ValidationError: If no vehicle in the fleet can carry the cargo.
        """
        raise NotImplementedError("T20 -- Member B")

    def find_or_create_customer(
        self,
        company_name: str,
        contact_name: str,
        email: str,
        phone: str,
        address: Address,
    ) -> Customer:
        """Return the customer with this email, creating one if none exists.

        Resolves DD-05. A2 treats a guest as an access state rather than a class, but a B2B order
        must still reference a persisted customer. Matching on email because it is the one field a
        corporate contact will reproduce identically.
        """
        raise NotImplementedError("T20 -- Member B")

    def place_order(
        self,
        customer_id: str,
        branch_id: str,
        cargo: Cargo,
        pickup_address: Address,
        delivery_address: Address,
        handled_by_user_id: str,
        quotation_id: str | None = None,
    ) -> Order:
        """Create an order for a customer and attach its quotation.

        The order is left in `QUOTED` (or `DRAFT` if no quotation was supplied) -- it is not
        confirmed until the customer accepts, which is `confirm_order`'s job.

        Raises:
            NotFoundError: If the customer or branch does not exist.
        """
        raise NotImplementedError("T20 -- Member B")

    def confirm_order(self, order_id: str) -> Invoice:
        """Confirm an order and raise its invoice.

        The A2 scenario 7.1 step, now spanning two aggregates: `Order.confirm` guards the transition
        and `Invoice` is created from the quotation's estimated cost. Both are saved here, because
        an order confirmed without an invoice would be an inconsistent state.

        Raises:
            NotFoundError: If the order or its quotation does not exist.
            ConflictError: Unless the order is in `QUOTED`.
        """
        raise NotImplementedError("T20 -- Member B")

    def update_order_cargo(self, order_id: str, cargo: Cargo) -> Order:
        """Replace an unconfirmed order's cargo and discard the stale quotation.

        Supports the "change of mind" edit the marksheet requires evidence of (Area VI). The guard
        lives on `Order.update_cargo`, not here.

        Raises:
            ConflictError: If the order has already been confirmed.
        """
        raise NotImplementedError("T20 -- Member B")

    def cancel_order(self, order_id: str) -> Order:
        """Cancel an order, and its invoice if one was raised and nothing has been paid.

        Raises:
            ConflictError: If the order is already delivered or cancelled, or its invoice is
                part-paid.
        """
        raise NotImplementedError("T20 -- Member B")

    def get_order(self, order_id: str) -> Order:
        """Return an order.

        Raises:
            NotFoundError: If it does not exist.
        """
        raise NotImplementedError("T20 -- Member B")

    def list_orders(self, branch_id: str | None = None) -> list[Order]:
        """Return orders, newest first, optionally restricted to one branch."""
        raise NotImplementedError("T20 -- Member B")

    def list_confirmed_unassigned(self, branch_id: str | None = None) -> list[Order]:
        """Return confirmed orders with no approved assignment yet.

        The hand-off point to BA2: this is the work queue the assignment screen presents. Read
        through repositories rather than by calling `AssignmentController`, which is what keeps the
        two areas independently deployable (IMPLEMENTATION_PLAN Sec.3).
        """
        raise NotImplementedError("T20 -- Member B")

    def _now(self) -> datetime:
        """Return the current time.

        A seam, not a wrapper: overriding this in a test pins `datetime.now()` so quotation validity
        and report periods can be asserted deterministically.
        """
        return datetime.now()
