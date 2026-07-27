from datetime import datetime

from flask import (
    Blueprint,
    render_template,
    request,
    flash,
)

from smartfm.core.errors import ValidationError
from smartfm.services.smartfm_system import SmartFMSystem

blueprint = Blueprint(
    "reporting",
    __name__,
    url_prefix="/reporting",
)


@blueprint.route("/", methods=["GET", "POST"])
def dashboard():

    system = SmartFMSystem.instance()
    controller = system.reporting_controller

    summary = controller.dashboard_summary()

    shipment_report = None
    resource_report = None
    financial_report = None

    start_date = ""
    end_date = ""

    if request.method == "POST":

        start_date = request.form.get("start_date", "")
        end_date = request.form.get("end_date", "")

        try:

            period_start = datetime.fromisoformat(start_date)
            period_end = datetime.fromisoformat(end_date)

            shipment_report = controller.shipment_report(
                period_start,
                period_end,
            )

            resource_report = controller.resource_utilisation_report(
                period_start,
                period_end,
            )

            financial_report = controller.financial_report(
                period_start,
                period_end,
            )

        except ValidationError as exc:

            flash(str(exc), "danger")

        except Exception as exc:

            flash(str(exc), "danger")

    return render_template(
        "reporting/index.html",
        summary=summary,
        shipment_report=shipment_report,
        resource_report=resource_report,
        financial_report=financial_report,
        start_date=start_date,
        end_date=end_date,
    )