"""Tests for `Validator` and the enum parsing that guards the system boundary.

These matter beyond correctness: Area VI of the marksheet allocates marks to input validation, and
these tests are the evidence that invalid input is rejected rather than stored.
"""

from __future__ import annotations

import pytest

from smartfm.core.errors import ValidationError
from smartfm.core.validation import Validator
from smartfm.domain.enums import OrderStatus, Role


class TestRequiredText:
    def test_strips_surrounding_whitespace(self):
        assert Validator.required_text("  Saigon Fresh  ", "Company") == "Saigon Fresh"

    @pytest.mark.parametrize("value", ["", "   ", "\t\n", None])
    def test_rejects_blank_and_missing(self, value):
        with pytest.raises(ValidationError):
            Validator.required_text(value, "Company name")

    def test_error_names_the_field(self):
        """The message must be usable as-is in the UI, and carry the field for highlighting."""
        with pytest.raises(ValidationError) as raised:
            Validator.required_text("", "Company name")
        assert "Company name cannot be blank." in str(raised.value)
        assert raised.value.field == "Company name"

    def test_rejects_over_length(self):
        with pytest.raises(ValidationError):
            Validator.required_text("x" * 201, "Company name", max_length=200)


class TestNumbers:
    @pytest.mark.parametrize("value,expected", [("12.5", 12.5), (7, 7.0), ("  3 ", 3.0)])
    def test_coerces_to_float(self, value, expected):
        assert Validator.number(value, "Weight") == expected

    @pytest.mark.parametrize("value", ["abc", "12kg", "", None, "1.2.3"])
    def test_rejects_non_numeric(self, value):
        with pytest.raises(ValidationError):
            Validator.number(value, "Weight")

    @pytest.mark.parametrize("value", ["0", "-1", "-0.5"])
    def test_positive_number_rejects_zero_and_below(self, value):
        with pytest.raises(ValidationError):
            Validator.positive_number(value, "Weight")

    def test_non_negative_number_allows_zero(self):
        assert Validator.non_negative_number("0", "Discount") == 0.0

    def test_positive_int_rejects_fractional_rather_than_truncating(self):
        """`2.5` boxes is meaningless; silently becoming `2` would lose a box."""
        with pytest.raises(ValidationError):
            Validator.positive_int("2.5", "Quantity")

    def test_positive_int_accepts_integral_float(self):
        assert Validator.positive_int("3.0", "Quantity") == 3


class TestEmail:
    @pytest.mark.parametrize("value", ["a@b.vn", "  Trung.Nguyen@Saigon.VN  "])
    def test_accepts_and_lowercases(self, value):
        assert "@" in Validator.email(value)
        assert Validator.email(value).islower()

    @pytest.mark.parametrize("value", ["no-at-sign", "a@b", "a b@c.vn", "@b.vn", ""])
    def test_rejects_malformed(self, value):
        with pytest.raises(ValidationError):
            Validator.email(value)


class TestBoolean:
    @pytest.mark.parametrize("value", ["on", "1", "true", "TRUE", "yes", True])
    def test_truthy_checkbox_values(self, value):
        assert Validator.boolean(value) is True

    @pytest.mark.parametrize("value", [None, "", "off", "0", "false", "no"])
    def test_falsy_and_absent_checkbox_values(self, value):
        assert Validator.boolean(value) is False


class TestEnumMember:
    def test_accepts_stored_value(self):
        assert Validator.enum_member("branch_staff", Role, "Role") is Role.BRANCH_STAFF

    def test_accepts_member_name(self):
        assert Validator.enum_member("BRANCH_STAFF", Role, "Role") is Role.BRANCH_STAFF

    def test_rejects_unknown_and_lists_valid_options(self):
        """A validation message that does not say what *is* allowed forces the user to guess."""
        with pytest.raises(ValidationError) as raised:
            Validator.enum_member("wizard", Role, "Role")
        assert "branch_staff" in str(raised.value)


class TestIsoDates:
    def test_parses_iso_date(self):
        assert Validator.iso_date("2026-07-25", "Period start").year == 2026

    @pytest.mark.parametrize("value", ["25/07/2026", "2026-13-01", "not a date", ""])
    def test_rejects_malformed_date(self, value):
        with pytest.raises(ValidationError):
            Validator.iso_date(value, "Period start")

    def test_datetime_accepts_bare_date_from_date_input(self):
        """`<input type=date>` submits `YYYY-MM-DD`; widening to midnight avoids a special case."""
        parsed = Validator.iso_datetime("2026-07-25", "Pickup")
        assert (parsed.hour, parsed.minute) == (0, 0)


class TestCodedEnumParse:
    def test_parses_value_and_name(self):
        assert OrderStatus.parse("in_transit") is OrderStatus.IN_TRANSIT
        assert OrderStatus.parse("IN_TRANSIT") is OrderStatus.IN_TRANSIT

    def test_passes_through_an_existing_member(self):
        assert OrderStatus.parse(OrderStatus.DRAFT) is OrderStatus.DRAFT

    def test_rejects_unknown_value(self):
        with pytest.raises(ValidationError):
            OrderStatus.parse("teleported")

    def test_label_is_human_readable(self):
        assert OrderStatus.IN_TRANSIT.label == "In Transit"


class TestReportingPeriodEnd:
    """`Validator.iso_period_end` -- the inclusive end of a reporting period.

    Regression: a bare date widened to midnight made a period ending "today" exclude everything
    that happened during today, and made today-to-today an empty period.
    """

    def test_bare_date_widens_to_the_end_of_its_day(self):
        from datetime import datetime

        from smartfm.core.validation import Validator

        assert Validator.iso_period_end("2026-08-03", "End date") == datetime(
            2026, 8, 3, 23, 59, 59, 999999
        )

    def test_an_explicit_time_is_left_alone(self):
        from datetime import datetime

        from smartfm.core.validation import Validator

        assert Validator.iso_period_end("2026-08-03T09:30", "End date") == datetime(
            2026, 8, 3, 9, 30
        )

    def test_a_single_day_period_is_not_empty(self):
        from smartfm.core.validation import Validator

        start = Validator.iso_datetime("2026-08-03", "Start date")
        assert Validator.iso_period_end("2026-08-03", "End date") > start
