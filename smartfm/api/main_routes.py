"""Home and dashboard routes.

**Owner: Member A (T7).** Deliberately thin: the dashboard figures come from
`ReportingController.dashboard_summary`, so BA4's numbers appear on the home screen without this
blueprint knowing how they are computed.
"""

from __future__ import annotations

from flask import Blueprint, render_template

from smartfm.core.session import current_user, login_required
from smartfm.services.smartfm_system import SmartFMSystem

blueprint = Blueprint("main", __name__)


@blueprint.route("/")
@login_required
def home():
    """Show the dashboard -- the landing screen after sign-in.

    `dashboard_summary` is a T26 stub until Member A implements BA4, so the figures are omitted
    rather than allowed to break the page. This keeps the foundation demonstrable at M1 without
    pretending BA4 is finished.
    """
    system = SmartFMSystem.instance()
    user = current_user()

    try:
        summary = system.reporting_controller.dashboard_summary(branch_id=user.branch_id)
    except NotImplementedError:
        summary = None

    branch = system.branches.get(user.branch_id)
    return render_template("home.html", user=user, branch=branch, summary=summary)
