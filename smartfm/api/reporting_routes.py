"""BA4 -- Reporting & Statistics routes.

Owner: Member C (T27), integrated by Member A (T30).

Read-only by design: every view here answers a question about persisted state and changes nothing.
That is what lets the whole area be guarded with a single role check and rendered without the
form-resubmission handling the transactional areas need.

Access is restricted to the roles for which `Role.can_view_reports` is true. The guard is applied
at the route boundary only; unlike assignment approval it is *not* duplicated on an entity, because
a report is a projection rather than a state transition -- there is no invariant for an entity to
own (DECISIONS.md DD-15b; contrast the note in `VehicleAssignment.approve`).
"""

from __future__ import annotations

from flask import Blueprint, render_template, request

from smartfm.core.errors import DomainError
from smartfm.core.session import current_user, roles_required
from smartfm.core.validation import Validator
from smartfm.domain.enums import Role
from smartfm.services.smartfm_system import SmartFMSystem

blueprint = Blueprint("reporting", __name__)

# Derived from the enum rather than listed here. `Role.can_view_reports` is the single authority
# on who may read management information, and the navigation templates already ask it directly --
# restating the roles would let the guard and the menu drift apart, so a role could be shown a link
# it is then refused at.
_REPORT_VIEWERS = tuple(role for role in Role if role.can_view_reports)


@blueprint.route("/", methods=["GET", "POST"])
@roles_required(*_REPORT_VIEWERS)
def index():
    """Show the dashboard summary, and the three period reports once a period is submitted.

    On a validation failure the form is re-rendered with the submitted dates preserved and the
    error attached, matching `payment.pay_invoice`. Redirecting instead would clear the period the
    user just chose, and re-selecting two dates is exactly the friction the A1 SRS usability
    requirements ask us to avoid.
    """
    system = SmartFMSystem.instance()
    controller = system.reporting_controller

    # Branch-scoped for branch-level roles, company-wide for head office, so one branch manager
    # cannot read another branch's commercial figures.
    #
    # This deliberately diverges from `main.home`, which scopes to `user.branch_id` for everyone
    # including head office. Consolidating the two is deferred, not overlooked: the dashboard tiles
    # are a personal work queue where "my branch" is the right default even for a head-office user,
    # whereas a report is the artefact that role exists to produce. See DECISIONS.md DD-17.
    user = current_user()
    branch_id = None if user.role is Role.HEAD_OFFICE_MANAGER else user.branch_id

    context: dict[str, object] = {
        "summary": controller.dashboard_summary(branch_id=branch_id),
        "shipment_report": None,
        "resource_report": None,
        "financial_report": None,
        "start_date": "",
        "end_date": "",
        "error": None,
    }

    if request.method == "POST":
        context["start_date"] = request.form.get("start_date", "")
        context["end_date"] = request.form.get("end_date", "")

        try:
            period_start = Validator.iso_datetime(context["start_date"], "Start date")
            period_end = Validator.iso_period_end(context["end_date"], "End date")

            context["shipment_report"] = controller.shipment_report(
                period_start, period_end, branch_id=branch_id
            )
            context["resource_report"] = controller.resource_utilisation_report(
                period_start, period_end, branch_id=branch_id
            )
            context["financial_report"] = controller.financial_report(
                period_start, period_end, branch_id=branch_id
            )
        except DomainError as error:
            context["error"] = error
            return render_template("reporting/index.html", **context), error.status_code

    return render_template("reporting/index.html", **context)
