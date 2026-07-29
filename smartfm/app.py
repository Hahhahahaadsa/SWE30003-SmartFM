"""The application factory and composition root wiring.

Startup chain, which is the detailed-design realisation of A2 Sec.6's narrative bootstrap:

    wsgi -> create_app() -> SmartFMSystem.initialise() -> SeedLoader hydrates the store
         -> repositories constructed -> controllers injected -> blueprints registered

The factory pattern (rather than a module-level `app = Flask(__name__)`) is what lets a test build
isolated application against a temporary data directory. With a module-level app, every test would
share one data store and one Singleton.

**Blueprint registration is append-only.** Each business area adds exactly one line to
`_register_blueprints`, in the fixed order below. IMPLEMENTATION_PLAN Sec.9.4: append-only edits to
different regions of a shared file rarely conflict, and when they do the resolution is trivial.
"""

from __future__ import annotations

from pathlib import Path

from flask import Flask, flash, redirect, render_template, request, url_for

from smartfm.config import CONFIGURATIONS, Config
from smartfm.core.errors import AuthenticationError, DomainError
from smartfm.core.session import SessionManager, current_user
from smartfm.services.smartfm_system import SmartFMSystem


def create_app(config_name: str = "development", data_dir: Path | None = None) -> Flask:
    """Build and wire the Flask application.

    Args:
        config_name: One of `development`, `testing`, `production`.
        data_dir: Overrides the configured data directory. Tests pass a `tmp_path` here so they
            never touch a real store.

    Returns:
        A fully wired Flask application.
    """
    app = Flask(
        __name__,
        template_folder="web/templates",
        static_folder="web/static",
    )

    config_cls = CONFIGURATIONS.get(config_name, Config)
    app.config.from_object(config_cls() if config_name == "production" else config_cls)

    store_dir = Path(data_dir) if data_dir else Path(app.config["DATA_DIR"])
    SmartFMSystem.initialise(store_dir=store_dir, seed_dir=Path(app.config["SEED_DIR"]))

    _register_blueprints(app)
    _register_error_handlers(app)
    _register_template_context(app)
    _register_cli_commands(app)

    return app


def _register_blueprints(app: Flask) -> None:
    """Register one blueprint per business area.

    APPEND ONLY, in this fixed order. Do not reorder or reformat existing lines -- that turns
    a trivial merge into a conflict.
    """
    from smartfm.api import auth_routes, main_routes

    app.register_blueprint(auth_routes.blueprint)
    app.register_blueprint(main_routes.blueprint)

    # --- BA1 Order (T21, Member B) -------------------------------------------------
    from smartfm.api import order_routes

    app.register_blueprint(order_routes.blueprint, url_prefix="/orders")

    # --- BA2 Assignment (T23, Member B) --------------------------------------------
    from smartfm.api import assignment_routes

    app.register_blueprint(assignment_routes.blueprint, url_prefix="/assignments")

    # --- BA3 Payment (T25, Member A) -----------------------------------------------
    from smartfm.api import payment_routes

    app.register_blueprint(payment_routes.blueprint, url_prefix="/payments")

    # --- BA4 Reporting (T27, Member C) ---------------------------------------------
    from smartfm.api import reporting_routes

    app.register_blueprint(reporting_routes.blueprint, url_prefix="/reports")


def _register_error_handlers(app: Flask) -> None:
    """Translate domain failures into responses.

    One handler for the whole `DomainError` hierarchy is the payoff for giving it a common root: no
    route needs its own try/except, and no route can forget one. An unexpected exception is
    deliberately *not* caught here -- a bug should surface as a 500, not be dressed up as a
    validation message.
    """

    @app.errorhandler(DomainError)
    def handle_domain_error(error: DomainError):
        """Render any domain failure at the status code its class declares."""
        if isinstance(error, AuthenticationError):
            flash(error.message, "error")
            return redirect(url_for("auth.login", next=request.path))

        flash(error.message, "error")
        return render_template("error.html", error=error), error.status_code

    @app.errorhandler(404)
    def handle_not_found(error):  # noqa: ARG001 - Flask requires the parameter
        """Render the error page for an unrouted URL."""
        return render_template("error.html", error=None, message="Page not found."), 404

    @app.errorhandler(500)
    def handle_server_error(error):  # noqa: ARG001 - Flask requires the parameter
        """Render the error page for an unhandled exception, without leaking the traceback."""
        return (
            render_template(
                "error.html",
                error=None,
                message="Something went wrong. Please try again.",
            ),
            500,
        )


def _register_template_context(app: Flask) -> None:
    """Expose the signed-in user to every template.

    Avoids each route passing `user` explicitly, which is the kind of repetition that eventually
    gets forgotten in one place and breaks the navigation bar.
    """

    @app.context_processor
    def inject_user() -> dict[str, object]:
        """Add `current_user` and `is_authenticated` to every template's context."""
        return {
            "current_user": current_user(),
            "is_authenticated": SessionManager.is_authenticated(),
        }


def _register_cli_commands(app: Flask) -> None:
    """Register maintenance commands."""

    @app.cli.command("reset-data")
    def reset_data() -> None:
        """Restore the seed dataset, discarding all runtime changes.

        Makes the Area VI demonstration sequence repeatable -- empty UI, valid input, bad input,
        change of mind, success -- rather than a single-take capture (docs/DECISIONS.md DD-07).
        """
        SmartFMSystem.instance().reset_data()
        print(f"Seed data restored to {SmartFMSystem.instance().store_dir}")

    @app.cli.command("list-users")
    def list_users() -> None:
        """Print the seeded accounts, for the demonstration walkthrough."""
        for account in SmartFMSystem.instance().users.list_all():
            print(f"{account.username:<14} {account.role.value:<22} {account.full_name}")
