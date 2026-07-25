"""BA4 -- Reporting & Statistics.

**Frozen contract (T3). Owner: Member A**, implemented at T26.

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
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from smartfm.domain.value_objects import Report

if TYPE_CHECKING:  # pragma: no cover - typing only
    from smartfm.services.smartfm_system import SmartFMSystem


class ReportingController:
    """Compiles operational and financial reports over a chosen period."""

    def __init__(self, system: "SmartFMSystem") -> None:
        """Receive the composition root, which supplies the repositories this controller needs."""
        self._system = system

    def shipment_report(
        self,
        period_start: datetime,
        period_end: datetime,
        branch_id: str | None = None,
    ) -> Report:
        """Report shipment activity for a period: volumes, on-time rate, status mix.

        Raises:
            ValidationError: If `period_end` is not after `period_start`.
        """
        raise NotImplementedError("T26 -- Member A")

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
        raise NotImplementedError("T26 -- Member A")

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
        raise NotImplementedError("T26 -- Member A")

    def dashboard_summary(self, branch_id: str | None = None) -> dict[str, object]:
        """Return the headline counts for the home screen.

        Not a `Report`: the dashboard is a live snapshot with no period, and forcing it into the
        report structure would mean inventing period bounds that mean nothing.

        Keys: `open_orders`, `pending_approvals`, `active_shipments`, `outstanding_invoice_total`.
        """
        raise NotImplementedError("T26 -- Member A")

    def _now(self) -> datetime:
        """Return the current time. Overridable in tests -- see `OrderController._now`."""
        return datetime.now()
