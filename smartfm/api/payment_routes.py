"""BA3 -- Payment & Invoicing routes.

**Owner: Member A (T25).**

Thin by design: read the request, coerce input through `Validator`, call one controller method,
render. Nothing here catches `DomainError` -- `app.py` handles the whole hierarchy centrally and
maps each subclass to its status code.
"""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for

from smartfm.core.errors import DomainError
from smartfm.core.session import login_required
from smartfm.core.validation import Validator
from smartfm.domain.enums import PaymentMethodType
from smartfm.services.smartfm_system import SmartFMSystem

blueprint = Blueprint("payment", __name__)


@blueprint.route("/")
@login_required
def list_invoices():
    """List invoices, defaulting to those that still owe money."""
    controller = SmartFMSystem.instance().payment_controller
    show_all = Validator.boolean(request.args.get("all"))

    invoices = (
        controller.list_all_invoices() if show_all else controller.list_outstanding_invoices()
    )
    customers = {
        customer.id: customer for customer in SmartFMSystem.instance().customers.list_all()
    }

    return render_template(
        "payment/invoice_list.html",
        invoices=invoices,
        customers=customers,
        show_all=show_all,
    )


@blueprint.route("/<invoice_id>")
@login_required
def invoice_detail(invoice_id: str):
    """Show one invoice with its payment history."""
    system = SmartFMSystem.instance()
    controller = system.payment_controller

    invoice = controller.get_invoice(invoice_id)
    return render_template(
        "payment/invoice_detail.html",
        invoice=invoice,
        customer=system.customers.get(invoice.customer_id),
        payments=controller.list_payments_for_invoice(invoice_id),
    )


@blueprint.route("/<invoice_id>/pay", methods=["GET", "POST"])
@login_required
def pay_invoice(invoice_id: str):
    """Take a payment against an invoice.

    On a validation failure the form is re-rendered with the submitted values preserved, rather
    than redirected -- a redirect would clear the form and make the user retype everything.
    """
    system = SmartFMSystem.instance()
    controller = system.payment_controller
    invoice = controller.get_invoice(invoice_id)

    if request.method == "POST":
        submitted = request.form.to_dict()
        try:
            amount = Validator.positive_number(request.form.get("amount"), "Payment amount")
            method_type = Validator.enum_member(
                request.form.get("method_type"), PaymentMethodType, "Payment method"
            )
            payment = controller.process_payment(
                invoice_id=invoice_id,
                amount_vnd=amount,
                method_type=method_type,
                details=submitted,
            )
        except DomainError as error:
            return (
                render_template(
                    "payment/pay_form.html",
                    invoice=invoice,
                    methods=list(PaymentMethodType),
                    submitted=submitted,
                    error=error,
                ),
                error.status_code,
            )

        flash(payment.message, "success")
        return redirect(url_for("payment.receipt", payment_id=payment.id))

    # Pre-fill with the full balance: settling in full is the common case, and a partial payment
    # is a deliberate edit rather than the default.
    return render_template(
        "payment/pay_form.html",
        invoice=invoice,
        methods=list(PaymentMethodType),
        submitted={"amount": f"{invoice.balance_vnd:.0f}"},
        error=None,
    )


@blueprint.route("/receipt/<payment_id>")
@login_required
def receipt(payment_id: str):
    """Show the receipt issued for a completed payment."""
    system = SmartFMSystem.instance()
    controller = system.payment_controller

    payment = controller.get_payment(payment_id)
    return render_template(
        "payment/receipt.html",
        payment=payment,
        receipt=controller.get_receipt(payment_id),
        invoice=controller.get_invoice(payment.invoice_id),
    )
