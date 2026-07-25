"""Authentication routes: sign in, sign out.

**Owner: Member A (T7).** Also the reference example every other blueprint should follow: read the
request, validate, call one controller method, render. No business logic in a route handler.
"""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for

from smartfm.core.errors import DomainError
from smartfm.core.session import SessionManager, login_required
from smartfm.services.smartfm_system import SmartFMSystem

blueprint = Blueprint("auth", __name__)


@blueprint.route("/login", methods=["GET", "POST"])
def login():
    """Show the sign-in form, and process it on POST."""
    if SessionManager.is_authenticated():
        return redirect(url_for("main.home"))

    # Only ever redirect to a path within this app: echoing an absolute URL back into a redirect is
    # an open-redirect vulnerability, and a login page is exactly where it gets exploited.
    next_path = request.args.get("next", "")
    if not next_path.startswith("/"):
        next_path = ""

    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        try:
            account = SmartFMSystem.instance().authenticate(username, password)
        except DomainError as error:
            # Re-render with the username preserved. Redirecting would clear the form and make the
            # user retype it.
            return (
                render_template(
                    "auth/login.html",
                    error=error.message,
                    username=username,
                    next_path=next_path,
                ),
                error.status_code,
            )

        SessionManager.log_in(account.id)
        flash(f"Signed in as {account.full_name} ({account.role.label}).", "success")
        return redirect(next_path or url_for("main.home"))

    return render_template("auth/login.html", username="", next_path=next_path)


@blueprint.route("/logout", methods=["POST"])
@login_required
def logout():
    """Sign the current user out.

    POST rather than GET: a GET logout can be triggered by any page that embeds the URL as an image,
    and it is not a safe method under HTTP semantics. It is also the "exit screen" Area VI of the
    marksheet asks for evidence of.
    """
    SessionManager.log_out()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login"))
