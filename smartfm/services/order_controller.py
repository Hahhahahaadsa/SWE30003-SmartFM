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

from smartfm.core.errors import ConflictError
from smartfm.core.validation import Validator
from smartfm.domain.entities import Customer, Invoice, Order, Quotation
from smartfm.domain.enums import AssignmentStatus, OrderStatus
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
        self._system.customers.get_or_raise(customer_id)
        quotation_id = self._system.quotations.next_id()
        quotation = Quotation.create(
            entity_id=quotation_id,
            customer_id=customer_id,
            cargo=cargo,
            now=self._now(),
        )
        self._system.quotations.add(quotation)
        return quotation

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
        valid_email = Validator.email(email)
        existing = self._system.customers.find_one(lambda c: c.email == valid_email)
        if existing is not None:
            return existing

        customer = Customer(
            entity_id=self._system.customers.next_id(),
            company_name=company_name,
            contact_name=contact_name,
            email=valid_email,
            phone=phone,
            address=address,
        )
        self._system.customers.add(customer)
        return customer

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
        self._system.customers.get_or_raise(customer_id)
        self._system.branches.get_or_raise(branch_id)
        if handled_by_user_id:
            self._system.users.get_or_raise(handled_by_user_id)

        status = OrderStatus.DRAFT
        if quotation_id:
            self._system.quotations.get_or_raise(quotation_id)
            status = OrderStatus.QUOTED

        order = Order(
            entity_id=self._system.orders.next_id(),
            customer_id=customer_id,
            branch_id=branch_id,
            cargo=cargo,
            pickup_address=pickup_address,
            delivery_address=delivery_address,
            created_at=self._now(),
            quotation_id=quotation_id,
            handled_by_user_id=handled_by_user_id,
            status=status,
        )
        self._system.orders.add(order)
        return order

    def confirm_order(self, order_id: str) -> Invoice:
        """Confirm an order and raise its invoice.

        The A2 scenario 7.1 step, now spanning two aggregates: `Order.confirm` guards the transition
        and `Invoice` is created from the quotation's estimated cost. Both are saved here, because
        an order confirmed without an invoice would be an inconsistent state.

        Raises:
            NotFoundError: If the order or its quotation does not exist.
            ConflictError: Unless the order is in `QUOTED`.
        """
        order = self._system.orders.get_or_raise(order_id)
        if not order.quotation_id:
            raise ConflictError(f"Order {order_id} has no quotation and cannot be confirmed.")

        quotation = self._system.quotations.get_or_raise(order.quotation_id)

        invoice = Invoice(
            entity_id=self._system.invoices.next_id(),
            order_id=order.id,
            customer_id=order.customer_id,
            billed_amount_vnd=quotation.estimated_cost_vnd,
            issued_at=self._now(),
        )

        order.confirm(invoice.id)

        self._system.invoices.add(invoice)
        self._system.orders.update(order)
        return invoice

    def update_order_cargo(self, order_id: str, cargo: Cargo) -> Order:
        """Replace an unconfirmed order's cargo and discard the stale quotation.

        Supports the "change of mind" edit the marksheet requires evidence of (Area VI). The guard
        lives on `Order.update_cargo`, not here.

        Raises:
            ConflictError: If the order has already been confirmed.
        """
        order = self._system.orders.get_or_raise(order_id)
        order.update_cargo(cargo)
        self._system.orders.update(order)
        return order

    def cancel_order(self, order_id: str) -> Order:
        """Cancel an order, and its invoice if one was raised and nothing has been paid.

        Raises:
            ConflictError: If the order is already delivered or cancelled, or its invoice is
                part-paid.
        """
        order = self._system.orders.get_or_raise(order_id)
        order.cancel()

        if order.invoice_id:
            invoice = self._system.invoices.get(order.invoice_id)
            if invoice:
                invoice.cancel()
                self._system.invoices.update(invoice)

        self._system.orders.update(order)
        return order

    def get_order(self, order_id: str) -> Order:
        """Return an order.

        Raises:
            NotFoundError: If it does not exist.
        """
        return self._system.orders.get_or_raise(order_id)

    def list_orders(self, branch_id: str | None = None) -> list[Order]:
        """Return orders, newest first, optionally restricted to one branch."""
        orders = self._system.orders.list_all()
        if branch_id:
            orders = [o for o in orders if o.branch_id == branch_id]
        return sorted(orders, key=lambda o: o.created_at, reverse=True)

    def list_confirmed_unassigned(self, branch_id: str | None = None) -> list[Order]:
        """Return confirmed orders that no live assignment has claimed.

        The hand-off point to BA2: this is the work queue the assignment screen presents. An order
        is excluded once an assignment for it is pending approval or approved; a rejected
        assignment releases its order back into the queue, which is the counterpart of the
        release-on-rejection rule for vehicles and drivers.

        Read through repositories rather than by calling `AssignmentController`, which is what keeps
        the two areas independently deployable (IMPLEMENTATION_PLAN Sec.3).
        """
        orders = self._system.orders.find(lambda o: o.status == OrderStatus.CONFIRMED)
        if branch_id:
            orders = [o for o in orders if o.branch_id == branch_id]

        # An order whose assignment is still awaiting approval is confirmed but already spoken
        # for. Filtering on order status alone would leave it in this queue while it also sits in
        # the approval queue, and a second assignment could then be proposed against it with a
        # different vehicle. Read the assignment store directly rather than calling
        # `AssignmentController`: that is what keeps the two areas independent (CN4).
        spoken_for = {
            assignment.order_id
            for assignment in self._system.assignments.find(
                lambda a: a.status in (AssignmentStatus.PENDING_APPROVAL, AssignmentStatus.APPROVED)
            )
        }
        orders = [o for o in orders if o.id not in spoken_for]
        return sorted(orders, key=lambda o: o.created_at, reverse=True)

    def _now(self) -> datetime:
        """Return the current time.

        A seam, not a wrapper: overriding this in a test pins `datetime.now()` so quotation validity
        and report periods can be asserted deterministically.
        """
        return datetime.now()
