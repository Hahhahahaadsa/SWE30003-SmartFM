from flask import Blueprint, render_template, request

blueprint = Blueprint(
    "reporting",
    __name__,
    url_prefix="/reporting"
)

@blueprint.route("/", methods=["GET", "POST"])
def dashboard():

    report = None
    shipments = []

    if request.method == "POST":

        report = {
            "total_orders": 125,
            "total_shipments": 98,
            "total_revenue": 45200000,
            "total_payments": 85,
        }

        shipments = [
            {
                "id": "SHP001",
                "customer": "Nguyen Van A",
                "driver": "Tran Van B",
                "vehicle": "Truck 01",
                "status": "Delivered",
                "delivery_date": "2026-07-27",
            },
            {
                "id": "SHP002",
                "customer": "Le Thi C",
                "driver": "Pham Van D",
                "vehicle": "Van 02",
                "status": "In Transit",
                "delivery_date": "2026-07-28",
            },
            {
                "id": "SHP003",
                "customer": "ABC Company",
                "driver": "Le Van E",
                "vehicle": "Truck 03",
                "status": "Pending",
                "delivery_date": "2026-07-29",
            },
        ]

    return render_template(
        "reporting/index.html",
        report=report,
        shipments=shipments
    )