"""Reusable input validation.

Every method **validates and coerces in one step**, returning the cleaned value or raising
`ValidationError`. That is deliberate: a validator that only says yes/no leaves callers to repeat
the conversion, and the conversion is where the bugs are (`"12.5"` from a form field is a string
until someone converts it, and that someone eventually forgets).

Web forms submit strings, so every method accepts `object` and narrows.

Rationale: the assignment specification requires validated input ("name field cannot be blank, and
correct data type should be used"), and Area VI of the marksheet scores it directly. Centralising
the rules here keeps messages consistent across all four business areas (DRY).
"""

from __future__ import annotations

import re
from datetime import date, datetime, time
from enum import Enum
from typing import TypeVar

from smartfm.core.errors import ValidationError

E = TypeVar("E", bound=Enum)

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Validator:
    """Namespace of stateless validation rules.

    Implemented as static methods rather than free functions purely so that call sites read as
    `Validator.positive_number(...)`, which makes the intent obvious in route handlers.
    """

    @staticmethod
    def required_text(value: object, field: str, *, max_length: int = 200) -> str:
        """Return `value` stripped, or raise if it is missing, blank, or too long."""
        if value is None:
            raise ValidationError(f"{field} is required.", field)
        text = str(value).strip()
        if not text:
            raise ValidationError(f"{field} cannot be blank.", field)
        if len(text) > max_length:
            raise ValidationError(f"{field} cannot exceed {max_length} characters.", field)
        return text

    @staticmethod
    def optional_text(value: object, field: str, *, max_length: int = 200) -> str:
        """Return `value` stripped, or an empty string when absent. Length is still enforced."""
        if value is None:
            return ""
        text = str(value).strip()
        if len(text) > max_length:
            raise ValidationError(f"{field} cannot exceed {max_length} characters.", field)
        return text

    @staticmethod
    def number(value: object, field: str) -> float:
        """Return `value` as a float, or raise if it is not numeric."""
        if value is None or (isinstance(value, str) and not value.strip()):
            raise ValidationError(f"{field} is required.", field)
        try:
            return float(str(value).strip())
        except (TypeError, ValueError):
            raise ValidationError(f"{field} must be a number.", field) from None

    @staticmethod
    def positive_number(value: object, field: str) -> float:
        """Return `value` as a float greater than zero, or raise."""
        number = Validator.number(value, field)
        if number <= 0:
            raise ValidationError(f"{field} must be greater than zero.", field)
        return number

    @staticmethod
    def non_negative_number(value: object, field: str) -> float:
        """Return `value` as a float of zero or more, or raise."""
        number = Validator.number(value, field)
        if number < 0:
            raise ValidationError(f"{field} cannot be negative.", field)
        return number

    @staticmethod
    def positive_int(value: object, field: str) -> int:
        """Return `value` as an integer greater than zero, or raise.

        Rejects non-integral input such as `2.5` rather than silently truncating it.
        """
        number = Validator.number(value, field)
        if number != int(number):
            raise ValidationError(f"{field} must be a whole number.", field)
        if number <= 0:
            raise ValidationError(f"{field} must be greater than zero.", field)
        return int(number)

    @staticmethod
    def boolean(value: object) -> bool:
        """Interpret a checkbox value. Absent or unrecognised means False."""
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in {"1", "true", "yes", "on"}

    @staticmethod
    def email(value: object, field: str = "Email") -> str:
        """Return `value` lower-cased, or raise if it is not a plausible email address.

        Deliberately a loose shape check, not RFC 5322: the only way to truly validate an address
        is to send to it, and an over-strict pattern rejects legitimate addresses.
        """
        text = Validator.required_text(value, field)
        if not _EMAIL_PATTERN.match(text):
            raise ValidationError(f"{field} must be a valid email address.", field)
        return text.lower()

    @staticmethod
    def enum_member(value: object, enum_cls: type[E], field: str) -> E:
        """Return the member of `enum_cls` matching `value`, or raise listing the valid options."""
        if value is None:
            raise ValidationError(f"{field} is required.", field)
        text = str(value).strip()
        for member in enum_cls:
            if member.value == text or member.name == text.upper():
                return member
        options = ", ".join(member.value for member in enum_cls)
        raise ValidationError(f"{field} must be one of: {options}.", field)

    @staticmethod
    def iso_date(value: object, field: str) -> date:
        """Return `value` parsed as an ISO-8601 date (YYYY-MM-DD), or raise."""
        text = Validator.required_text(value, field, max_length=10)
        try:
            return date.fromisoformat(text)
        except ValueError:
            raise ValidationError(f"{field} must be a date in YYYY-MM-DD format.", field) from None

    @staticmethod
    def iso_datetime(value: object, field: str) -> datetime:
        """Return `value` parsed as an ISO-8601 date-time, or raise.

        Accepts a bare date (from `<input type="date">`) and widens it to midnight.
        """
        text = Validator.required_text(value, field, max_length=32)
        try:
            return datetime.fromisoformat(text)
        except ValueError:
            raise ValidationError(
                f"{field} must be a date/time in YYYY-MM-DD or YYYY-MM-DDTHH:MM format.", field
            ) from None

    @staticmethod
    def iso_period_end(value: object, field: str) -> datetime:
        """Return `value` parsed as the *inclusive end* of a reporting period.

        An `<input type="date">` submits a bare date, and a user who picks one means the whole day,
        not the instant it begins. `iso_datetime` widens such a value to midnight, which is the
        first instant of the day rather than the last -- so a period ending "today" would exclude
        everything that happened during today, and today-to-today would be an empty period that
        `ReportingController` rejects outright.

        The widening belongs here, at the presentation boundary, rather than in the controller: a
        caller supplying an explicit timestamp means that timestamp, so the controller must go on
        treating its bounds literally. This is the same division of labour as every other
        conversion in this class.
        """
        moment = Validator.iso_datetime(value, field)
        if moment.time() == time.min:
            return moment.replace(hour=23, minute=59, second=59, microsecond=999999)
        return moment

    @staticmethod
    def date_order(earlier: datetime, later: datetime, field: str, *, label: str) -> None:
        """Raise unless `earlier` is strictly before `later`."""
        if earlier >= later:
            raise ValidationError(f"{field} must be after {label}.", field)
