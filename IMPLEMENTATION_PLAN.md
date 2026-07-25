# SmartFM — Assignment 3 Implementation Plan

**Project:** Smart Fleet Management System (SmartFM) for ABC-Trans Logistics
**Team:** Member A (lead/architect), Member B (intermediate), Member C (beginner)
**Stack decision:** Python 3.11+ · Flask + Jinja2 (server-rendered web app) · JSON file repositories · pytest
**Coding standard:** PEP 8 (enforced with `black` + `flake8`), Google Python docstring style
**Prepared by:** Technical Lead — planning artifact, not a spec. This document is the source of truth for *who builds what, in what order, and how it merges*.

---

## 0. How to read this document

This plan exists to **maximise parallel work while minimising merge pain and integration risk** for a three-person team with mixed skill levels. Its central design idea is simple:

> **Freeze the contracts first, then let three people build behind them.**

If the shared *interfaces* (entity shapes, the `Repository` abstraction, the service signatures, the DTO/serialization convention, and the Flask blueprint registration rule) are agreed and merged in the first few days, then Order, Assignment, Payment and Reporting can each be built in their **own package** with almost no shared-file editing. That is what makes the three workstreams genuinely independent rather than independent on paper.

Sections map to the deliverables you asked for:

1. High-level implementation roadmap → §4
2. Work Breakdown Structure (WBS) → §6 (full task table with all required per-task fields)
3. Responsibility matrix → §7
4. Timeline → §8
5. Parallel development strategy → §9
6. Integration strategy → §10

Supporting analysis (system understanding, components, dependencies, critical path, milestones, Git workflow) is in §1–§5 and §11–§12.

---

## 1. System understanding

SmartFM replaces ABC-Trans's disconnected, branch-specific, paper-based operations with one centralized OO system covering customers, vehicles, drivers, orders, shipments, invoicing, payments, tracking and reporting across ~20 branches. Assignment 2 produced a Responsibility-Driven Design of **26 candidate classes** arranged as normal classes, a thin control layer, and data-holder (struct-like) classes, with four design patterns already justified:

- **Singleton** — `SmartFMSystem` is the composition root / single entry point.
- **Controller (GRASP)** — one thin controller per cohesive use-case group.
- **Strategy** — `PaymentMethod` abstract with `CashPayment` / `CardPayment`.
- **Factory Method** — `PaymentController` is the single creation point for payment methods.

The A3 spec requires us to (a) refine/extend the A2 design into a detailed, implementation-ready design and **justify every change and non-change**, (b) reflect on the A2 design quality, (c) implement **at least four business areas fully**, with a simple (here: web) UI, input validation, and file-based persistence, and (d) demonstrate everything with scenario screenshots. Payments are simulated (a confirmation message, no real transaction).

**The four business areas we will implement** map one-to-one onto A2's four verification scenarios — this is deliberate: it keeps the implementation traceable to the design and maximises design-vs-implementation-consistency marks.

| # | Business area | Core use case | A2 controller | Key patterns exercised |
|---|---------------|---------------|---------------|------------------------|
| BA1 | **Order & Quotation** | Request quotation → place/confirm order → raise invoice | `OrderController` | Controller |
| BA2 | **Vehicle & Driver Assignment** | Find resources → create assignment → manager approval → create shipment (+ tracking) | `AssignmentController` | Controller |
| BA3 | **Payment & Invoicing** | Settle invoice → process cash/card payment → issue receipt | `PaymentController` | Strategy + Factory Method |
| BA4 | **Reporting & Statistics** | Compile shipment / resource / financial reports for a period | `ReportingController` | Controller + Information Expert |

A **foundation area (BA0)** — domain model, persistence, bootstrap, auth/session, UI shell, seed data — is not one of the four business areas but is the prerequisite for all of them. It is the critical path.

---

## 2. Major components

The detailed design layers the 26 classes (minus the discarded UI/DB classes, which now *become* real layers rather than being out of scope) into a clean layered architecture with an SOA flavour at the service boundary.

| ID | Component | Responsibility | Layer | Contains (representative classes) |
|----|-----------|----------------|-------|-----------------------------------|
| **C1** | Domain Model | Entities + behaviour, pure Python, zero framework/IO deps | Domain | Customer, Order, Quotation, Shipment, VehicleAssignment, Vehicle, Driver, Branch, Invoice, Payment, UserAccount |
| **C2** | Value Objects & Enums | Struct-like data-holders + typed enums | Domain | Address, Cargo, VehicleType, Schedule, TrackingUpdate, Receipt, Report; OrderStatus, PaymentStatus, Role, AssignmentStatus |
| **C3** | Payment Strategy family | Abstract method + concrete strategies | Domain | PaymentMethod (abstract), CashPayment, CardPayment |
| **C4** | Persistence (Repository) | Save/load aggregates as JSON; hide storage from domain | Infrastructure | `Repository[T]` (abstract), `JsonRepository`, `SeedLoader` |
| **C5** | Application Services / Controllers | Coordinate use-case workflows; keep logic out of entities | Application | SmartFMSystem (Singleton root), OrderController, AssignmentController, PaymentController, ReportingController |
| **C6** | Cross-cutting core | Validation, error types, ID generation, DTO/serialization, session/auth | Cross-cutting | Validator, DomainError hierarchy, IdGenerator, DTO mappers, SessionManager |
| **C7** | Web API / Routes | Translate HTTP ⇄ service calls; one Flask blueprint per area | Presentation | auth_routes, order_routes, assignment_routes, payment_routes, reporting_routes |
| **C8** | Web UI | Jinja2 templates + static CSS/JS; one folder per area | Presentation | base.html, per-area templates, main.css |
| **C9** | App composition & config | App factory, blueprint registration, run/deploy | Bootstrap | `create_app()`, config, `wsgi.py` |
| **C10** | Tests & fixtures | Unit + integration tests, demo seed fixtures | Quality | pytest suites, fixtures |

**Proposed package structure** (file-level ownership is what makes parallel work safe — note how each business area is a vertical slice across `services/`, `api/`, `web/templates/`):

```
smartfm/
  wsgi.py                      # entry point
  app.py                       # create_app() factory, blueprint registration   [A]
  config.py                                                                       [A]
  smartfm/
    domain/
      __init__.py
      entities/                # one file per entity                            [A defines base + core; B/C fill area entities]
        order.py  quotation.py  shipment.py  vehicle_assignment.py
        vehicle.py  driver.py  branch.py  invoice.py  payment.py
        customer.py  user_account.py
      value_objects.py         # Address, Cargo, VehicleType, Schedule, ...     [C]
      payment_method.py        # Strategy family                               [A]
      enums.py                                                                   [A]
    persistence/
      repository.py            # abstract Repository[T]                         [A]
      json_repository.py                                                         [A]
      seed_loader.py                                                            [A]
      data/*.json              # seed files                                     [C]
    services/
      smartfm_system.py        # Singleton composition root                     [A]
      order_controller.py                                                        [B]
      assignment_controller.py                                                   [B]
      payment_controller.py                                                      [A]
      reporting_controller.py                                                    [A]
    api/
      auth_routes.py                                                             [A]
      order_routes.py                                                            [B]
      assignment_routes.py                                                       [B]
      payment_routes.py                                                          [A]
      reporting_routes.py                                                        [A/C]
    web/
      templates/
        base.html  home.html  auth/                                             [C]
        order/  assignment/                                                      [B]
        payment/  reporting/                                                     [A/C]
      static/css/main.css                                                        [C]
    core/
      validation.py  errors.py  ids.py  dto.py  session.py                       [A]
  tests/                                                                          [all]
  pyproject.toml  requirements.txt  README.md                                    [A]
```

---

## 3. Dependencies between components

```
C1 Domain Model ----------+
C2 Value Objects/Enums ---+--> C5 Services --> C7 API --> C8 Web UI
C3 Payment Strategy ------+        ^              ^
C4 Persistence  -------------------+              |
C6 Cross-cutting --------------------------------+   (used by C5, C7, C8)
C9 App factory depends on C7 (registers all blueprints)
C10 Tests depend on whatever they test
```

Everything sits on top of **C1/C2/C3 (domain contracts)** and **C4 (repository contract)**. Nothing above the domain can be built safely until those contracts exist — but they only need to exist as **signatures/stubs**, not full implementations, for downstream work to start.

**Cross-area data hand-offs** (the dependencies *between the four business areas*, which the spec explicitly asks us to keep functional):

- BA1 Order **produces** `Invoice` → consumed by BA3 Payment.
- BA1 Order **produces** `Order` → consumed by BA2 Assignment, which produces `Shipment`.
- BA2 + BA3 + BA1 **produce** operational/financial data → consumed by BA4 Reporting.

These hand-offs are all mediated by **repositories** (Payment reads invoices from `InvoiceRepository`; Reporting reads shipments/payments from their repositories). No business area calls another area's *controller* directly. This is the key decoupling decision: areas communicate through **persisted domain state**, not through service-to-service calls, so each area stays fully functional as long as the shared repositories and seed data exist — satisfying the spec's "fully functional even when having dependency on other areas" requirement.

---

## 4. High-level implementation roadmap

Five phases, gated by milestones. Each phase ends with something runnable.

```
PHASE 0  Setup & Contracts        (repo, skeleton, frozen interfaces)          -> M0
   |
PHASE 1  Foundation (BA0)         (domain model, repos, bootstrap, auth,       -> M1
   |                               UI shell, seed data) -- CRITICAL PATH
   |
PHASE 2  Parallel vertical slices (BA1 || BA2 || BA3 || BA4 each end-to-end)   -> M2
   |
PHASE 3  Integration             (all areas in one running app, cross-area     -> M3
   |                               flows verified)
   |
PHASE 4  Hardening + Report      (validation, edge cases, screenshots,         -> M4/M5
                                   coding-standard pass; design/reflection doc)
```

**Roadmap narrative.** Phase 0 is short and done together — it produces the skeleton and, crucially, *freezes the shared contracts*. Phase 1 is the critical path: Member A builds the spine (domain base classes, repository, bootstrap, auth) while Member C builds the low-risk foundation pieces it needs (value objects, seed data, UI shell). By the end of Phase 1 the app runs, you can log in, and empty area pages render. Phase 2 is where parallelism pays off: each business area is a **vertical slice** (service → route → template) in its own package, so all three members build simultaneously with near-zero file overlap. Phase 3 wires the slices together and tests the cross-area hand-offs (order→invoice→payment; order→assignment→shipment; everything→reporting). Phase 4 hardens inputs and produces the demonstration evidence and the written report parts in parallel.

---

## 5. Critical path & milestones

**Critical path** (longest dependent chain — delays here delay everything):

```
Repo/skeleton (T0) -> Domain base + entity contracts (T1) -> Repository abstraction (T2)
-> SmartFMSystem bootstrap + DI wiring (T5) -> Auth/session (T7)
-> BA1 Order service (T20, produces Invoice+Order consumed downstream)
-> Integration of all blueprints (T30) -> Cross-area demo scenarios (T31)
-> Coding-standard + screenshots (T33/T34)
```

BA1 (Order) is on the critical path because its outputs feed both Payment and Assignment. Therefore **Order is scheduled first among the four areas**, and it is owned by the strongest business-logic developer available after A (Member B), with A pairing on the contract.

**Milestones:**

| Milestone | Definition of done | Gate |
|-----------|--------------------|------|
| **M0 — Contracts frozen** | Repo created, package skeleton merged, `Repository[T]`, entity base, service interfaces, DTO convention and blueprint-registration rule all merged to `main` as stubs; CI runs `black`/`flake8`/`pytest`. | No area work starts before M0. |
| **M1 — Foundation runs** | App boots via `create_app()`; login works against seeded `UserAccount`s; empty (stub) pages for all four areas render; JSON repos read/write; seed data loads. | Areas may now integrate against real infra. |
| **M2 — Four vertical slices** | Each of BA1–BA4 works end-to-end in isolation against real repositories, with input validation. | Feature-complete. |
| **M3 — Integrated build** | One app; cross-area flows verified (order→payment, order→assignment, all→reporting); no broken links. | Demo-ready. |
| **M4 — Hardened + evidenced** | Edge-case validation, error pages, coding-standard pass, all scenario screenshots captured. | Implementation submittable. |
| **M5 — Report complete** | Detailed design + change/non-change justification + A2 reflection + lessons + architecture-style write-up assembled, A2 attached as appendix. | Submission. |

---

## 6. Work Breakdown Structure (WBS)

Difficulty = implementation difficulty for the assigned member. **Merge complexity** = risk this task collides with others' work (Low = own new files; Med = touches a shared file with a clear seam; High = edits a hot shared file — gated through A).

### Phase 0 — Setup & Contracts (all members, pairing)

**T0 · Repository & project skeleton**
- Objective: Create GitHub repo, package structure, `requirements.txt`/`pyproject.toml`, `black`+`flake8`+`pytest` config, CI workflow, PR template, `README`, `.gitignore`, `CODEOWNERS`.
- Difficulty: Easy · Prereqs: none · Owner: A
- Files: `pyproject.toml`, `.github/workflows/ci.yml`, `README.md`, `CODEOWNERS`, empty package tree with `__init__.py`
- Classes: none · Deliverable: cloneable repo, green CI on empty tree · Merge complexity: Low (foundational, one author)

**T1 · Entity base & core entity contracts**
- Objective: Define `Entity` base (id, equality), the shared enums, and the *signatures* (constructor + public methods, docstrings, `NotImplementedError` bodies) of all normal entities so downstream code can import stable names.
- Difficulty: Medium · Prereqs: T0 · Owner: A
- Files: `domain/entities/*.py` (skeletons), `domain/enums.py`
- Classes: Order, Quotation, Shipment, VehicleAssignment, Vehicle, Driver, Branch, Invoice, Payment, Customer, UserAccount (contracts only)
- Deliverable: importable, type-hinted entity stubs; frozen public API · Merge complexity: High (hot file — frozen at M0, later edits gated through A)

**T2 · Repository abstraction contract**
- Objective: Define generic `Repository[T]` (add, get, list, update, delete, query) and the JSON-file conventions (one file per aggregate, id scheme).
- Difficulty: Medium · Prereqs: T0 · Owner: A
- Files: `persistence/repository.py`
- Classes: `Repository[T]` (abstract) · Deliverable: interface every service codes against · Merge complexity: Med (shared, but stable once frozen)

**T3 · Service interfaces + DTO/serialization convention**
- Objective: Freeze the public method signatures of the four controllers and the DTO/`to_dict()`/`from_dict()` convention used at the API boundary and for JSON persistence.
- Difficulty: Medium · Prereqs: T1 · Owner: A
- Files: `services/*.py` (skeletons), `core/dto.py`
- Classes: OrderController, AssignmentController, PaymentController, ReportingController (contracts) · Deliverable: signatures each area builds behind · Merge complexity: Med

### Phase 1 — Foundation / BA0 (critical path)

**T4 · JSON repository implementation + seed loader**
- Objective: Implement `JsonRepository` (atomic read/modify/write, id generation) and `SeedLoader` that hydrates domain objects from `data/*.json` at bootstrap.
- Difficulty: Medium · Prereqs: T2 · Owner: A
- Files: `persistence/json_repository.py`, `persistence/seed_loader.py`
- Classes: `JsonRepository`, `SeedLoader` · Deliverable: working persistence · Merge complexity: Low (own files)

**T5 · SmartFMSystem bootstrap + DI wiring**
- Objective: Implement the Singleton composition root: instantiate repositories and the four controllers, inject dependencies, expose accessors; anchor the bootstrap chain from A2 §6.
- Difficulty: Hard · Prereqs: T3, T4 · Owner: A
- Files: `services/smartfm_system.py`
- Classes: `SmartFMSystem` · Deliverable: single wired entry point · Merge complexity: Med (central, but single-author)

**T6 · Cross-cutting core (validation, errors, ids, session)**
- Objective: Reusable `Validator` helpers (non-blank, numeric, positive, enum-membership), `DomainError` hierarchy → HTTP mapping, `IdGenerator`, `SessionManager` (login state).
- Difficulty: Medium · Prereqs: T0 · Owner: A
- Files: `core/validation.py`, `core/errors.py`, `core/ids.py`, `core/session.py`
- Classes: Validator, DomainError+subclasses, IdGenerator, SessionManager · Deliverable: shared toolkit for all areas · Merge complexity: Low (own files, additive)

**T7 · App factory + auth routes + login/session**
- Objective: `create_app()`, blueprint registration mechanism (the rule each area follows), auth blueprint (login/logout), session guard decorator.
- Difficulty: Medium · Prereqs: T5, T6 · Owner: A
- Files: `app.py`, `api/auth_routes.py`, `config.py`, `wsgi.py`
- Classes: (functions) `create_app`, `login_required` · Deliverable: runnable app with login · Merge complexity: Med (`app.py` is shared — registration is append-only per area to avoid collisions)

**T8 · Value objects & enums implementation**
- Objective: Implement the struct-like data-holders with light validation in constructors.
- Difficulty: Easy · Prereqs: T1 · Owner: C (guided by A)
- Files: `domain/value_objects.py`
- Classes: Address, Cargo, VehicleType, Schedule, TrackingUpdate, Receipt, Report
- Deliverable: value types used by every area · Merge complexity: Low (single new file, one author)

**T9 · Seed data files**
- Objective: Author realistic `data/*.json` for branches, vehicles (+types), drivers, user accounts (roles), and a couple of sample customers — enough to demo all four scenarios.
- Difficulty: Easy · Prereqs: T2 (schema) · Owner: C
- Files: `persistence/data/branches.json`, `vehicles.json`, `drivers.json`, `users.json`, `customers.json`
- Classes: none (data) · Deliverable: demo dataset · Merge complexity: Low

**T10 · UI shell: base template, nav, home, login page, CSS**
- Objective: `base.html` layout with nav + flash messages, home/dashboard, login page, shared `main.css`; the template blocks each area extends.
- Difficulty: Easy · Prereqs: T7 · Owner: C (guided by A)
- Files: `web/templates/base.html`, `home.html`, `auth/login.html`, `web/static/css/main.css`
- Classes: none · Deliverable: consistent UI skin for all areas · Merge complexity: Low (own files)

### Phase 2 — Business areas (parallel vertical slices)

**T20 · BA1 Order & Quotation — service**
- Objective: Implement quotation cost calculation (from cargo + vehicle type), place/confirm order, raise invoice; enforce order-status transitions.
- Difficulty: Medium · Prereqs: M1 · Owner: B (A pairs on contract)
- Files: `services/order_controller.py`, `domain/entities/order.py`, `quotation.py`, `invoice.py`
- Classes: OrderController, Order, Quotation, Invoice · Deliverable: order use case in code + unit tests · Merge complexity: Med (fills entity stubs A froze — coordinate via PR)

**T21 · BA1 Order — routes + templates**
- Objective: Quotation form, order form (with validation), order confirmation + list pages.
- Difficulty: Medium · Prereqs: T20 · Owner: B
- Files: `api/order_routes.py`, `web/templates/order/*.html`
- Classes: (blueprint) · Deliverable: end-to-end Order slice · Merge complexity: Low (own files + append registration)

**T22 · BA2 Assignment & Shipment — service**
- Objective: Find available vehicle+driver at a branch, create `VehicleAssignment`, manager-approval step, create `Shipment` (+ `Schedule`), append `TrackingUpdate`s.
- Difficulty: Hard · Prereqs: M1, needs Order output · Owner: B (A pairs on approval/state logic)
- Files: `services/assignment_controller.py`, `domain/entities/vehicle_assignment.py`, `shipment.py`, `vehicle.py`, `driver.py`, `branch.py`
- Classes: AssignmentController, VehicleAssignment, Shipment, Vehicle, Driver, Branch · Deliverable: assignment use case + tests · Merge complexity: Med

**T23 · BA2 Assignment — routes + templates**
- Objective: Resource-search page, assignment form, approval action, shipment status/tracking view.
- Difficulty: Medium · Prereqs: T22 · Owner: B
- Files: `api/assignment_routes.py`, `web/templates/assignment/*.html`
- Classes: (blueprint) · Deliverable: end-to-end Assignment slice · Merge complexity: Low

**T24 · BA3 Payment & Invoicing — service (Strategy + Factory)**
- Objective: Read outstanding invoice balance, create `Payment`, `PaymentController` **factory** selects concrete `PaymentMethod`; strategy processes (simulated); issue `Receipt`; support partial payment; update invoice status.
- Difficulty: Hard · Prereqs: M1, needs Invoice from BA1 · Owner: A
- Files: `services/payment_controller.py`, `domain/payment_method.py`, `domain/entities/payment.py`
- Classes: PaymentController, PaymentMethod, CashPayment, CardPayment, Payment, Receipt · Deliverable: payment use case showcasing both patterns + tests · Merge complexity: Low (mostly own files)

**T25 · BA3 Payment — routes + templates**
- Objective: Invoice list, pay-invoice form (method choice, validation), receipt page, simulated-payment confirmation message.
- Difficulty: Medium · Prereqs: T24 · Owner: A (can hand template polish to C)
- Files: `api/payment_routes.py`, `web/templates/payment/*.html`
- Classes: (blueprint) · Deliverable: end-to-end Payment slice · Merge complexity: Low

**T26 · BA4 Reporting & Statistics — service**
- Objective: Aggregate shipment activity, resource-utilisation and financial figures over a chosen period; produce a `Report`.
- Difficulty: Medium · Prereqs: M1, reads other areas' repos · Owner: A
- Files: `services/reporting_controller.py`, `domain/entities/report.py` usage
- Classes: ReportingController, Report · Deliverable: reporting use case + tests · Merge complexity: Low

**T27 · BA4 Reporting — routes + templates (read-only)**
- Objective: Period-selection form and report display (tables/summary). Low-risk read-only UI.
- Difficulty: Easy · Prereqs: T26 · Owner: C (guided by A)
- Files: `api/reporting_routes.py`, `web/templates/reporting/*.html`
- Classes: (blueprint) · Deliverable: end-to-end Reporting slice · Merge complexity: Low

### Phase 3 — Integration

**T30 · Blueprint integration + navigation wiring**
- Objective: Confirm all blueprints register cleanly in `app.py`; unified nav; resolve any contract drift; smoke-test every route.
- Difficulty: Medium · Prereqs: T21,T23,T25,T27 · Owner: A
- Files: `app.py`, `base.html` (nav), integration tests
- Classes: none · Deliverable: single coherent app · Merge complexity: **High** (the one true merge point — done by A on an integration branch)

**T31 · Cross-area scenario tests**
- Objective: Automated + manual walk-throughs of the four scenarios end-to-end, verifying hand-offs (order→invoice→payment; order→assignment→shipment; all→reporting).
- Difficulty: Medium · Prereqs: T30 · Owner: A + B
- Files: `tests/test_scenarios.py`
- Classes: none · Deliverable: passing scenario suite · Merge complexity: Low

### Phase 4 — Hardening & evidence

**T32 · Input validation hardening + error pages**
- Objective: Every form validates (non-blank, correct type/range, enum membership) with friendly messages; 404/500 pages; "change of mind" edit/delete flows for the rubric.
- Difficulty: Medium · Prereqs: T31 · Owner: C (mechanical, guided) + B
- Files: templates, `core/validation.py`, route handlers
- Classes: Validator (extend) · Deliverable: robust inputs · Merge complexity: Med (touches many templates — split by area to avoid collisions)

**T33 · Coding-standard pass + docstrings + README/deployment**
- Objective: `black`/`flake8` clean; docstrings on public methods; README states platform/IDE, install and run steps (rubric requires this).
- Difficulty: Easy · Prereqs: T31 · Owner: A
- Files: all, `README.md` · Classes: none · Deliverable: standard-compliant codebase · Merge complexity: Med (formatting-only diffs — run once, near end)

**T34 · Demonstration evidence (screenshots/video)**
- Objective: For each of the 4 scenarios capture: empty UI → valid input → invalid-input validation → change/delete → success; plus compilation/run evidence and exit/test screens.
- Difficulty: Easy · Prereqs: T32 · Owner: C + B
- Files: `/evidence/*` · Classes: none · Deliverable: rubric screenshot set · Merge complexity: Low

### Report deliverables (parallel with Phase 4)

**T40 · Detailed design + change/non-change justification** — Owner: A (lead), all contribute · Difficulty: Medium · Deliverable: final class diagram + class/responsibility/dynamic change log with headings (30 pts).
**T41 · A2 design-quality discussion + lessons learnt** — Owner: B · Difficulty: Medium · Deliverable: good/missing/flawed/ambiguity analysis (20 pts) + lessons (10 pts).
**T42 · Architecture-style write-up** — Owner: A · Difficulty: Medium · Deliverable: layered + service-oriented style, components/connectors/constraints (10 pts).
**T43 · Cover sheet + contribution/collaboration document** — Owner: C · Difficulty: Easy · Deliverable: signed forms, meeting minutes, time log (avoids up-to-15-pt penalties).

---

## 7. Responsibility matrix

**RACI** — R = responsible (does the work), A = accountable (owns the outcome), C = consulted, I = informed. Member A is accountable for all architecture/integration by design.

| Work item | Member A (architect) | Member B (intermediate) | Member C (beginner) |
|-----------|:---:|:---:|:---:|
| T0 Repo & skeleton | **R/A** | C | C |
| T1 Entity contracts | **R/A** | C | I |
| T2 Repository contract | **R/A** | C | I |
| T3 Service/DTO contracts | **R/A** | C | I |
| T4 JSON repo + seed loader | **R/A** | I | I |
| T5 SmartFMSystem bootstrap | **R/A** | C | I |
| T6 Cross-cutting core | **R/A** | C | C |
| T7 App factory + auth | **R/A** | I | I |
| T8 Value objects | A/C | I | **R** |
| T9 Seed data | C | I | **R** |
| T10 UI shell + CSS | A/C | I | **R** |
| T20–T21 BA1 Order | C/A | **R/A** | I |
| T22–T23 BA2 Assignment | C (pair) | **R/A** | I |
| T24–T25 BA3 Payment | **R/A** | I | C (templates) |
| T26 BA4 Reporting service | **R/A** | I | C |
| T27 BA4 Reporting UI | A (guide) | I | **R** |
| T30 Integration | **R/A** | C | I |
| T31 Scenario tests | **R/A** | R | C |
| T32 Validation hardening | A (guide) | R | **R** |
| T33 Coding-standard pass | **R/A** | C | C |
| T34 Screenshots/evidence | I | R | **R** |
| T40 Detailed design doc | **R/A** | C | C |
| T41 A2 reflection + lessons | C | **R** | C |
| T42 Architecture style | **R/A** | C | I |
| T43 Cover/contribution forms | I | C | **R** |

**Load summary.** A owns the spine (foundation + Payment + Reporting logic + all integration + design doc) — the highest-skill, highest-risk work. B owns the two richest operational use cases (Order, Assignment) plus the reflection write-up — substantial business logic with A pairing on contracts. C owns everything well-defined and low-decision (value objects, seed data, UI shell, Reporting UI, validation grunt-work, evidence capture, forms) — real, visible contribution with no architectural risk.

---

## 8. Timeline

Assumes a ~4-week window (adjust to your Canvas dates; the *sequence* matters more than absolute dates). Work is expressed in dependency order, not calendar-locked.

| Week | Phase | Member A | Member B | Member C | Milestone |
|------|-------|----------|----------|----------|-----------|
| **1 (first half)** | 0 | T0 skeleton, T1 entity contracts, T2 repo contract, T3 service/DTO contracts | Review contracts; draft Order logic on paper; write Order unit-test stubs | Review; start T9 seed data; sketch UI shell | **M0** contracts frozen |
| **1 (second half)** | 1 | T4 JSON repo, T5 bootstrap, T6 core, T7 app+auth | Begin T20 Order service against stubs | T8 value objects, finish T9 seed, T10 UI shell | — |
| **2** | 1→2 | Finish foundation; start T24 Payment | T20→T21 Order slice complete; start T22 Assignment | Finish T8/T10; start T27 Reporting UI (with A's stub) | **M1** foundation runs |
| **3** | 2 | T24→T25 Payment slice; T26 Reporting service | T22→T23 Assignment slice complete | T27 Reporting UI; help T32 validation | **M2** four slices done |
| **4 (first half)** | 3 | T30 integration, T31 scenarios | T31 scenarios; T41 reflection | T32 validation, T34 screenshots | **M3** integrated build |
| **4 (second half)** | 4/5 | T33 standard pass, T40 design doc, T42 architecture style | T41 lessons; help T34 | T34 evidence, T43 forms | **M4/M5** submit |

**Buffer.** The spec's built-in 5-day no-penalty extension is your slack — treat the earlier "normal" deadline as the target and hold the extension for hardening/evidence, not for finishing features.

---

## 9. Parallel development strategy

**Why the three workstreams are genuinely independent** — five structural reasons:

1. **Contracts before code (M0 gate).** All shared interfaces — entity signatures, `Repository[T]`, controller signatures, DTO convention, blueprint-registration rule — are frozen and merged before any area work begins. Everyone codes against stable names, so no one waits on anyone else's *implementation*.

2. **Vertical slices in separate packages.** Each business area is a full slice (service + route file + template folder) living in its **own files**: `services/order_controller.py`, `api/order_routes.py`, `web/templates/order/`. Two members almost never open the same file, which is the root cause of merge conflicts.

3. **Areas communicate through persisted state, not calls.** Payment reads invoices from `InvoiceRepository`; Reporting reads shipments/payments from repositories. No area imports another area's controller. This severs compile-time coupling between the four workstreams — each runs against seed data even if the others are unfinished.

4. **Append-only shared seams.** The two unavoidably shared files — `app.py` (blueprint registration) and `base.html` (nav) — are edited *append-only*, one line per area, in a fixed alphabetical order agreed at M0. Append-only edits to different regions rarely conflict, and when they do the resolution is trivial.

5. **Skill-matched, decision-isolated tasks.** C's tasks (value objects, seed, UI shell, read-only reporting UI, validation, evidence) require **no architectural decisions** — they consume A's frozen contracts. B's tasks are self-contained business logic with A pairing only at the contract boundary. A owns everything that requires a cross-cutting decision. So the *decisions* are centralized (in A) even though the *coding* is distributed.

**Parallelism guardrails:**
- No area work merges before **M0**. No cross-area integration before **M1**.
- Any change to a shared-kernel file (`domain/entities/*` public API, `repository.py`, `core/*`, `app.py`, `base.html`) requires A's review via `CODEOWNERS`.
- If an area needs a new shared capability, it is requested from A rather than added locally — prevents divergent copies.

---

## 10. Integration strategy

**Named integration points** (each has one owner and one agreed contract):

| # | Integration point | Contract | Owner | When |
|---|-------------------|----------|-------|------|
| IP1 | Domain ⇄ Persistence | `Repository[T]` + `to_dict()/from_dict()` | A | M0/M1 |
| IP2 | Services ⇄ Domain | entity public APIs + composition via `SmartFMSystem` | A | M0/M1 |
| IP3 | API ⇄ Services | controller method signatures + DTO shapes | A | M0 |
| IP4 | Web ⇄ API | Jinja2 template context contract (named vars per page) | area owners | M2 |
| IP5 | Auth/session ⇄ all routes | `login_required` decorator + `SessionManager` | A | M1 |
| IP6 | App factory ⇄ blueprints | blueprint registration rule in `app.py` | A | M1 |
| IP7 | Cross-area data hand-offs | shared repositories + seed schema (order→invoice→payment; order→assignment→shipment; all→reporting) | A | M2/M3 |
| IP8 | Seed schema ⇄ everything | `data/*.json` field contract | A + C | M1 |

**Integration mechanics:**
- **Continuous integration from day one.** `main` always runs. CI (`black --check`, `flake8`, `pytest`) must pass before merge; a broken `main` blocks the whole team, so it is never allowed.
- **Integration owner.** A performs T30 on a dedicated `integration` branch, pulling each area's completed slice, resolving the append-only seams, and running the scenario suite before merging to `main`.
- **Contract-drift protocol.** If an area discovers the frozen contract is wrong/insufficient, it does **not** patch locally — it raises a PR against the shared kernel, A reviews, and the change is announced so all areas update together. Every such change is logged for the A3 "design changes" section (this doubles as marks: the rubric awards points precisely for justified changes).
- **Definition of "integrated" (M3):** one `flask run` serves login + all four areas; the four scenario walk-throughs pass; no route 500s; nav links all resolve.

---

## 11. Git workflow (recommended)

**Feature-branch workflow with a protected trunk** — the right weight for a 3-person, ~4-week project (GitFlow's release/hotfix branches are overkill here; pure trunk commits are too risky with a beginner on the team).

- **Host:** GitHub (private repo). Branch `main` is protected: no direct pushes, PR + 1 approval + green CI required.
- **Branch naming:** `feature/<area>-<task>` (e.g., `feature/order-service`, `feature/payment-strategy`), `fix/<desc>`, `chore/<desc>`, plus one long-lived `integration` branch used only by A at M3.
- **Small, short-lived branches.** One task ≈ one branch ≈ one PR. Merge within a day or two to avoid drift from `main`.
- **`CODEOWNERS`** guards the shared kernel — `/smartfm/domain/entities/`, `/smartfm/persistence/repository.py`, `/smartfm/core/`, `/smartfm/services/smartfm_system.py`, `app.py` — so any edit there requires A's review. Area files are owned by their area developer.
- **Reviews:** A reviews every PR for architectural consistency; a second peer reviews for a fresh pair of eyes (also generates the "group review" evidence the contribution document needs). C's PRs are always paired with A.
- **Commits:** Conventional Commits (`feat:`, `fix:`, `refactor:`, `docs:`, `test:`, `chore:`) — clean history doubles as a contribution-evidence trail for the rubric.
- **CI gate:** `.github/workflows/ci.yml` runs `black --check`, `flake8`, `pytest` on every PR. Red CI cannot merge.
- **Cadence:** rebase feature branches on `main` daily; never let a branch live longer than a task; merge via **squash** to keep `main` history one-commit-per-task and readable.
- **Tags:** tag `m1-foundation`, `m2-slices`, `m3-integrated`, `submission` so you can always recover a known-good state.

**Why this maximises marks and minimises pain:** protected trunk + CI stops the beginner from ever breaking the build; `CODEOWNERS` keeps architectural decisions centralized in A without blocking area work; squash-merge + conventional commits produce exactly the clean, attributable history the contribution/collaboration document rewards.

---

## 12. Sequencing — what to build first (and why)

**Do first, in this order — this is the critical path, so start immediately and protect it:**

1. **T0 skeleton** — nothing exists without it.
2. **T1 entity contracts + T2 repository contract + T3 service/DTO contracts** — *the single most important step*. Freezing these at M0 is what unlocks all parallel work. Spend real care here; a wrong contract frozen early is the most expensive mistake in this plan.
3. **T4 JSON repo + T5 bootstrap + T6 core + T7 app/auth** — foundation the four areas stand on. Until M1, the areas can only code against stubs.
4. In parallel with 3: **T8 value objects, T9 seed data, T10 UI shell** (Member C) — low-risk, unblock the UI and demo data early.

**Then, among the four areas, build in this order of priority:**

5. **BA1 Order first** — it is on the critical path (its `Invoice` feeds Payment, its `Order`/`Shipment` feed Assignment). Delaying Order stalls two other areas.
6. **BA2 Assignment and BA3 Payment in parallel** — both depend only on BA1's persisted outputs, not on each other, so they run concurrently (B on Assignment, A on Payment).
7. **BA4 Reporting last among features** — it reads all other areas' data, so it is most useful once they produce real records (though it can be built against seed data earlier).

**Defer to the end (but don't forget — they carry marks/penalties):** T33 coding-standard pass (one late formatting sweep), T34 screenshots (needs finished UI), T43 cover/contribution forms.

**One-line rule for the team:** *contracts → foundation → Order → (Assignment || Payment) → Reporting → integrate → harden → evidence.*

---

## 13. Risks & mitigations

| Risk | Impact | Mitigation |
|------|--------|-----------|
| Wrong contract frozen at M0 | High — ripples to all areas | Invest in T1–T3 review; treat contract changes as first-class, logged design changes (also earns rubric marks). |
| Beginner (C) blocked or breaks build | Medium | Decision-free tasks, always paired PRs, protected trunk + CI. |
| `app.py` / `base.html` merge conflicts | Low–Med | Append-only edits in fixed order; A owns integration. |
| Order slips → Payment/Assignment stall | High | Order scheduled first, owned by B with A pairing; strict M1 gate. |
| Scope creep beyond 4 areas | Medium | Freeze at exactly four business areas; tracking is folded into Assignment, not a 5th area. |
| Payment patterns done superficially | Medium (marks) | A owns Payment; Strategy + Factory implemented explicitly and documented for the report. |
| Evidence gathered too late | Medium (marks) | T34 scheduled in Phase 4 with the 5-day extension reserved for it. |

---

*End of plan. Next step on request: I can scaffold the repository (T0) — package tree, `pyproject.toml`, CI config, `CODEOWNERS`, PR template, and the frozen contract stubs (T1–T3) — so the team can clone and start against real interfaces.*
