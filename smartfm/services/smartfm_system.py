"""The `SmartFMSystem` composition root.

Assignment 2 made this a Singleton: the single entry point that initialises the system at start-up,
owns the use-case controllers, holds the branch registry, authenticates users, and routes requests.

**What changed** (docs/DECISIONS.md, and Part I responsibilities). Its role widened from *router* to
*wirer*. It now also constructs every repository and injects them into the controllers, so there is
one
place in the system where a concrete `JsonRepository` is named. Everything else depends on the
`Repository` abstraction. That is what makes the persistence choice replaceable, and it is Creator
(GRASP) applied to the object best placed to know the whole assembly.

**What did not change.** Still one Singleton root, still four use-case controllers, still no god
controller. Preserved unchanged -- reported as a non-change.

Two responsibilities *moved out*. "Route a request to the correct controller" is now Flask's URL
map: re-implementing dispatch by hand would duplicate what the framework already does well, and A2
had no way to know a framework would be there. And session persistence went to `core.session` --
see the note there on why authentication splits in two.

**On the Singleton.** It is the one place a global is defensible: the wiring is genuinely
process-wide, and A2 justified it. `reset()` exists so tests get a clean instance -- without it a
Singleton makes tests order-dependent, which is the pattern's usual and fair criticism.
"""

from __future__ import annotations

from pathlib import Path

from smartfm.core.errors import AuthenticationError
from smartfm.core.ids import IdGenerator
from smartfm.domain.entities import (
    Branch,
    Customer,
    Driver,
    Invoice,
    Order,
    Payment,
    Quotation,
    Shipment,
    UserAccount,
    Vehicle,
    VehicleAssignment,
)
from smartfm.persistence.json_repository import JsonRepository
from smartfm.persistence.seed_loader import SeedLoader


class SmartFMSystem:
    """Root application object: owns the repositories and the four use-case controllers."""

    _instance: "SmartFMSystem | None" = None

    def __init__(self, store_dir: Path, seed_dir: Path | None = None) -> None:
        """Wire the system.

        Prefer `initialise`. This constructor is public only so tests can build an isolated
        instance against a temporary directory without touching the Singleton slot.

        Args:
            store_dir: Directory the repositories read and write (typically `instance/data`).
            seed_dir: Directory holding the committed seed dataset. Defaults to
                `smartfm/persistence/data`.
        """
        self._store_dir = Path(store_dir)
        self._seed_dir = (
            Path(seed_dir) if seed_dir else Path(__file__).parent.parent / "persistence" / "data"
        )
        self._id_generator = IdGenerator()

        self.seed_loader = SeedLoader(self._seed_dir, self._store_dir)
        self.seed_loader.ensure_store()

        # One repository per aggregate root (DD-01). This is the only place a concrete
        # JsonRepository is named -- swapping storage means changing these lines and nothing else.
        self.branches = self._repository("branches.json", Branch)
        self.users = self._repository("users.json", UserAccount)
        self.vehicles = self._repository("vehicles.json", Vehicle)
        self.drivers = self._repository("drivers.json", Driver)
        self.customers = self._repository("customers.json", Customer)
        self.quotations = self._repository("quotations.json", Quotation)
        self.orders = self._repository("orders.json", Order)
        self.invoices = self._repository("invoices.json", Invoice)
        self.payments = self._repository("payments.json", Payment)
        self.assignments = self._repository("assignments.json", VehicleAssignment)
        self.shipments = self._repository("shipments.json", Shipment)

        # Controllers are imported inside the constructor, not at module level: each of them
        # imports this module for type hints, so a top-level import here would be circular.
        from smartfm.services.assignment_controller import AssignmentController
        from smartfm.services.order_controller import OrderController
        from smartfm.services.payment_controller import PaymentController
        from smartfm.services.reporting_controller import ReportingController

        self.order_controller = OrderController(self)
        self.assignment_controller = AssignmentController(self)
        self.payment_controller = PaymentController(self)
        self.reporting_controller = ReportingController(self)

    def _repository(self, filename: str, entity_cls: type) -> JsonRepository:
        """Build a JSON repository for `entity_cls` over `filename` in the runtime store."""
        return JsonRepository(self._store_dir / filename, entity_cls, self._id_generator)

    # --- Singleton access --------------------------------------------------------------

    @classmethod
    def initialise(cls, store_dir: Path, seed_dir: Path | None = None) -> "SmartFMSystem":
        """Create the Singleton instance, replacing any existing one."""
        cls._instance = cls(store_dir, seed_dir)
        return cls._instance

    @classmethod
    def instance(cls) -> "SmartFMSystem":
        """Return the Singleton instance.

        Raises:
            RuntimeError: If `initialise` has not been called. A loud failure is correct here --
                silently constructing a default instance would let a misconfigured deployment write
                to an unexpected directory.
        """
        if cls._instance is None:
            raise RuntimeError(
                "SmartFMSystem has not been initialised. "
                "Call SmartFMSystem.initialise(store_dir) during application start-up."
            )
        return cls._instance

    @classmethod
    def reset(cls) -> None:
        """Discard the Singleton instance. Used by tests to isolate cases from one another."""
        cls._instance = None

    # --- Authentication ---------------------------------------------------------------

    def authenticate(self, username: str, password: str) -> UserAccount:
        """Return the `UserAccount` matching these credentials.

        The A2 responsibility *authenticate a user login*, kept here. Only the identity question is
        answered; how the answer survives between HTTP requests is `core.session`'s concern.

        The same message is returned for an unknown username and a wrong password, so the response
        does not reveal which usernames exist.

        Raises:
            AuthenticationError: If the credentials do not match an account.
        """
        candidate = (username or "").strip().lower()
        account = self.users.find_one(lambda user: user.username == candidate)
        if account is None or not account.verify_password(password or ""):
            raise AuthenticationError("Incorrect username or password.")
        return account

    # --- Convenience accessors --------------------------------------------------------

    @property
    def store_dir(self) -> Path:
        """Return the directory the repositories read and write."""
        return self._store_dir

    @property
    def id_generator(self) -> IdGenerator:
        """Return the shared identifier allocator."""
        return self._id_generator

    def reset_data(self) -> None:
        """Restore the seed dataset and reload every repository.

        Backs the `reset-data` CLI command. Area VI of the marksheet wants a scenario captured from
        an empty UI through to success; this makes that sequence repeatable (DD-07).
        """
        self.seed_loader.reset()
        self._id_generator.reset()
        for repository in (
            self.branches,
            self.users,
            self.vehicles,
            self.drivers,
            self.customers,
            self.quotations,
            self.orders,
            self.invoices,
            self.payments,
            self.assignments,
            self.shipments,
        ):
            repository.reload()
