"""Authentication state and route guards.

Assignment 2 gave `SmartFMSystem` the responsibility *authenticate a user login*. In a web
application that responsibility splits in two, and conflating them would be a design error:

* **who the credentials belong to** -- a domain question, still answered by `SmartFMSystem`;
* **how the answer survives between HTTP requests** -- a presentation concern, answered here.

`SessionManager` therefore wraps Flask's signed cookie session and stores only the user id. The
`UserAccount` is re-fetched per request, so a role change takes effect immediately instead of
being frozen into a cookie until logout.

This module is the one part of `core` that imports Flask. It is imported only by `api/`, never by
`domain/`.
"""

from __future__ import annotations

from functools import wraps
from typing import Callable

from flask import redirect, request, session, url_for

from smartfm.core.errors import AuthenticationError, AuthorizationError
from smartfm.domain.enums import Role

_USER_ID_KEY = "user_id"


class SessionManager:
    """Reads and writes the signed-cookie session.

    Static methods rather than instance state: the session belongs to the request context, so an
    instance would have nothing of its own to hold.
    """

    @staticmethod
    def log_in(user_id: str) -> None:
        """Record `user_id` as the signed-in user for this browser session."""
        session.clear()
        session[_USER_ID_KEY] = user_id

    @staticmethod
    def log_out() -> None:
        """Clear the session entirely."""
        session.clear()

    @staticmethod
    def current_user_id() -> str | None:
        """Return the signed-in user's id, or None when nobody is signed in."""
        return session.get(_USER_ID_KEY)

    @staticmethod
    def is_authenticated() -> bool:
        """Return True when a user is signed in."""
        return SessionManager.current_user_id() is not None

    @staticmethod
    def require_user_id() -> str:
        """Return the signed-in user's id, or raise `AuthenticationError`."""
        user_id = SessionManager.current_user_id()
        if user_id is None:
            raise AuthenticationError("You must sign in to continue.")
        return user_id


def current_user():
    """Return the signed-in `UserAccount`, or None.

    Imported lazily to avoid a circular import: `services` imports `core`, so `core` cannot import
    `services` at module level.
    """
    from smartfm.services.smartfm_system import SmartFMSystem

    user_id = SessionManager.current_user_id()
    if user_id is None:
        return None
    return SmartFMSystem.instance().users.get(user_id)


def login_required(view: Callable) -> Callable:
    """Redirect to the login page unless a user is signed in.

    Redirects rather than raising 401, so an unauthenticated click lands on a usable page. `next`
    carries the original target so the user returns there after signing in.
    """

    @wraps(view)
    def wrapped(*args, **kwargs):
        if not SessionManager.is_authenticated():
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def roles_required(*roles: Role) -> Callable:
    """Restrict a view to the given roles.

    Raises `AuthorizationError` (403) rather than redirecting: the user *is* signed in, so bouncing
    them to a login page would be misleading. Enforces A2 assumption A6 -- an assignment needs
    manager approval -- at the route boundary as well as in the entity (DD-09).
    """

    def decorator(view: Callable) -> Callable:
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            user = current_user()
            if user is None:
                raise AuthenticationError("You must sign in to continue.")
            if user.role not in roles:
                allowed = ", ".join(role.value for role in roles)
                raise AuthorizationError(f"This action requires one of these roles: {allowed}.")
            return view(*args, **kwargs)

        return wrapped

    return decorator
