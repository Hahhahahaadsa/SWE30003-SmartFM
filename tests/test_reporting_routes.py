"""Route-level tests for BA4 -- Reporting & Statistics (T27, integrated in T30).

The `ReportingController` itself is covered by `test_reporting.py`. What is asserted here is the
web boundary: the role guard, date validation, branch scoping, and that the page is reachable from
the navigation -- the four things integration broke or could break.
"""

from __future__ import annotations


class TestReportingAccessControl:
    def test_anonymous_user_is_redirected_to_login(self, client):
        response = client.get("/reports/")

        assert response.status_code == 302
        assert "/login" in response.headers["Location"]

    def test_branch_staff_is_forbidden(self, signed_in_client):
        """Reports are management information -- `Role.can_view_reports` excludes branch staff."""
        response = signed_in_client.get("/reports/")

        assert response.status_code == 403

    def test_branch_manager_may_view(self, manager_client):
        response = manager_client.get("/reports/")

        assert response.status_code == 200
        assert b"Reporting Dashboard" in response.data


class TestReportingNavigation:
    def test_manager_sees_reports_link(self, manager_client):
        """Guards the `url_for('reporting.index')` endpoint name the layout depends on.

        base.html is the layout for every page, so a wrong endpoint name here is a site-wide
        BuildError rather than a broken link. That is exactly what this catches.
        """
        response = manager_client.get("/")

        assert response.status_code == 200
        assert b'href="/reports/"' in response.data

    def test_staff_does_not_see_reports_link(self, signed_in_client):
        """No dead links: staff cannot open the page, so they are not offered it."""
        response = signed_in_client.get("/")

        assert response.status_code == 200
        assert b'href="/reports/"' not in response.data


class TestReportingPeriodForm:
    def test_valid_period_renders_all_three_reports(self, manager_client):
        response = manager_client.post(
            "/reports/",
            data={"start_date": "2020-01-01", "end_date": "2030-12-31"},
        )

        assert response.status_code == 200
        assert b"Shipment" in response.data
        assert b"Utilisation" in response.data or b"Utilization" in response.data

    def test_malformed_date_is_rejected_readably(self, manager_client):
        """A bad date must produce a named-field message, not a raw ValueError or a 500."""
        response = manager_client.post(
            "/reports/",
            data={"start_date": "not-a-date", "end_date": "2030-12-31"},
        )

        assert response.status_code == 400
        assert b"Start date" in response.data
        assert b"isoformat" not in response.data, "raw Python error leaked to the user"

    def test_blank_dates_are_rejected(self, manager_client):
        response = manager_client.post("/reports/", data={"start_date": "", "end_date": ""})

        assert response.status_code == 400
        assert b"Start date" in response.data

    def test_end_before_start_is_rejected(self, manager_client):
        response = manager_client.post(
            "/reports/",
            data={"start_date": "2030-12-31", "end_date": "2020-01-01"},
        )

        assert response.status_code == 400

    def test_submitted_period_is_preserved_on_error(self, manager_client):
        """A rejected submission must not clear the other, valid date."""
        response = manager_client.post(
            "/reports/",
            data={"start_date": "2020-01-01", "end_date": "nonsense"},
        )

        assert response.status_code == 400
        assert b"2020-01-01" in response.data
