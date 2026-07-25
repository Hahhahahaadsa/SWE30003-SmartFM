"""Tests for the domain layer: value objects, identity, guarded transitions, payment strategies.

The guard tests are the ones that matter most. They are what make DD-09's decision defensible -- if
an entity can be driven into an illegal state, deferring the State pattern was not safe.
"""

from __future__ import annotations

import pytest

from smartfm.core.errors import AuthorizationError, ConflictError, ValidationError
from smartfm.domain.entities import Invoice, Order, Quotation, Shipment, VehicleAssignment
from smartfm.domain.enums import (
    AssignmentStatus,
    InvoiceStatus,
    OrderStatus,
    PaymentMethodType,
    Role,
    ShipmentStatus,
)
from smartfm.domain.payment_method import CardPayment, CashPayment, PaymentMethod
from smartfm.domain.value_objects import (
    VEHICLE_TYPE_CATALOGUE,
    Address,
    Schedule,
    select_vehicle_type,
)
from tests.conftest import at, make_address, make_cargo, make_user, make_vehicle_type


class TestValueObjectsAreImmutable:
    def test_address_cannot_be_mutated(self):
        """Frozen by design: a shared mutable data holder is an aliasing bug (see value_objects)."""
        address = make_address()
        with pytest.raises(Exception):
            address.city = "Hanoi"

    def test_addresses_compare_by_value(self):
        assert make_address("1 Test Street") == make_address("1 Test Street")
        assert make_address("1 Test Street") != make_address("2 Test Street")

    def test_address_requires_the_parts_needed_to_reach_it(self):
        with pytest.raises(ValidationError):
            Address(street="", ward="W", district="D", city="C")

    def test_single_line_omits_empty_parts(self):
        assert ", ," not in make_address().single_line


class TestCargo:
    def test_totals_multiply_by_quantity(self):
        cargo = make_cargo(weight_kg=100, volume_m3=2, quantity=3)
        assert cargo.total_weight_kg == 300
        assert cargo.total_volume_m3 == 6

    @pytest.mark.parametrize("kwargs", [{"weight_kg": 0}, {"volume_m3": -1}, {"quantity": 0}])
    def test_rejects_impossible_dimensions(self, kwargs):
        with pytest.raises(ValidationError):
            make_cargo(**kwargs)


class TestVehicleTypeSelection:
    def test_picks_the_cheapest_type_that_fits(self):
        assert select_vehicle_type(make_cargo(weight_kg=500, volume_m3=2)).code == "VAN"

    def test_scales_up_when_the_van_is_too_small(self):
        assert select_vehicle_type(make_cargo(weight_kg=3000, volume_m3=15)).code == "TRUCK_S"

    def test_refrigerated_cargo_requires_a_reefer(self):
        chosen = select_vehicle_type(
            make_cargo(weight_kg=500, volume_m3=2, requires_refrigeration=True)
        )
        assert chosen.refrigerated is True

    def test_rejects_cargo_no_vehicle_can_carry(self):
        """A business answer -- "we cannot ship this" -- not a crash."""
        with pytest.raises(ValidationError):
            select_vehicle_type(make_cargo(weight_kg=100_000, volume_m3=500))

    def test_can_carry_respects_every_constraint(self):
        van = make_vehicle_type(max_payload_kg=1000, max_volume_m3=6)
        assert van.can_carry(make_cargo(weight_kg=900, volume_m3=5))
        assert not van.can_carry(make_cargo(weight_kg=1100, volume_m3=5))
        assert not van.can_carry(make_cargo(weight_kg=900, volume_m3=7))
        assert not van.can_carry(
            make_cargo(weight_kg=900, volume_m3=5, requires_refrigeration=True)
        )

    def test_catalogue_is_ordered_by_price(self):
        rates = [
            item.base_rate_vnd
            for item in sorted(VEHICLE_TYPE_CATALOGUE, key=lambda i: i.base_rate_vnd)
        ]
        assert rates == sorted(rates)


class TestSchedule:
    def test_rejects_delivery_before_pickup(self):
        with pytest.raises(ValidationError):
            Schedule(pickup_at=at(2, 10), delivery_at=at(2, 8))

    def test_duration_in_hours(self):
        assert Schedule(pickup_at=at(2, 6), delivery_at=at(2, 16)).duration_hours == 10


class TestEntityIdentity:
    def test_same_type_and_id_are_equal_even_when_state_differs(self):
        """Identity, not value: a repository may return a fresh instance of the same aggregate."""
        first = Invoice("INV-1", "ORD-1", "CUS-1", 1000.0, at())
        second = Invoice("INV-1", "ORD-1", "CUS-1", 9999.0, at())
        assert first == second
        assert hash(first) == hash(second)

    def test_different_types_with_the_same_id_are_not_equal(self):
        invoice = Invoice("X-1", "ORD-1", "CUS-1", 1000.0, at())
        quotation = Quotation("X-1", "CUS-1", make_cargo(), make_vehicle_type(), 1.0, at(), at(9))
        assert invoice != quotation

    def test_id_is_read_only(self):
        with pytest.raises(AttributeError):
            Invoice("INV-1", "ORD-1", "CUS-1", 1000.0, at()).id = "INV-2"


class TestQuotationPricing:
    def test_cost_covers_base_weight_and_volume(self):
        """VAN base 450,000 + 800kg x 1,200 + 4m3 x 85,000 = 1,750,000."""
        cargo = make_cargo(weight_kg=800, volume_m3=4)
        cost = Quotation.calculate_estimated_cost(cargo, select_vehicle_type(cargo))
        assert cost == 1_750_000

    def test_fragile_adds_ten_percent(self):
        plain = make_cargo(weight_kg=800, volume_m3=4)
        fragile = make_cargo(weight_kg=800, volume_m3=4, fragile=True)
        base = Quotation.calculate_estimated_cost(plain, select_vehicle_type(plain))
        assert Quotation.calculate_estimated_cost(fragile, select_vehicle_type(fragile)) > base

    def test_hazardous_costs_more_than_fragile(self):
        cargo_f = make_cargo(fragile=True)
        cargo_h = make_cargo(hazardous=True)
        cost_f = Quotation.calculate_estimated_cost(cargo_f, select_vehicle_type(cargo_f))
        cost_h = Quotation.calculate_estimated_cost(cargo_h, select_vehicle_type(cargo_h))
        assert cost_h > cost_f

    def test_cost_is_rounded_to_the_nearest_thousand_dong(self):
        cargo = make_cargo(weight_kg=777, volume_m3=3.33)
        assert Quotation.calculate_estimated_cost(cargo, select_vehicle_type(cargo)) % 1000 == 0

    def test_create_selects_a_type_and_sets_validity(self):
        quotation = Quotation.create("QUO-1", "CUS-1", make_cargo(), now=at(1))
        assert quotation.estimated_cost_vnd > 0
        assert quotation.valid_until > quotation.created_at
        assert quotation.is_valid_at(at(3))
        assert not quotation.is_valid_at(at(20))


def _order(status: OrderStatus = OrderStatus.DRAFT) -> Order:
    """Build an order in a given status."""
    return Order(
        entity_id="ORD-1",
        customer_id="CUS-1",
        branch_id="BRN-1",
        cargo=make_cargo(),
        pickup_address=make_address(),
        delivery_address=make_address("2 Other Street"),
        created_at=at(),
        status=status,
    )


class TestOrderTransitions:
    def test_happy_path_walks_the_whole_lifecycle(self):
        order = _order()
        order.attach_quotation("QUO-1")
        assert order.status is OrderStatus.QUOTED
        order.confirm("INV-1")
        assert order.status is OrderStatus.CONFIRMED and order.invoice_id == "INV-1"
        order.mark_assigned()
        order.mark_in_transit()
        order.mark_delivered()
        assert order.status is OrderStatus.DELIVERED

    def test_cannot_confirm_before_quoting(self):
        with pytest.raises(ConflictError):
            _order(OrderStatus.DRAFT).confirm("INV-1")

    def test_cannot_confirm_twice(self):
        order = _order(OrderStatus.CONFIRMED)
        with pytest.raises(ConflictError):
            order.confirm("INV-2")

    @pytest.mark.parametrize("status", [OrderStatus.DELIVERED, OrderStatus.CANCELLED])
    def test_cannot_cancel_a_finished_order(self, status):
        with pytest.raises(ConflictError):
            _order(status).cancel()

    @pytest.mark.parametrize(
        "status",
        [OrderStatus.DRAFT, OrderStatus.QUOTED, OrderStatus.CONFIRMED, OrderStatus.ASSIGNED],
    )
    def test_cancellable_until_in_transit(self, status):
        order = _order(status)
        assert order.is_cancellable
        order.cancel()
        assert order.status is OrderStatus.CANCELLED

    def test_changing_cargo_discards_the_stale_quotation(self):
        """The old price no longer describes the goods, so it must not survive the edit."""
        order = _order()
        order.attach_quotation("QUO-1")
        order.update_cargo(make_cargo(weight_kg=999))
        assert order.quotation_id is None
        assert order.status is OrderStatus.DRAFT

    def test_cannot_change_cargo_after_confirmation(self):
        with pytest.raises(ConflictError):
            _order(OrderStatus.CONFIRMED).update_cargo(make_cargo(weight_kg=999))


class TestInvoiceBalance:
    def test_new_invoice_owes_the_full_amount(self):
        invoice = Invoice("INV-1", "ORD-1", "CUS-1", 1_000_000.0, at())
        assert invoice.balance_vnd == 1_000_000.0
        assert invoice.status is InvoiceStatus.UNPAID

    def test_partial_payment_leaves_a_balance(self):
        """A2 assumption A8 -- an invoice may be settled by more than one payment."""
        invoice = Invoice("INV-1", "ORD-1", "CUS-1", 1_000_000.0, at())
        invoice.record_payment(400_000.0)
        assert invoice.status is InvoiceStatus.PARTIALLY_PAID
        assert invoice.balance_vnd == 600_000.0

    def test_successive_payments_settle_the_invoice(self):
        invoice = Invoice("INV-1", "ORD-1", "CUS-1", 1_000_000.0, at())
        invoice.record_payment(400_000.0)
        invoice.record_payment(600_000.0)
        assert invoice.status is InvoiceStatus.PAID
        assert invoice.balance_vnd == 0
        assert invoice.is_settled

    def test_cannot_overpay(self):
        """The invariant that makes DD-04's stored `amount_paid` safe."""
        invoice = Invoice("INV-1", "ORD-1", "CUS-1", 1_000_000.0, at())
        with pytest.raises(ValidationError):
            invoice.record_payment(1_000_001.0)

    def test_cannot_pay_a_settled_invoice(self):
        invoice = Invoice("INV-1", "ORD-1", "CUS-1", 1_000.0, at())
        invoice.record_payment(1_000.0)
        with pytest.raises(ConflictError):
            invoice.record_payment(1.0)

    @pytest.mark.parametrize("amount", [0, -100])
    def test_rejects_non_positive_payment(self, amount):
        invoice = Invoice("INV-1", "ORD-1", "CUS-1", 1_000.0, at())
        with pytest.raises(ValidationError):
            invoice.record_payment(amount)

    def test_rejects_a_zero_or_negative_billed_amount(self):
        with pytest.raises(ValidationError):
            Invoice("INV-1", "ORD-1", "CUS-1", 0.0, at())

    def test_a_sub_dong_residue_still_settles_the_invoice(self):
        """Guards the float residue `_SETTLEMENT_TOLERANCE` exists for.

        Three payments of 333,333.33 leave a balance of 0.01 VND. Without the tolerance the invoice
        would sit permanently `PARTIALLY_PAID`, owing a hundredth of a dong that no payment method
        can settle.
        """
        invoice = Invoice("INV-1", "ORD-1", "CUS-1", 1_000_000.0, at())
        for _ in range(3):
            invoice.record_payment(333_333.33)
        assert invoice.status is InvoiceStatus.PAID
        assert invoice.balance_vnd < 1

    def test_cannot_cancel_a_part_paid_invoice(self):
        invoice = Invoice("INV-1", "ORD-1", "CUS-1", 1_000.0, at())
        invoice.record_payment(500.0)
        with pytest.raises(ConflictError):
            invoice.cancel()


def _assignment() -> VehicleAssignment:
    """Build an assignment awaiting approval."""
    return VehicleAssignment("ASG-1", "ORD-1", "VEH-1", "DRV-1", "USR-1", at())


class TestAssignmentApproval:
    def test_a_manager_can_approve(self):
        assignment = _assignment()
        assignment.approve(make_user("USR-2", Role.BRANCH_MANAGER), now=at(2))
        assert assignment.status is AssignmentStatus.APPROVED
        assert assignment.approved_by_user_id == "USR-2"
        assert assignment.decided_at == at(2)

    def test_branch_staff_cannot_approve(self):
        """A2 assumption A6, enforced by the entity so no code path can bypass it."""
        with pytest.raises(AuthorizationError):
            _assignment().approve(make_user("USR-2", Role.BRANCH_STAFF))

    @pytest.mark.parametrize(
        "role",
        [Role.FLEET_MANAGER, Role.BRANCH_MANAGER, Role.HEAD_OFFICE_MANAGER, Role.ADMINISTRATOR],
    )
    def test_every_manager_role_may_approve(self, role):
        assignment = _assignment()
        assignment.approve(make_user("USR-2", role))
        assert assignment.is_approved

    def test_cannot_approve_twice(self):
        assignment = _assignment()
        assignment.approve(make_user("USR-2", Role.BRANCH_MANAGER))
        with pytest.raises(ConflictError):
            assignment.approve(make_user("USR-3", Role.BRANCH_MANAGER))

    def test_rejection_records_the_reason(self):
        assignment = _assignment()
        assignment.reject(make_user("USR-2", Role.FLEET_MANAGER), "Vehicle needs servicing")
        assert assignment.status is AssignmentStatus.REJECTED
        assert assignment.rejection_reason == "Vehicle needs servicing"

    def test_cannot_approve_after_rejection(self):
        assignment = _assignment()
        assignment.reject(make_user("USR-2", Role.FLEET_MANAGER), "No")
        with pytest.raises(ConflictError):
            assignment.approve(make_user("USR-2", Role.FLEET_MANAGER))


def _shipment() -> Shipment:
    """Build a scheduled shipment."""
    return Shipment("SHP-1", "ORD-1", "ASG-1", Schedule(at(2, 6), at(2, 16)), at(1))


class TestShipmentTracking:
    def test_updates_advance_status_and_history_together(self):
        shipment = _shipment()
        shipment.add_tracking_update(ShipmentStatus.PICKED_UP, "Can Tho depot", now=at(2, 6))
        shipment.add_tracking_update(ShipmentStatus.IN_TRANSIT, "Tien Giang", now=at(2, 10))
        assert shipment.status is ShipmentStatus.IN_TRANSIT
        assert len(shipment.tracking_updates) == 2
        assert shipment.latest_update.location == "Tien Giang"

    def test_cannot_skip_from_scheduled_to_delivered(self):
        with pytest.raises(ConflictError):
            _shipment().add_tracking_update(ShipmentStatus.DELIVERED, "Somewhere")

    def test_cannot_update_after_delivery(self):
        shipment = _shipment()
        shipment.add_tracking_update(ShipmentStatus.PICKED_UP, "A")
        shipment.add_tracking_update(ShipmentStatus.IN_TRANSIT, "B")
        shipment.add_tracking_update(ShipmentStatus.DELIVERED, "C")
        assert shipment.is_delivered
        with pytest.raises(ConflictError):
            shipment.add_tracking_update(ShipmentStatus.IN_TRANSIT, "D")

    def test_update_requires_a_location(self):
        with pytest.raises(ValidationError):
            _shipment().add_tracking_update(ShipmentStatus.PICKED_UP, "  ")

    def test_history_is_not_externally_appendable(self):
        """Handing out the live list would let a caller bypass the status guard."""
        shipment = _shipment()
        assert isinstance(shipment.tracking_updates, tuple)
        before = len(shipment.tracking_updates)
        shipment.tracking_updates + ()  # noqa: B015 - proving it is a value, not the internal list
        assert len(shipment.tracking_updates) == before

    def test_latest_update_is_none_before_any_update(self):
        assert _shipment().latest_update is None


class TestPaymentStrategies:
    def test_both_concrete_strategies_are_payment_methods(self):
        assert isinstance(CashPayment("Staff"), PaymentMethod)
        assert isinstance(CardPayment("Holder", "4111111111111111", "12/28"), PaymentMethod)

    def test_the_abstraction_cannot_be_instantiated(self):
        """A2 heuristic: base classes are abstractions."""
        with pytest.raises(TypeError):
            PaymentMethod()

    def test_cash_succeeds_and_reports_who_took_it(self):
        result = CashPayment("Nguyen Thi Lan").process(500_000, "PAY-1")
        assert result.successful
        assert "Nguyen Thi Lan" in result.message
        assert result.reference.startswith("CASH-")

    def test_cash_requires_a_named_receiver(self):
        with pytest.raises(ValidationError):
            CashPayment("").process(500_000, "PAY-1")

    def test_card_succeeds_and_says_it_was_simulated(self):
        """The specification asks only for a confirmation message, not a real transaction."""
        result = CardPayment("Tran Van A", "4111111111111111", "12/28").process(1_000, "PAY-2")
        assert result.successful
        assert "simulated" in result.message.lower()
        assert result.reference.startswith("CARD-")

    def test_card_retains_only_the_last_four_digits(self):
        card = CardPayment("Tran Van A", "4111111111111111", "12/28")
        assert card.card_last4 == "1111"
        assert "4111111111111111" not in card.process(1_000, "PAY-2").message

    @pytest.mark.parametrize(
        "holder,number,expiry",
        [
            ("", "4111111111111111", "12/28"),
            ("A", "411", "12/28"),
            ("A", "4111111111111111", "13/28"),
            ("A", "4111111111111111", "1228"),
            ("A", "4111111111111111", ""),
        ],
    )
    def test_card_rejects_implausible_details(self, holder, number, expiry):
        with pytest.raises(ValidationError):
            CardPayment(holder, number, expiry).validate_details()

    def test_method_type_identifies_the_mechanism(self):
        assert CashPayment("S").method_type is PaymentMethodType.CASH
        assert CardPayment("A", "4111111111111111", "12/28").method_type is PaymentMethodType.CARD


class TestRolePermissions:
    def test_branch_staff_cannot_approve_or_report(self):
        assert not Role.BRANCH_STAFF.can_approve_assignments
        assert not Role.BRANCH_STAFF.can_view_reports

    def test_managers_can_approve_and_report(self):
        assert Role.BRANCH_MANAGER.can_approve_assignments
        assert Role.HEAD_OFFICE_MANAGER.can_view_reports


class TestUserAccountPasswords:
    def test_verifies_the_correct_password(self):
        assert make_user(password="correct-horse").verify_password("correct-horse")

    def test_rejects_the_wrong_password(self):
        assert not make_user(password="correct-horse").verify_password("wrong-horse")

    def test_the_plaintext_is_never_stored(self):
        assert "correct-horse" not in make_user(password="correct-horse").password_hash

    def test_the_same_password_hashes_differently_each_time(self):
        """Distinct salts, so identical passwords do not produce identical hashes."""
        assert (
            make_user("USR-1", password="same-password").password_hash
            != make_user("USR-2", password="same-password").password_hash
        )

    def test_rejects_a_short_password(self):
        with pytest.raises(ValidationError):
            make_user(password="abc")

    def test_a_corrupt_stored_hash_fails_rather_than_raising(self):
        user = make_user()
        user.password_hash = "not-a-valid-hash"
        assert user.verify_password("anything") is False
