"""BA1 -- Order & Quotation routes.

Owner: Member B (T21).
"""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for

from smartfm.core.errors import DomainError
from smartfm.core.session import login_required, current_user
from smartfm.core.validation import Validator
from smartfm.domain.enums import OrderStatus
from smartfm.domain.value_objects import Address, Cargo
from smartfm.services.smartfm_system import SmartFMSystem

blueprint = Blueprint("order", __name__)


def _parse_address(form: dict[str, str], prefix: str) -> Address:
    return Address(
        street=Validator.required_text(form.get(f"{prefix}_street"), f"{prefix.title()} street"),
        ward=Validator.required_text(form.get(f"{prefix}_ward"), f"{prefix.title()} ward"),
        district=Validator.required_text(form.get(f"{prefix}_district"), f"{prefix.title()} district"),
        city=Validator.required_text(form.get(f"{prefix}_city"), f"{prefix.title()} city"),
    )


def _parse_cargo(form: dict[str, str]) -> Cargo:
    return Cargo(
        description=Validator.required_text(form.get("cargo_description"), "Cargo description"),
        weight_kg=Validator.positive_number(form.get("cargo_weight"), "Cargo weight"),
        volume_m3=Validator.positive_number(form.get("cargo_volume"), "Cargo volume"),
        quantity=Validator.positive_int(form.get("cargo_quantity"), "Cargo quantity"),
        fragile=Validator.boolean(form.get("cargo_fragile")),
        hazardous=Validator.boolean(form.get("cargo_hazardous")),
        requires_refrigeration=Validator.boolean(form.get("cargo_refrigeration")),
    )


@blueprint.route("/")
@login_required
def list_orders():
    """List orders for the user's branch."""
    system = SmartFMSystem.instance()
    user = current_user()
    branch_id = user.branch_id if user.role.value != "administrator" else None

    orders = system.order_controller.list_orders(branch_id)
    customers = {c.id: c for c in system.customers.list_all()}
    branches = {b.id: b for b in system.branches.list_all()}

    return render_template(
        "order/order_list.html",
        orders=orders,
        customers=customers,
        branches=branches,
    )


@blueprint.route("/<order_id>")
@login_required
def order_detail(order_id: str):
    """Show details of one order."""
    system = SmartFMSystem.instance()
    order = system.order_controller.get_order(order_id)
    customer = system.customers.get(order.customer_id)
    branch = system.branches.get(order.branch_id)
    quotation = system.quotations.get(order.quotation_id) if order.quotation_id else None
    invoice = system.invoices.get(order.invoice_id) if order.invoice_id else None
    shipment = system.assignment_controller.get_shipment_for_order(order_id)

    return render_template(
        "order/order_detail.html",
        order=order,
        customer=customer,
        branch=branch,
        quotation=quotation,
        invoice=invoice,
        shipment=shipment,
    )


@blueprint.route("/quote", methods=["GET", "POST"])
@login_required
def request_quotation():
    """Form to request a quotation."""
    system = SmartFMSystem.instance()
    submitted = {}
    error = None
    quotation = None

    if request.method == "POST":
        submitted = request.form.to_dict()
        try:
            # First handle customer matching/creation
            company_name = Validator.required_text(request.form.get("company_name"), "Company name")
            contact_name = Validator.required_text(request.form.get("contact_name"), "Contact name")
            email = Validator.email(request.form.get("email"), "Email")
            phone = Validator.required_text(request.form.get("phone"), "Phone")
            address = _parse_address(submitted, "customer")

            customer = system.order_controller.find_or_create_customer(
                company_name=company_name,
                contact_name=contact_name,
                email=email,
                phone=phone,
                address=address,
            )

            # Parse cargo and calculate quotation
            cargo = _parse_cargo(submitted)
            quotation = system.order_controller.request_quotation(customer.id, cargo)

            flash("Quotation generated successfully.", "success")
        except DomainError as err:
            error = err

    return render_template(
        "order/quote_form.html",
        submitted=submitted,
        error=error,
        quotation=quotation,
    )


@blueprint.route("/create", methods=["GET", "POST"])
@login_required
def place_order():
    """Form to place a new order, optionally linking a quotation."""
    system = SmartFMSystem.instance()
    user = current_user()
    submitted = {}
    error = None

    quotation_id = request.args.get("quotation_id")
    quotation = None
    customer = None

    if quotation_id:
        try:
            quotation = system.quotations.get_or_raise(quotation_id)
            customer = system.customers.get_or_raise(quotation.customer_id)
            # Pre-fill details from quotation and customer
            submitted = {
                "company_name": customer.company_name,
                "contact_name": customer.contact_name,
                "email": customer.email,
                "phone": customer.phone,
                "customer_street": customer.address.street,
                "customer_ward": customer.address.ward,
                "customer_district": customer.address.district,
                "customer_city": customer.address.city,
                "cargo_description": quotation.cargo.description,
                "cargo_weight": f"{quotation.cargo.weight_kg:.2f}",
                "cargo_volume": f"{quotation.cargo.total_volume_m3:.2f}",
                "cargo_quantity": str(quotation.cargo.quantity),
                "cargo_fragile": "on" if quotation.cargo.fragile else "",
                "cargo_hazardous": "on" if quotation.cargo.hazardous else "",
                "cargo_refrigeration": "on" if quotation.cargo.requires_refrigeration else "",
            }
        except DomainError as err:
            flash(err.message, "error")

    if request.method == "POST":
        submitted = request.form.to_dict()
        try:
            company_name = Validator.required_text(request.form.get("company_name"), "Company name")
            contact_name = Validator.required_text(request.form.get("contact_name"), "Contact name")
            email = Validator.email(request.form.get("email"), "Email")
            phone = Validator.required_text(request.form.get("phone"), "Phone")
            address = _parse_address(submitted, "customer")

            customer = system.order_controller.find_or_create_customer(
                company_name=company_name,
                contact_name=contact_name,
                email=email,
                phone=phone,
                address=address,
            )

            cargo = _parse_cargo(submitted)
            pickup = _parse_address(submitted, "pickup")
            delivery = _parse_address(submitted, "delivery")

            branch_id = user.branch_id

            order = system.order_controller.place_order(
                customer_id=customer.id,
                branch_id=branch_id,
                cargo=cargo,
                pickup_address=pickup,
                delivery_address=delivery,
                handled_by_user_id=user.id,
                quotation_id=quotation_id,
            )

            flash(f"Order {order.id} placed successfully.", "success")
            return redirect(url_for("order.order_detail", order_id=order.id))
        except DomainError as err:
            error = err

    return render_template(
        "order/order_form.html",
        submitted=submitted,
        error=error,
        quotation=quotation,
    )


@blueprint.route("/<order_id>/confirm", methods=["POST"])
@login_required
def confirm_order(order_id: str):
    """Confirm order and raise invoice."""
    system = SmartFMSystem.instance()
    try:
        invoice = system.order_controller.confirm_order(order_id)
        flash(f"Order confirmed. Invoice {invoice.id} raised.", "success")
        return redirect(url_for("payment.invoice_detail", invoice_id=invoice.id))
    except DomainError as err:
        flash(err.message, "error")
        return redirect(url_for("order.order_detail", order_id=order_id))


@blueprint.route("/<order_id>/edit-cargo", methods=["GET", "POST"])
@login_required
def edit_cargo(order_id: str):
    """Edit order cargo details."""
    system = SmartFMSystem.instance()
    order = system.order_controller.get_order(order_id)
    submitted = {}
    error = None

    if request.method == "POST":
        submitted = request.form.to_dict()
        try:
            cargo = _parse_cargo(submitted)
            system.order_controller.update_order_cargo(order_id, cargo)
            flash("Order cargo updated.", "success")
            return redirect(url_for("order.order_detail", order_id=order_id))
        except DomainError as err:
            error = err
    else:
        # Pre-fill current details
        submitted = {
            "cargo_description": order.cargo.description,
            "cargo_weight": f"{order.cargo.weight_kg:.2f}",
            "cargo_volume": f"{order.cargo.total_volume_m3:.2f}",
            "cargo_quantity": str(order.cargo.quantity),
            "cargo_fragile": "on" if order.cargo.fragile else "",
            "cargo_hazardous": "on" if order.cargo.hazardous else "",
            "cargo_refrigeration": "on" if order.cargo.requires_refrigeration else "",
        }

    return render_template(
        "order/edit_cargo.html",
        order=order,
        submitted=submitted,
        error=error,
    )


@blueprint.route("/<order_id>/cancel", methods=["POST"])
@login_required
def cancel_order(order_id: str):
    """Cancel order."""
    system = SmartFMSystem.instance()
    try:
        system.order_controller.cancel_order(order_id)
        flash(f"Order {order_id} has been cancelled.", "info")
    except DomainError as err:
        flash(err.message, "error")
    return redirect(url_for("order.order_detail", order_id=order_id))
