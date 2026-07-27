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

    The figures come from `ReportingController.dashboard_summary`, so BA4's numbers appear here
    without this blueprint knowing how they are computed. Scoped to the signed-in user's branch:
    branch staff should land on their own workload, not the national total.
    """
    system = SmartFMSystem.instance()
    user = current_user()

    summary = system.reporting_controller.dashboard_summary(branch_id=user.branch_id)
    branch = system.branches.get(user.branch_id)
    return render_template("home.html", user=user, branch=branch, summary=summary)
