"""Tests for BA3 -- Payment & Invoicing (T24/T25).

Covers the controller workflow, the Factory Method, partial payment (A2 assumption A8), and the
routes. The ordering test matters most: a rejected amount must never produce a receipt.
"""

from __future__ import annotations

import pytest

from smartfm.core.errors import ConflictError, NotFoundError, ValidationError
from smartfm.domain.enums import InvoiceStatus, PaymentMethodType, PaymentStatus
from smartfm.domain.payment_method import CardPayment, CashPayment

CASH = {"received_by": "Nguyen Thi Lan"}
CARD = {"card_holder": "Tran Van A", "card_number": "4111111111111111", "expiry": "12/28"}


@pytest.fixture
def payments(system):
    """The payment controller wired to a temporary store."""
    return system.payment_controller


class TestFactoryMethod:
    """A2's Factory Method: one place where a concrete strategy is constructed."""

    def test_builds_a_cash_strategy(self, payments):
        method = payments.create_payment_method(PaymentMethodType.CASH, CASH)
        assert isinstance(method, CashPayment)
        assert method.method_type is PaymentMethodType.CASH

    def test_builds_a_card_strategy(self, payments):
        method = payments.create_payment_method(PaymentMethodType.CARD, CARD)
        assert isinstance(method, CardPayment)
        assert method.card_last4 == "1111"

    def test_rejects_bad_details_before_any_payment_exists(self, payments, system):
        """Otherwise every mistyped card number leaves a persisted FAILED payment behind."""
        before = system.payments.count()
        with pytest.raises(ValidationError):
            payments.create_payment_method(PaymentMethodType.CARD, {**CARD, "card_number": "12"})
        assert system.payments.count() == before

    def test_rejects_cash_without_a_named_receiver(self, payments):
        with pytest.raises(ValidationError):
            payments.create_payment_method(PaymentMethodType.CASH, {"received_by": ""})


class TestProcessPayment:
    def test_full_payment_settles_the_invoice(self, payments, system):
        invoice = payments.get_invoice("INV-0001")
        payment = payments.process_payment(
            "INV-0001", invoice.balance_vnd, PaymentMethodType.CASH, CASH
        )

        assert payment.is_successful
        assert payments.get_invoice("INV-0001").status is InvoiceStatus.PAID
        assert payments.get_invoice("INV-0001").balance_vnd == 0

    def test_partial_payment_leaves_the_invoice_open(self, payments):
        """A2 assumption A8 -- an invoice may be settled by more than one payment."""
        payments.process_payment("INV-0001", 500_000, PaymentMethodType.CASH, CASH)

        invoice = payments.get_invoice("INV-0001")
        assert invoice.status is InvoiceStatus.PARTIALLY_PAID
        assert invoice.balance_vnd == 1_250_000

    def test_successive_payments_settle_the_invoice(self, payments):
        payments.process_payment("INV-0001", 750_000, PaymentMethodType.CASH, CASH)
        payments.process_payment("INV-0001", 1_000_000, PaymentMethodType.CARD, CARD)
        assert payments.get_invoice("INV-0001").is_settled

    def test_a_card_payment_says_it_was_simulated(self, payments):
        """The specification asks only for a confirmation message, not a transaction."""
        payment = payments.process_payment("INV-0001", 100_000, PaymentMethodType.CARD, CARD)
        assert "simulated" in payment.message.lower()

    def test_a_receipt_is_issued_on_success(self, payments):
        payment = payments.process_payment("INV-0001", 100_000, PaymentMethodType.CASH, CASH)
        receipt = payments.get_receipt(payment.id)
        assert receipt.amount_vnd == 100_000
        assert receipt.invoice_id == "INV-0001"

    def test_the_payment_survives_a_reload(self, payments, system):
        payment = payments.process_payment("INV-0001", 100_000, PaymentMethodType.CASH, CASH)
        system.payments.reload()
        system.invoices.reload()

        assert system.payments.get(payment.id).is_successful
        assert system.invoices.get("INV-0001").amount_paid_vnd == 100_000

    def test_paid_amounts_sum_to_the_invoice_total(self, payments):
        """Keeps DD-04 honest: the stored `amount_paid_vnd` must match the payment records."""
        payments.process_payment("INV-0001", 400_000, PaymentMethodType.CASH, CASH)
        payments.process_payment("INV-0001", 350_000, PaymentMethodType.CASH, CASH)

        recorded = sum(
            item.amount_vnd
            for item in payments.list_payments_for_invoice("INV-0001")
            if item.is_successful
        )
        assert recorded == payments.get_invoice("INV-0001").amount_paid_vnd


class TestProcessPaymentRejections:
    def test_overpayment_is_rejected(self, payments):
        with pytest.raises(ValidationError):
            payments.process_payment("INV-0001", 99_000_000, PaymentMethodType.CASH, CASH)

    def test_a_rejected_amount_produces_no_payment_and_no_receipt(self, payments, system):
        """The ordering requirement: validate against the balance *before* processing."""
        before = system.payments.count()
        with pytest.raises(ValidationError):
            payments.process_payment("INV-0001", 99_000_000, PaymentMethodType.CASH, CASH)

        assert system.payments.count() == before
        assert payments.get_invoice("INV-0001").amount_paid_vnd == 0

    @pytest.mark.parametrize("amount", [0, -1000])
    def test_non_positive_amounts_are_rejected(self, payments, amount):
        with pytest.raises(ValidationError):
            payments.process_payment("INV-0001", amount, PaymentMethodType.CASH, CASH)

    def test_paying_a_settled_invoice_is_rejected(self, payments):
        with pytest.raises(ConflictError):
            payments.process_payment("INV-0003", 1_000, PaymentMethodType.CASH, CASH)

    def test_an_unknown_invoice_is_rejected(self, payments):
        with pytest.raises(NotFoundError):
            payments.process_payment("INV-9999", 1_000, PaymentMethodType.CASH, CASH)

    def test_bad_card_details_leave_the_invoice_untouched(self, payments):
        with pytest.raises(ValidationError):
            payments.process_payment(
                "INV-0001", 100_000, PaymentMethodType.CARD, {**CARD, "expiry": "99/99"}
            )
        assert payments.get_invoice("INV-0001").amount_paid_vnd == 0


class TestQueries:
    def test_outstanding_excludes_settled_invoices(self, payments):
        ids = [invoice.id for invoice in payments.list_outstanding_invoices()]
        assert "INV-0001" in ids and "INV-0002" in ids
        assert "INV-0003" not in ids

    def test_outstanding_is_oldest_first(self, payments):
        invoices = payments.list_outstanding_invoices()
        assert invoices == sorted(invoices, key=lambda item: item.issued_at)

    def test_outstanding_can_be_filtered_by_customer(self, payments):
        invoices = payments.list_outstanding_invoices(customer_id="CUS-0001")
        assert {invoice.customer_id for invoice in invoices} == {"CUS-0001"}

    def test_all_invoices_includes_settled_ones(self, payments):
        assert "INV-0003" in [invoice.id for invoice in payments.list_all_invoices()]

    def test_seeded_partial_payment_is_visible(self, payments):
        """BA3 works against seeded data alone -- the spec's cross-area independence rule."""
        history = payments.list_payments_for_invoice("INV-0002")
        assert len(history) == 1
        assert history[0].status is PaymentStatus.COMPLETED

    def test_a_receipt_for_an_unknown_payment_raises(self, payments):
        with pytest.raises(NotFoundError):
            payments.get_receipt("PAY-9999")


class TestPaymentRoutes:
    def test_the_invoice_list_renders(self, signed_in_client):
        response = signed_in_client.get("/payments/")
        assert response.status_code == 200
        assert b"INV-0001" in response.data

    def test_settled_invoices_are_hidden_by_default(self, signed_in_client):
        assert b"INV-0003" not in signed_in_client.get("/payments/").data

    def test_show_all_includes_settled_invoices(self, signed_in_client):
        assert b"INV-0003" in signed_in_client.get("/payments/?all=1").data

    def test_the_invoice_detail_renders(self, signed_in_client):
        response = signed_in_client.get("/payments/INV-0002")
        assert response.status_code == 200
        assert b"Payment history" in response.data

    def test_the_pay_form_renders(self, signed_in_client):
        response = signed_in_client.get("/payments/INV-0001/pay")
        assert response.status_code == 200
        assert b"Amount to pay" in response.data

    def test_a_valid_payment_redirects_to_the_receipt(self, signed_in_client):
        response = signed_in_client.post(
            "/payments/INV-0001/pay",
            data={"amount": "1750000", "method_type": "cash", **CASH},
            follow_redirects=True,
        )
        assert response.status_code == 200
        assert b"Payment received" in response.data

    def test_an_overpayment_is_rejected_with_a_readable_message(self, signed_in_client):
        response = signed_in_client.post(
            "/payments/INV-0001/pay",
            data={"amount": "99000000", "method_type": "cash", **CASH},
        )
        assert response.status_code == 400
        assert b"exceeds the outstanding balance" in response.data

    def test_a_blank_amount_is_rejected(self, signed_in_client):
        response = signed_in_client.post(
            "/payments/INV-0001/pay", data={"amount": "", "method_type": "cash", **CASH}
        )
        assert response.status_code == 400

    def test_a_non_numeric_amount_is_rejected(self, signed_in_client):
        response = signed_in_client.post(
            "/payments/INV-0001/pay", data={"amount": "abc", "method_type": "cash", **CASH}
        )
        assert response.status_code == 400
        assert b"must be a number" in response.data

    def test_an_unknown_method_is_rejected(self, signed_in_client):
        response = signed_in_client.post(
            "/payments/INV-0001/pay", data={"amount": "1000", "method_type": "bitcoin"}
        )
        assert response.status_code == 400

    def test_the_submitted_amount_survives_a_failed_attempt(self, signed_in_client):
        """Clearing the form on failure makes the user retype what was already correct."""
        response = signed_in_client.post(
            "/payments/INV-0001/pay",
            data={"amount": "99000000", "method_type": "cash", **CASH},
        )
        assert b'value="99000000"' in response.data

    def test_an_unknown_invoice_returns_404(self, signed_in_client):
        assert signed_in_client.get("/payments/INV-9999").status_code == 404

    def test_the_payment_pages_require_sign_in(self, client):
        for path in ("/payments/", "/payments/INV-0001", "/payments/INV-0001/pay"):
            assert client.get(path).status_code == 302, path
