"""Tests for the repository contract, JSON persistence, and id allocation.

Two properties matter most here, because everything above the persistence layer assumes them:

* **round-tripping** -- every entity that goes into a file comes back identical (DD-02);
* **id continuity across restart** -- a restart must never re-issue an id that is already in use,
  which would silently overwrite an existing order.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from smartfm.core.errors import ConflictError, NotFoundError
from smartfm.core.ids import IdGenerator
from smartfm.core.serialization import Serializable
from smartfm.domain.entities import Customer, Invoice, Order, Payment, Shipment, Vehicle
from smartfm.domain.enums import InvoiceStatus, ShipmentStatus, VehicleStatus
from smartfm.domain.payment_method import CardPayment
from smartfm.domain.value_objects import Schedule
from smartfm.persistence.json_repository import JsonRepository
from tests.conftest import at, make_address, make_cargo, make_customer, make_vehicle


@pytest.fixture
def customers(tmp_path: Path) -> JsonRepository:
    """A customer repository over a temporary file."""
    return JsonRepository(tmp_path / "customers.json", Customer, IdGenerator())


class TestIdGenerator:
    def test_allocates_sequential_prefixed_ids(self):
        generator = IdGenerator()
        assert generator.next_id("ORD") == "ORD-0001"
        assert generator.next_id("ORD") == "ORD-0002"

    def test_prefixes_are_counted_independently(self):
        generator = IdGenerator()
        generator.next_id("ORD")
        assert generator.next_id("INV") == "INV-0001"

    def test_observing_an_existing_id_prevents_reuse(self):
        """The restart-safety property: without this, a reboot re-issues ORD-0001."""
        generator = IdGenerator()
        generator.observe("ORD-0042")
        assert generator.next_id("ORD") == "ORD-0043"

    def test_a_lower_observed_id_does_not_rewind_the_counter(self):
        generator = IdGenerator()
        generator.observe("ORD-0042")
        generator.observe("ORD-0007")
        assert generator.next_id("ORD") == "ORD-0043"

    @pytest.mark.parametrize("value", ["", "not-an-id", "ORD-", "-1", None, "legacy_007"])
    def test_unrecognised_ids_are_ignored_rather_than_crashing(self, value):
        """Hand-edited seed data must not be able to break the bootstrap."""
        generator = IdGenerator()
        generator.observe(value)
        assert generator.next_id("ORD") == "ORD-0001"


class TestRepositoryCrud:
    def test_add_then_get(self, customers):
        customers.add(make_customer("CUS-1"))
        assert customers.get("CUS-1").company_name == "Test Trading Co."

    def test_get_returns_none_when_absent(self, customers):
        assert customers.get("CUS-nope") is None

    def test_get_or_raise_turns_a_dangling_reference_into_a_clear_error(self, customers):
        """The counterpart to DD-01: ID references have no compile-time guarantee."""
        with pytest.raises(NotFoundError) as raised:
            customers.get_or_raise("CUS-nope")
        assert "Customer" in str(raised.value)

    def test_adding_a_duplicate_id_is_rejected(self, customers):
        customers.add(make_customer("CUS-1"))
        with pytest.raises(ConflictError):
            customers.add(make_customer("CUS-1"))

    def test_updating_an_unknown_entity_is_rejected(self, customers):
        with pytest.raises(NotFoundError):
            customers.update(make_customer("CUS-1"))

    def test_update_persists_the_change(self, customers):
        customer = customers.add(make_customer("CUS-1"))
        customer.update_contact_details("New Contact", "new@test.vn", "+84 900 111 222")
        customers.update(customer)
        customers.reload()
        assert customers.get("CUS-1").contact_name == "New Contact"

    def test_save_adds_when_new_and_updates_when_present(self, customers):
        customers.save(make_customer("CUS-1"))
        assert customers.count() == 1
        customers.save(make_customer("CUS-1"))
        assert customers.count() == 1

    def test_delete_removes(self, customers):
        customers.add(make_customer("CUS-1"))
        customers.delete("CUS-1")
        assert customers.get("CUS-1") is None

    def test_deleting_an_unknown_entity_is_rejected(self, customers):
        with pytest.raises(NotFoundError):
            customers.delete("CUS-nope")

    def test_find_and_find_one(self, customers):
        customers.add(make_customer("CUS-1"))
        customers.add(make_customer("CUS-2"))
        assert len(customers.find(lambda c: c.id.startswith("CUS"))) == 2
        assert customers.find_one(lambda c: c.id == "CUS-2").id == "CUS-2"
        assert customers.find_one(lambda c: c.id == "nope") is None

    def test_next_id_uses_the_entity_prefix(self, customers):
        assert customers.next_id().startswith("CUS-")


class TestJsonFileBehaviour:
    def test_a_missing_file_is_created_empty(self, tmp_path):
        path = tmp_path / "nested" / "customers.json"
        JsonRepository(path, Customer, IdGenerator())
        assert path.exists()
        assert json.loads(path.read_text(encoding="utf-8")) == []

    def test_data_survives_a_restart(self, tmp_path):
        path = tmp_path / "customers.json"
        first = JsonRepository(path, Customer, IdGenerator())
        first.add(make_customer("CUS-1"))

        second = JsonRepository(path, Customer, IdGenerator())
        assert second.get("CUS-1").company_name == "Test Trading Co."

    def test_ids_continue_from_the_file_after_a_restart(self, tmp_path):
        path = tmp_path / "customers.json"
        first = JsonRepository(path, Customer, IdGenerator())
        first.add(make_customer(first.next_id()))
        first.add(make_customer(first.next_id()))

        second = JsonRepository(path, Customer, IdGenerator())
        assert second.next_id() == "CUS-0003"

    def test_the_file_is_human_readable_utf8(self, tmp_path):
        """Indented, non-escaped: the team hand-edits seed files, and markers may open them."""
        path = tmp_path / "customers.json"
        repository = JsonRepository(path, Customer, IdGenerator())
        repository.add(make_customer("CUS-1"))
        raw = path.read_text(encoding="utf-8")
        assert "\n  " in raw
        assert "\\u" not in raw

    def test_no_temporary_file_is_left_behind(self, tmp_path):
        """Atomic write: temp file is moved over the target, never left as debris."""
        path = tmp_path / "customers.json"
        JsonRepository(path, Customer, IdGenerator()).add(make_customer("CUS-1"))
        assert not (tmp_path / "customers.tmp").exists()

    def test_an_empty_file_loads_as_an_empty_collection(self, tmp_path):
        path = tmp_path / "customers.json"
        path.write_text("", encoding="utf-8")
        assert JsonRepository(path, Customer, IdGenerator()).count() == 0


class TestSerializationRoundTrip:
    """Every entity must survive to_dict -> from_dict unchanged (DD-02)."""

    def test_customer(self, tmp_path):
        original = make_customer("CUS-1")
        restored = Customer.from_dict(original.to_dict())
        assert restored.id == original.id
        assert restored.address == original.address
        assert restored.email == original.email

    def test_vehicle_keeps_its_embedded_type_and_status(self):
        original = make_vehicle("VEH-1", status=VehicleStatus.MAINTENANCE)
        restored = Vehicle.from_dict(original.to_dict())
        assert restored.status is VehicleStatus.MAINTENANCE
        assert restored.vehicle_type == original.vehicle_type

    def test_order_keeps_both_addresses_and_its_cargo(self):
        original = Order(
            "ORD-1", "CUS-1", "BRN-1", make_cargo(), make_address("A"), make_address("B"), at()
        )
        restored = Order.from_dict(original.to_dict())
        assert restored.pickup_address != restored.delivery_address
        assert restored.cargo == original.cargo

    def test_invoice_keeps_its_balance_and_status(self):
        original = Invoice("INV-1", "ORD-1", "CUS-1", 1_000_000.0, at())
        original.record_payment(250_000.0)
        restored = Invoice.from_dict(original.to_dict())
        assert restored.status is InvoiceStatus.PARTIALLY_PAID
        assert restored.balance_vnd == 750_000.0

    def test_payment_keeps_its_receipt(self):
        original = Payment(
            "PAY-1",
            "INV-1",
            1_000.0,
            CardPayment("A", "4111111111111111", "12/28").method_type,
            at(),
        )
        original.process_with(CardPayment("A", "4111111111111111", "12/28"), now=at(2))
        restored = Payment.from_dict(original.to_dict())
        assert restored.is_successful
        assert restored.receipt is not None
        assert restored.receipt.amount_vnd == 1_000.0

    def test_a_pending_payment_round_trips_without_a_receipt(self):
        original = Payment(
            "PAY-1",
            "INV-1",
            1_000.0,
            CardPayment("A", "4111111111111111", "12/28").method_type,
            at(),
        )
        assert Payment.from_dict(original.to_dict()).receipt is None

    def test_shipment_keeps_its_full_tracking_history(self):
        original = Shipment("SHP-1", "ORD-1", "ASG-1", Schedule(at(2, 6), at(2, 16)), at(1))
        original.add_tracking_update(ShipmentStatus.PICKED_UP, "Depot", now=at(2, 6))
        original.add_tracking_update(ShipmentStatus.IN_TRANSIT, "Highway", now=at(2, 10))

        restored = Shipment.from_dict(original.to_dict())
        assert len(restored.tracking_updates) == 2
        assert restored.tracking_updates[0].location == "Depot"
        assert restored.status is ShipmentStatus.IN_TRANSIT

    def test_entities_satisfy_the_serializable_protocol(self):
        assert isinstance(make_customer(), Serializable)
        assert isinstance(make_vehicle(), Serializable)
