"""Tests for BA4 -- Reporting & Statistics (T26).

Reporting reads other areas' aggregates through repositories, so these tests double as evidence
for the specification's requirement that each area be functional despite its dependencies: they
run against seeded data with no BA1 or BA2 code involved.
"""

from __future__ import annotations

from datetime import datetime

import pytest

from smartfm.core.errors import ValidationError
from smartfm.domain.enums import PaymentMethodType, ReportType

#: Wide enough to cover the whole seeded dataset (July 2026).
PERIOD_START = datetime(2026, 7, 1)
PERIOD_END = datetime(2026, 7, 31, 23, 59)


@pytest.fixture
def reports(system):
    """The reporting controller wired to a temporary store."""
    return system.reporting_controller


class TestPeriodValidation:
    @pytest.mark.parametrize(
        "method",
        ["shipment_report", "resource_utilisation_report", "financial_report"],
    )
    def test_an_end_before_the_start_is_rejected(self, reports, method):
        with pytest.raises(ValidationError):
            getattr(reports, method)(PERIOD_END, PERIOD_START)

    @pytest.mark.parametrize(
        "method",
        ["shipment_report", "resource_utilisation_report", "financial_report"],
    )
    def test_a_zero_length_period_is_rejected(self, reports, method):
        with pytest.raises(ValidationError):
            getattr(reports, method)(PERIOD_START, PERIOD_START)

    def test_an_empty_period_reports_nothing_rather_than_failing(self, reports):
        """A period with no activity is a legitimate query, not an error."""
        report = reports.financial_report(datetime(2020, 1, 1), datetime(2020, 12, 31))
        assert report.totals["invoice_count"] == 0
        assert report.totals["collection_rate_pct"] == 0.0


class TestShipmentReport:
    def test_reports_the_seeded_shipment(self, reports):
        report = reports.shipment_report(PERIOD_START, PERIOD_END)
        assert report.report_type is ReportType.SHIPMENT
        assert report.totals["total_shipments"] == 1
        assert report.totals["delivered"] == 1

    def test_the_delivered_shipment_was_on_time(self, reports):
        """Seeded SHP-0001 delivered 15:20 against a 16:00 plan."""
        report = reports.shipment_report(PERIOD_START, PERIOD_END)
        assert report.totals["on_time_delivered"] == 1
        assert report.totals["on_time_rate_pct"] == 100.0

    def test_rows_carry_the_detail_the_screen_needs(self, reports):
        row = reports.shipment_report(PERIOD_START, PERIOD_END).rows[0]
        assert row["shipment_id"] == "SHP-0001"
        assert row["order_id"] == "ORD-0003"
        assert row["tracking_events"] == 3

    def test_a_title_is_derived_from_the_type(self, reports):
        assert reports.shipment_report(PERIOD_START, PERIOD_END).title == "Shipment Report"

    def test_branch_filtering_uses_the_order_not_the_shipment(self, reports):
        """DD-01: a Shipment has no branch; its Order does."""
        included = reports.shipment_report(PERIOD_START, PERIOD_END, branch_id="BRN-0001")
        excluded = reports.shipment_report(PERIOD_START, PERIOD_END, branch_id="BRN-0002")
        assert included.totals["total_shipments"] == 1
        assert excluded.totals["total_shipments"] == 0


class TestResourceUtilisationReport:
    def test_counts_the_seeded_assignment(self, reports):
        report = reports.resource_utilisation_report(PERIOD_START, PERIOD_END)
        assert report.totals["total_assignments"] == 1
        assert report.totals["approved"] == 1

    def test_every_vehicle_appears_even_when_unused(self, reports, system):
        """A utilisation report that hides idle vehicles cannot show utilisation."""
        report = reports.resource_utilisation_report(PERIOD_START, PERIOD_END)
        assert len(report.rows) == system.vehicles.count()
        assert any(row["utilised"] == "No" for row in report.rows)

    def test_utilisation_is_a_percentage_of_the_fleet(self, reports):
        report = reports.resource_utilisation_report(PERIOD_START, PERIOD_END)
        assert report.totals["fleet_size"] == 8
        assert report.totals["vehicles_used"] == 1
        assert report.totals["vehicle_utilisation_pct"] == 12.5

    def test_branch_filtering_narrows_the_fleet(self, reports):
        report = reports.resource_utilisation_report(PERIOD_START, PERIOD_END, branch_id="BRN-0003")
        assert report.totals["fleet_size"] == 1
        assert report.totals["vehicles_used"] == 0


class TestFinancialReport:
    def test_totals_the_seeded_invoices(self, reports):
        report = reports.financial_report(PERIOD_START, PERIOD_END)
        assert report.totals["invoice_count"] == 3
        assert report.totals["total_billed_vnd"] == 1_750_000 + 5_412_000 + 7_700_000

    def test_counts_only_completed_payments(self, reports):
        report = reports.financial_report(PERIOD_START, PERIOD_END)
        assert report.totals["total_received_vnd"] == 2_000_000 + 7_700_000
        assert report.totals["payment_count"] == 2

    def test_outstanding_is_the_sum_of_open_balances(self, reports):
        report = reports.financial_report(PERIOD_START, PERIOD_END)
        assert report.totals["total_outstanding_vnd"] == 1_750_000 + 3_412_000

    def test_the_method_mix_is_broken_down(self, reports):
        mix = reports.financial_report(PERIOD_START, PERIOD_END).totals["method_mix"]
        assert mix == {"Cash": 1, "Card": 1}

    def test_rows_resolve_the_customer_name(self, reports):
        rows = reports.financial_report(PERIOD_START, PERIOD_END).rows
        assert any(row["customer"] == "Saigon Fresh Foods JSC" for row in rows)

    def test_a_new_payment_moves_the_figures(self, reports, system):
        """BA3 and BA4 meet only through the repositories -- no controller calls the other."""
        before = reports.financial_report(PERIOD_START, PERIOD_END).totals["total_outstanding_vnd"]
        system.payment_controller.process_payment(
            "INV-0001", 750_000, PaymentMethodType.CASH, {"received_by": "Tester"}
        )
        after = reports.financial_report(PERIOD_START, PERIOD_END).totals["total_outstanding_vnd"]
        assert after == before - 750_000


class TestDashboardSummary:
    def test_returns_the_four_headline_figures(self, reports):
        summary = reports.dashboard_summary()
        assert set(summary) == {
            "open_orders",
            "pending_approvals",
            "active_shipments",
            "outstanding_invoice_total",
        }

    def test_open_orders_exclude_delivered_and_cancelled(self, reports):
        """ORD-0001 and ORD-0002 are confirmed; ORD-0003 is delivered."""
        assert reports.dashboard_summary()["open_orders"] == 2

    def test_outstanding_matches_the_financial_report(self, reports):
        summary = reports.dashboard_summary()
        report = reports.financial_report(PERIOD_START, PERIOD_END)
        assert summary["outstanding_invoice_total"] == report.totals["total_outstanding_vnd"]

    def test_no_pending_approvals_in_the_seed(self, reports):
        assert reports.dashboard_summary()["pending_approvals"] == 0

    def test_branch_scoping(self, reports):
        assert reports.dashboard_summary(branch_id="BRN-0001")["open_orders"] == 1
        assert reports.dashboard_summary(branch_id="BRN-0002")["open_orders"] == 1


class TestDashboardRoute:
    def test_the_dashboard_shows_live_figures(self, signed_in_client):
        response = signed_in_client.get("/")
        assert response.status_code == 200
        assert b"Open orders" in response.data
        assert b"Outstanding" in response.data

    def test_the_foundation_placeholder_is_gone(self, signed_in_client):
        assert b"Foundation build (M1)" not in signed_in_client.get("/").data
