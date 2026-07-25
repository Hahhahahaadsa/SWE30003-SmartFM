"""Domain error hierarchy.

A single root (`DomainError`) carrying an HTTP status lets the presentation layer translate any
domain failure into a response with one error handler, instead of every route re-deriving which
status a failure deserves. The domain itself never imports Flask -- it only raises these.
"""

from __future__ import annotations


class DomainError(Exception):
    """Base class for every expected, user-facing failure in SmartFM.

    Unexpected failures (bugs) are deliberately *not* modelled here: they should surface as
    ordinary exceptions and a 500, not be quietly folded into a friendly message.
    """

    status_code = 400

    def __init__(self, message: str, field: str | None = None) -> None:
        """Initialise the error.

        Args:
            message: Message safe to show a user.
            field: Optional form field the failure relates to, so the UI can highlight it.
        """
        super().__init__(message)
        self.message = message
        self.field = field

    def __str__(self) -> str:
        return self.message


class ValidationError(DomainError):
    """Input failed a validation rule (blank, wrong type, out of range, unknown enum value)."""

    status_code = 400


class NotFoundError(DomainError):
    """A referenced aggregate does not exist.

    Raised by `Repository.get_or_raise`. Under DD-01 cross-aggregate references are IDs, so a
    dangling reference must fail loudly here rather than as an `AttributeError` on `None`.
    """

    status_code = 404


class ConflictError(DomainError):
    """An operation is illegal in the entity's current state.

    Raised by the guarded transitions of DD-09, e.g. confirming an already-cancelled order.
    """

    status_code = 409


class AuthenticationError(DomainError):
    """The caller is not signed in, or the credentials supplied were wrong."""

    status_code = 401


class AuthorizationError(DomainError):
    """The caller is signed in but their role does not permit this action."""

    status_code = 403
