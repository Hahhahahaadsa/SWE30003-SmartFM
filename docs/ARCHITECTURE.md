# SmartFM — Architectural Style

Working notes for **Area IV of the marksheet** (Architecture Style(s), 10 points). The specification
asks for the style(s), and for the specific **components, connections and constraints** between
them — noting that a component sits at a higher level of abstraction than a class and may contain
several.

Not the final report prose. This records what the code actually does so the write-up is evidence-
backed rather than aspirational.

---

## 1. The styles, and why these

SmartFM combines two styles. Assignment 2 named neither, because at a high-level design stage there
was no persistence and no UI to arrange.

### 1.1 Layered (primary)

Four layers, each depending only inward:

```
        +-------------------------------------------+
        |  Presentation   api/ + web/                |
        +-------------------------------------------+
                        |  calls
                        v
        +-------------------------------------------+
        |  Application    services/                  |
        +-------------------------------------------+
                        |  calls
                        v
        +-------------------------------------------+
        |  Domain         domain/                    |   <-- depends on nothing
        +-------------------------------------------+
                        ^
                        |  implements interfaces owned by the domain
        +-------------------------------------------+
        |  Infrastructure persistence/               |
        +-------------------------------------------+

        core/  is cross-cutting: used by every layer, depends on none of them
```

**Why layered.** The dominant quality concerns are modifiability and testability. The case study
requires the storage mechanism to be replaceable (JSON now, a database later) and the four business
areas to be developed in parallel by three people of mixed experience. Layering addresses both:
a change to storage is confined to one layer, and each area is a vertical slice across the upper
layers that touches nobody else's files.

**The constraint that makes it real.** Dependencies point inward only. `domain` imports nothing from
`persistence`, `services`, `api`, or Flask. This is not a convention — `tests/test_architecture.py`
parses every import statement in the package and fails the build if the rule is broken.

### 1.2 Repository (secondary, at the domain/infrastructure seam)

The domain declares `Repository[T]`; the infrastructure layer implements it as `JsonRepository`.
The dependency is therefore **inverted**: the inner layer owns the interface and the outer layer
conforms to it, rather than the domain depending on a storage library.

**Why.** Protected Variations against the storage decision, which the specification explicitly
leaves open ("files may also be used ... instead of using databases"). Swapping to SQLite means
adding one `Repository[T]` subclass and changing eleven lines in `SmartFMSystem`. No entity, no
controller, and no route changes.

### 1.3 What was considered and rejected

**Service-Oriented Architecture.** The implementation plan suggested "an SOA flavour at the service
boundary". Rejected as a *claim*, though the shape is present. SmartFM's controllers are in-process
objects called directly; there is no network boundary, no independent deployment, no service
contract or discovery. Calling this SOA would describe an architecture the code does not have, and
a marker reading `services/` would see ordinary application services. The genuinely SOA-like
property — that the four areas communicate through shared persisted state rather than direct calls
— is better described as it is (see §3.2) than dressed in a style name it has not earned.

**Model-View-Controller.** Partly present (Jinja templates as view, blueprints as controller), but
MVC describes the presentation layer only and says nothing about the domain/persistence split that
is the interesting part here. Layered subsumes it.

---

## 2. Components

A component is above the class level. Ten, with the classes each contains.

| # | Component | Layer | Responsibility | Principal classes |
|---|-----------|-------|----------------|-------------------|
| C1 | **Domain Model** | Domain | Business entities, their invariants and lifecycles | `Customer`, `Order`, `Quotation`, `Invoice`, `Payment`, `Shipment`, `VehicleAssignment`, `Vehicle`, `Driver`, `Branch`, `UserAccount`, `Entity` |
| C2 | **Value Objects & Enumerations** | Domain | Immutable data holders and typed attribute values | `Address`, `Cargo`, `VehicleType`, `Schedule`, `TrackingUpdate`, `Receipt`, `Report`; `OrderStatus`, `InvoiceStatus`, `PaymentStatus`, `AssignmentStatus`, `ShipmentStatus`, `Role`, … |
| C3 | **Payment Strategy Family** | Domain | Interchangeable payment mechanisms | `PaymentMethod` (abstract), `CashPayment`, `CardPayment`, `PaymentResult` |
| C4 | **Persistence** | Infrastructure | Aggregate storage and retrieval; hides the storage format | `Repository[T]`, `JsonRepository`, `SeedLoader` |
| C5 | **Application Services** | Application | Coordinate multi-aggregate use-case workflows | `OrderController`, `AssignmentController`, `PaymentController`, `ReportingController` |
| C6 | **Composition Root** | Application | Construct and wire the whole system; authenticate | `SmartFMSystem` (Singleton) |
| C7 | **Cross-cutting Core** | All | Validation, error taxonomy, id allocation, hashing, session | `Validator`, `DomainError` hierarchy, `IdGenerator`, `SessionManager`, `Serializable` |
| C8 | **Web API** | Presentation | Translate HTTP to service calls; one blueprint per area | `auth_routes`, `main_routes`, `order_routes`, `assignment_routes`, `payment_routes`, `reporting_routes` |
| C9 | **Web UI** | Presentation | Render pages and forms | Jinja2 templates, `main.css` |
| C10 | **App Composition** | Bootstrap | Application factory, blueprint registration, error handling, CLI | `create_app`, `Config` hierarchy, `wsgi` |

Note that C1–C3 are all *domain* but are separate components: they have different change drivers
(business rules, data shapes, payment mechanisms) and different stability. C2 is the most stable,
C3 the most likely to gain a member.

---

## 3. Connectors

### 3.1 Connector types in use

| Connector | Between | Mechanism | Constraint it carries |
|-----------|---------|-----------|----------------------|
| **K1 Direct method call** | C8 → C5, C5 → C1 | Python call | Downward only. A route never touches a repository directly; a controller never renders. |
| **K2 Interface (abstract) call** | C5 → C4 | `Repository[T]` | Services name only the abstraction. Only C6 names `JsonRepository`. |
| **K3 Dependency injection** | C6 → C5 | Constructor parameter | Controllers receive the composition root; they never look up a global. |
| **K4 Shared persistent state** | C5 ↔ C5 (between areas) | JSON files via repositories | **No controller imports another controller.** The four areas exchange data only through stored aggregates. |
| **K5 HTTP request/response** | Browser → C8 | Flask routing | The only entry point. |
| **K6 Template rendering** | C8 → C9 | Jinja2 context | Templates receive prepared values; no business logic in a template. |
| **K7 Exception propagation** | Any → C10 | `DomainError` hierarchy | Every expected failure carries its own HTTP status; one handler translates all of them. |

### 3.2 K4 is the load-bearing one

The four business areas are built by three people over one week. K4 is what makes that safe.

Because BA3 Payment reads invoices from `InvoiceRepository` rather than calling
`OrderController.confirm_order`, Payment can be built, run and demonstrated while BA1 is still
half-written — the seed dataset supplies the invoices. The same holds for BA4 Reporting, which reads
shipments, assignments and payments from their repositories.

This directly satisfies the specification's requirement that the chosen areas be *"fully functional,
even when having dependency on other areas"*, and it is why the dependency between areas is drawn as
a data-flow connector rather than a call.

The cost is honest to state: there is no compile-time link between areas, so a mismatch in what one
area writes and another reads surfaces at runtime, not at import time. The round-trip tests in
`tests/test_architecture.py` exist to catch that class of error early.

---

## 4. Constraints

Architectural rules the code is required to obey. The first four are machine-checked.

| # | Constraint | Enforced by |
|---|-----------|-------------|
| CN1 | Dependencies point inward. `domain` imports nothing from `persistence`, `services`, `api`. | `test_architecture.py` |
| CN2 | `domain` imports no web framework and performs no I/O. | `test_architecture.py` |
| CN3 | Only `SmartFMSystem` names a concrete repository class. | `test_architecture.py` |
| CN4 | No controller imports another controller. | `test_architecture.py` |
| CN5 | Entities never call repositories; controllers orchestrate. | Review (DD-04) |
| CN6 | One repository per aggregate root; cross-aggregate references are IDs. | Review (DD-01) |
| CN7 | Route handlers contain no business logic. | Review |
| CN8 | Blueprint registration and nav entries are append-only, in a fixed order. | Review; comments in `app.py` and `base.html` |
| CN9 | All input is validated at the presentation boundary via `Validator`. | Review |
| CN10 | Every expected failure is a `DomainError` subclass carrying an HTTP status. | Review |

CN1–CN4 being executable is the point. A constraint checked only in review is a constraint that
survives exactly as long as reviewer attention does.

---

## 5. Quality attributes addressed

| Attribute | Tactic | Where |
|-----------|--------|-------|
| **Modifiability** | Dependency Inversion at the storage seam | `Repository[T]` / `JsonRepository` |
| **Modifiability** | Strategy for payment mechanisms | `PaymentMethod` family |
| **Modifiability** | Single composition root — one place wiring changes | `SmartFMSystem` |
| **Testability** | Constructor injection; application factory; `SmartFMSystem.reset()` | 222 tests run against temporary stores |
| **Testability** | Pure domain — entities need no repository to exercise | `test_domain.py` runs with no I/O |
| **Modularity** | Vertical slices in separate files | One file per area per layer |
| **Usability** | Consistent validation messages naming the field | `Validator`, `DomainError.field` |
| **Integrity** | Guarded state transitions; entity-level invariants | `Order`, `Shipment`, `Invoice`, `VehicleAssignment` |
| **Integrity** | Atomic file writes (temp file + `os.replace`) | `JsonRepository._write_json` |
| **Security** | Salted PBKDF2 password hashing; role guards at route *and* entity | `core/security.py`, `roles_required`, `VehicleAssignment.approve` |

---

## 6. Known limitations

Stating these is worth more than concealing them, and they feed Area III (Lessons Learnt).

1. **Single-node, single-process.** `JsonRepository` holds records in memory and rewrites the whole
   file per change. Correct for A2's assumed load (50–100 orders per branch per day) and for a
   single Flask process; wrong for horizontal scaling, where two processes would overwrite each
   other. A database would be the answer, and the Repository abstraction is what makes that a
   contained change.
2. **No cross-aggregate transaction.** A workflow touching an order and an invoice saves two files.
   A crash between the two writes leaves them inconsistent. Individual file writes are atomic; the
   pair is not. Accepted at this scope, and the reason controllers save all affected aggregates
   within a single method rather than leaving it to callers.
3. **`Invoice.amount_paid_vnd` is derived data stored redundantly** and could in principle drift
   from the `Payment` records (DD-04). Asserted consistent by test, not by construction.
4. **In-memory id counters.** Correct because `SeedLoader` reports every loaded id to `IdGenerator`
   at boot, but it makes the generator's correctness depend on the loader running first.
5. **Authentication is coursework-grade.** No rate limiting, lockout, password rotation, or CSRF
   tokens on forms. Out of scope per the specification, but it should not be described as secure.
