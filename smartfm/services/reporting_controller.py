"""BA4 -- Reporting & Statistics.

**Owner: Member A. Implemented at T26.**

Preserved from A2: reporting is coordinated here rather than on `UserAccount`, so no entity becomes
a reporting god-class, and each expert object supplies only what it owns.

One change to note for Part I, responsibilities. In A2 scenario 7.4 the controller asks `Shipment`,
`VehicleAssignment` and `Payment` for their statistics. It now reads those aggregates from their
repositories and aggregates over them here. The alternative -- a `statistics()` method on each
entity -- was rejected: one shipment cannot compute a fleet utilisation rate, so the responsibility
would have sat with an object that lacks the information. Aggregating across many aggregates
belongs to the controller (Information Expert applied to the *set*, not the element).

`ReportingController` reads repositories directly rather than calling the other three controllers
(open item DD-13, resolved in favour of repositories): controller-to-controller calls would couple
the four areas at compile time, which the parallel-development strategy exists to prevent.

**Branch filtering.** Under DD-01 a `Shipment` does not carry a branch -- its `Order` does. Every
branch-filtered report therefore resolves order ids first (`_order_ids_for_branch`). That is the
cost of the aggregate boundary decision, paid explicitly rather than by denormalising a branch id
onto every aggregate.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Callable, Iterable

from smartfm.core.errors import ValidationError
from smartfm.domain.enums import (
    AssignmentStatus,
    InvoiceStatus,
    OrderStatus,
    PaymentStatus,
    ReportType,
    ShipmentStatus,
)
from smartfm.domain.value_objects import Report

if TYPE_CHECKING:  # pragma: no cover - typing only
    from smartfm.services.smartfm_system import SmartFMSystem

#: Order states that still need operational attention -- neither finished nor abandoned.
_OPEN_ORDER_STATES = (
    OrderStatus.DRAFT,
    OrderStatus.QUOTED,
    OrderStatus.CONFIRMED,
    OrderStatus.ASSIGNED,
    OrderStatus.IN_TRANSIT,
)

#: Shipments still moving.
_ACTIVE_SHIPMENT_STATES = (
    ShipmentStatus.SCHEDULED,
    ShipmentStatus.PICKED_UP,
    ShipmentStatus.IN_TRANSIT,
)

#: Invoices that still owe money.
_OUTSTANDING_INVOICE_STATES = (InvoiceStatus.UNPAID, InvoiceStatus.PARTIALLY_PAID)


class ReportingController:
    """Compiles operational and financial reports over a chosen period."""

    def __init__(self, system: "SmartFMSystem") -> None:
        """Receive the composition root, which supplies the repositories this controller needs."""
        self._system = system

    # --- Reports -------------------------------------------------------------------

    def shipment_report(
        self,
        period_start: datetime,
        period_end: datetime,
        branch_id: str | None = None,
    ) -> Report:
        """Report shipment activity for a period: volumes, status mix, on-time rate.

        Raises:
            ValidationError: If `period_end` is not after `period_start`.
        """
        self._validate_period(period_start, period_end)
        order_ids = self._order_ids_for_branch(branch_id)

        shipments = [
            shipment
            for shipment in self._system.shipments.list_all()
            if self._within(shipment.created_at, period_start, period_end)
            and (order_ids is None or shipment.order_id in order_ids)
        ]

        rows = []
        delivered = on_time = 0
        for shipment in sorted(shipments, key=lambda item: item.created_at):
            is_delivered = shipment.status is ShipmentStatus.DELIVERED
            punctual = is_delivered and self._was_on_time(shipment)
            delivered += int(is_delivered)
            on_time += int(punctual)

            rows.append(
                {
                    "shipment_id": shipment.id,
                    "order_id": shipment.order_id,
                    "status": shipment.status.label,
                    "pickup_at": shipment.schedule.pickup_at.strftime("%Y-%m-%d %H:%M"),
                    "delivery_at": shipment.schedule.delivery_at.strftime("%Y-%m-%d %H:%M"),
                    "planned_hours": round(shipment.schedule.duration_hours, 1),
                    "tracking_events": len(shipment.tracking_updates),
                    "on_time": "Yes" if punctual else ("No" if is_delivered else "-"),
                }
            )

        status_mix = self._count_by(shipments, lambda item: item.status.label)

        return Report(
            report_type=ReportType.SHIPMENT,
            period_start=period_start,
            period_end=period_end,
            generated_at=self._now(),
            rows=tuple(rows),
            totals={
                "total_shipments": len(shipments),
                "delivered": delivered,
                "in_progress": sum(
                    1 for item in shipments if item.status in _ACTIVE_SHIPMENT_STATES
                ),
                "cancelled": sum(
                    1 for item in shipments if item.status is ShipmentStatus.CANCELLED
                ),
                # Percentage of *delivered* shipments, not of all: counting a shipment still in
                # transit as "not on time" would understate performance.
                "on_time_delivered": on_time,
                "on_time_rate_pct": self._percentage(on_time, delivered),
                "status_mix": status_mix,
            },
        )

    def resource_utilisation_report(
        self,
        period_start: datetime,
        period_end: datetime,
        branch_id: str | None = None,
    ) -> Report:
        """Report vehicle and driver utilisation for a period.

        Derived from `VehicleAssignment` records, which is what A2 assigned the responsibility to.

        Raises:
            ValidationError: If `period_end` is not after `period_start`.
        """
        self._validate_period(period_start, period_end)
        order_ids = self._order_ids_for_branch(branch_id)

        assignments = [
            assignment
            for assignment in self._system.assignments.list_all()
            if self._within(assignment.requested_at, period_start, period_end)
            and (order_ids is None or assignment.order_id in order_ids)
        ]

        vehicles = self._system.vehicles.list_all()
        drivers = self._system.drivers.list_all()
        if branch_id:
            vehicles = [item for item in vehicles if item.branch_id == branch_id]
            drivers = [item for item in drivers if item.branch_id == branch_id]

        per_vehicle = self._count_by(assignments, lambda item: item.vehicle_id)
        per_driver = self._count_by(assignments, lambda item: item.driver_id)

        rows = []
        for vehicle in sorted(vehicles, key=lambda item: item.registration_number):
            used = per_vehicle.get(vehicle.id, 0)
            rows.append(
                {
                    "vehicle_id": vehicle.id,
                    "registration": vehicle.registration_number,
                    "type": vehicle.vehicle_type.name,
                    "status": vehicle.status.label,
                    "assignments": used,
                    "utilised": "Yes" if used else "No",
                }
            )

        vehicles_used = sum(1 for vehicle in vehicles if per_vehicle.get(vehicle.id))
        drivers_used = sum(1 for driver in drivers if per_driver.get(driver.id))

        return Report(
            report_type=ReportType.RESOURCE_UTILISATION,
            period_start=period_start,
            period_end=period_end,
            generated_at=self._now(),
            rows=tuple(rows),
            totals={
                "total_assignments": len(assignments),
                "approved": sum(
                    1 for item in assignments if item.status is AssignmentStatus.APPROVED
                ),
                "rejected": sum(
                    1 for item in assignments if item.status is AssignmentStatus.REJECTED
                ),
                "pending": sum(
                    1 for item in assignments if item.status is AssignmentStatus.PENDING_APPROVAL
                ),
                "fleet_size": len(vehicles),
                "vehicles_used": vehicles_used,
                "vehicle_utilisation_pct": self._percentage(vehicles_used, len(vehicles)),
                "driver_count": len(drivers),
                "drivers_used": drivers_used,
                "driver_utilisation_pct": self._percentage(drivers_used, len(drivers)),
            },
        )

    def financial_report(
        self,
        period_start: datetime,
        period_end: datetime,
        branch_id: str | None = None,
    ) -> Report:
        """Report invoiced value, payments received and outstanding balances for a period.

        Raises:
            ValidationError: If `period_end` is not after `period_start`.
        """
        self._validate_period(period_start, period_end)
        order_ids = self._order_ids_for_branch(branch_id)

        invoices = [
            invoice
            for invoice in self._system.invoices.list_all()
            if self._within(invoice.issued_at, period_start, period_end)
            and (order_ids is None or invoice.order_id in order_ids)
        ]
        invoice_ids = {invoice.id for invoice in invoices}

        # Payments are counted by *when they were taken*, not by when the invoice was raised --
        # otherwise cash received this month against last month's invoice vanishes from both
        # reports.
        payments = [
            payment
            for payment in self._system.payments.list_all()
            if self._within(payment.created_at, period_start, period_end)
            and payment.status is PaymentStatus.COMPLETED
            and (order_ids is None or payment.invoice_id in invoice_ids)
        ]

        customers = {customer.id: customer for customer in self._system.customers.list_all()}

        rows = []
        for invoice in sorted(invoices, key=lambda item: item.issued_at):
            customer = customers.get(invoice.customer_id)
            rows.append(
                {
                    "invoice_id": invoice.id,
                    "order_id": invoice.order_id,
                    "customer": customer.company_name if customer else invoice.customer_id,
                    "issued_at": invoice.issued_at.strftime("%Y-%m-%d"),
                    "billed_vnd": invoice.billed_amount_vnd,
                    "paid_vnd": invoice.amount_paid_vnd,
                    "balance_vnd": invoice.balance_vnd,
                    "status": invoice.status.label,
                }
            )

        billed = sum(invoice.billed_amount_vnd for invoice in invoices)
        received = sum(payment.amount_vnd for payment in payments)
        outstanding = sum(
            invoice.balance_vnd
            for invoice in invoices
            if invoice.status in _OUTSTANDING_INVOICE_STATES
        )

        return Report(
            report_type=ReportType.FINANCIAL,
            period_start=period_start,
            period_end=period_end,
            generated_at=self._now(),
            rows=tuple(rows),
            totals={
                "invoice_count": len(invoices),
                "total_billed_vnd": billed,
                "total_received_vnd": received,
                "total_outstanding_vnd": outstanding,
                "collection_rate_pct": self._percentage(received, billed),
                "payment_count": len(payments),
                "settled_invoices": sum(
                    1 for invoice in invoices if invoice.status is InvoiceStatus.PAID
                ),
                "method_mix": self._count_by(payments, lambda item: item.method_type.label),
            },
        )

    def dashboard_summary(self, branch_id: str | None = None) -> dict[str, object]:
        """Return the headline counts for the home screen.

        Not a `Report`: the dashboard is a live snapshot with no period, and forcing it into the
        report structure would mean inventing period bounds that mean nothing.

        Keys: `open_orders`, `pending_approvals`, `active_shipments`, `outstanding_invoice_total`.
        """
        order_ids = self._order_ids_for_branch(branch_id)

        open_orders = [
            order
            for order in self._system.orders.list_all()
            if order.status in _OPEN_ORDER_STATES and (order_ids is None or order.id in order_ids)
        ]
        pending = [
            assignment
            for assignment in self._system.assignments.list_all()
            if assignment.status is AssignmentStatus.PENDING_APPROVAL
            and (order_ids is None or assignment.order_id in order_ids)
        ]
        active = [
            shipment
            for shipment in self._system.shipments.list_all()
            if shipment.status in _ACTIVE_SHIPMENT_STATES
            and (order_ids is None or shipment.order_id in order_ids)
        ]
        outstanding = sum(
            invoice.balance_vnd
            for invoice in self._system.invoices.list_all()
            if invoice.status in _OUTSTANDING_INVOICE_STATES
            and (order_ids is None or invoice.order_id in order_ids)
        )

        return {
            "open_orders": len(open_orders),
            "pending_approvals": len(pending),
            "active_shipments": len(active),
            "outstanding_invoice_total": outstanding,
        }

    # --- Helpers -------------------------------------------------------------------

    def _order_ids_for_branch(self, branch_id: str | None) -> set[str] | None:
        """Return the ids of orders handled at `branch_id`, or None for "every branch".

        None rather than "all ids" so callers can skip filtering entirely in the common case, and
        so an empty branch is distinguishable from an unfiltered query.
        """
        if not branch_id:
            return None
        return {
            order.id for order in self._system.orders.list_all() if order.branch_id == branch_id
        }

    @staticmethod
    def _validate_period(period_start: datetime, period_end: datetime) -> None:
        """Raise unless the period is the right way round."""
        if period_end <= period_start:
            raise ValidationError("The end of the period must be after the start.", "period_end")

    @staticmethod
    def _within(moment: datetime, period_start: datetime, period_end: datetime) -> bool:
        """Return True if `moment` falls in the period. Inclusive at both ends."""
        return period_start <= moment <= period_end

    @staticmethod
    def _was_on_time(shipment) -> bool:
        """Return True if the shipment's final tracking event beat its planned delivery time."""
        latest = shipment.latest_update
        if latest is None:
            return False
        return latest.recorded_at <= shipment.schedule.delivery_at

    @staticmethod
    def _count_by(items: Iterable, key: Callable[[object], str]) -> dict[str, int]:
        """Return a count of `items` grouped by `key`."""
        counts: dict[str, int] = {}
        for item in items:
            name = key(item)
            counts[name] = counts.get(name, 0) + 1
        return counts

    @staticmethod
    def _percentage(part: float, whole: float) -> float:
        """Return `part` as a percentage of `whole`, or 0.0 when `whole` is zero.

        Returning zero rather than raising: an empty period is a legitimate query, and a report
        that crashes because nothing happened is worse than one that says nothing happened.
        """
        if not whole:
            return 0.0
        return round(part / whole * 100, 1)

    def _now(self) -> datetime:
        """Return the current time. Overridable in tests -- see `OrderController._now`."""
        return datetime.now()
