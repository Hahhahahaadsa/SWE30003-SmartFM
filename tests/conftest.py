"""Shared pytest fixtures.

Every fixture builds against a `tmp_path`, so tests never read or write the real data store. The
`SmartFMSystem` Singleton is reset around each test -- without that, one test's data would leak into
the next and failures would depend on ordering. That discipline is the price of the Singleton, and
`SmartFMSystem.reset()` exists precisely to pay it.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from smartfm.app import create_app
from smartfm.domain.entities import Branch, Customer, Driver, UserAccount, Vehicle
from smartfm.domain.enums import Role, VehicleStatus
from smartfm.domain.value_objects import Address, Cargo, VehicleType
from smartfm.services.smartfm_system import SmartFMSystem

SEED_DIR = Path(__file__).resolve().parent.parent / "smartfm" / "persistence" / "data"


@pytest.fixture(autouse=True)
def _reset_singleton():
    """Guarantee a clean Singleton before and after every test."""
    SmartFMSystem.reset()
    yield
    SmartFMSystem.reset()


@pytest.fixture
def system(tmp_path: Path) -> SmartFMSystem:
    """A fully wired system over a temporary store, seeded from the committed dataset."""
    return SmartFMSystem.initialise(store_dir=tmp_path / "data", seed_dir=SEED_DIR)


@pytest.fixture
def empty_system(tmp_path: Path) -> SmartFMSystem:
    """A wired system with empty repositories.

    Seeded from a directory containing no files, so `SeedLoader` creates empty collections. Used
    where seed records would obscure what a test is asserting.
    """
    empty_seed = tmp_path / "empty-seed"
    empty_seed.mkdir()
    return SmartFMSystem.initialise(store_dir=tmp_path / "data", seed_dir=empty_seed)


@pytest.fixture
def app(tmp_path: Path):
    """A Flask application in testing configuration over a temporary store."""
    return create_app("testing", data_dir=tmp_path / "data")


@pytest.fixture
def client(app):
    """An unauthenticated test client."""
    return app.test_client()


@pytest.fixture
def signed_in_client(app):
    """A test client already signed in as branch staff at the Ho Chi Minh City office."""
    test_client = app.test_client()
    test_client.post("/login", data={"username": "hcm.staff", "password": "staff123"})
    return test_client


@pytest.fixture
def manager_client(app):
    """A test client signed in as the Ho Chi Minh City branch manager.

    Distinct from `signed_in_client` because approval and reporting are role-gated: a test that
    needs authority must not silently borrow the staff session and pass for the wrong reason.
    """
    test_client = app.test_client()
    test_client.post("/login", data={"username": "hcm.manager", "password": "manager123"})
    return test_client


# --- Object builders -------------------------------------------------------------
# Named helpers rather than fixtures so a test can build several variants in one case.


def make_address(street: str = "1 Test Street") -> Address:
    """Return a valid address."""
    return Address(street=street, ward="Ward 1", district="District 1", city="Ho Chi Minh City")


def make_cargo(
    weight_kg: float = 500.0,
    volume_m3: float = 2.0,
    quantity: int = 1,
    **flags: bool,
) -> Cargo:
    """Return valid cargo, overridable per test."""
    return Cargo(
        description="Test cargo",
        weight_kg=weight_kg,
        volume_m3=volume_m3,
        quantity=quantity,
        fragile=flags.get("fragile", False),
        hazardous=flags.get("hazardous", False),
        requires_refrigeration=flags.get("requires_refrigeration", False),
    )


def make_vehicle_type(
    code: str = "VAN",
    max_payload_kg: float = 1000,
    max_volume_m3: float = 6,
    refrigerated: bool = False,
) -> VehicleType:
    """Return a valid vehicle type."""
    return VehicleType(
        code=code,
        name=f"Test {code}",
        max_payload_kg=max_payload_kg,
        max_volume_m3=max_volume_m3,
        refrigerated=refrigerated,
        base_rate_vnd=500_000,
    )


def make_branch(entity_id: str = "BRN-9001") -> Branch:
    """Return a valid branch."""
    return Branch(entity_id, "Test Branch", make_address(), "+84 28 0000 0000")


def make_user(
    entity_id: str = "USR-9001",
    role: Role = Role.BRANCH_STAFF,
    password: str = "secret123",
) -> UserAccount:
    """Return a valid user account with a hashed password."""
    return UserAccount.create(
        entity_id, f"user{entity_id}", "Test User", role, "BRN-9001", password
    )


def make_customer(entity_id: str = "CUS-9001") -> Customer:
    """Return a valid customer."""
    return Customer(
        entity_id,
        "Test Trading Co.",
        "Test Contact",
        "contact@test.vn",
        "+84 900 000 000",
        make_address(),
    )


def make_vehicle(
    entity_id: str = "VEH-9001",
    status: VehicleStatus = VehicleStatus.AVAILABLE,
    vehicle_type: VehicleType | None = None,
) -> Vehicle:
    """Return a valid vehicle."""
    return Vehicle(
        entity_id,
        "51C-000.00",
        "BRN-9001",
        vehicle_type or make_vehicle_type(),
        status,
    )


def make_driver(entity_id: str = "DRV-9001") -> Driver:
    """Return a valid driver."""
    return Driver(entity_id, "Test Driver", "B2-00000000", "BRN-9001")


def at(day: int = 1, hour: int = 8) -> datetime:
    """Return a fixed datetime in July 2026, so assertions never depend on the clock."""
    return datetime(2026, 7, day, hour, 0, 0)
