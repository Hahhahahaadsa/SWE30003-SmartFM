# SmartFM — Project Status & Session Handoff

**Read this first if you are joining the project cold** (new team member, or a new AI chat session
with no prior context). It states what the project is, exactly what exists, exactly what does not,
and what to do next.

**Last updated:** after BA3 Payment and BA4 Reporting were implemented (Member A's tasks T24–T26).
**Repository:** <https://github.com/Hahhahahaadsa/SWE30003-SmartFM>

---

## 1. What this project is

**SmartFM** — a centralised fleet and shipment management system for **ABC-Trans Logistics**,
a Vietnamese logistics company with ~20 branches currently running on disconnected, branch-specific,
paper-based processes.

This is **SWE30003 Software Architectures and Design, Assignment 3** (group of three, worth 15% of
the unit, marked out of 120 points). It builds directly on the Assignment 2 high-level
Responsibility-Driven Design.

### The assignment has two halves

1. **Implement** at least four business areas fully, with a UI, input validation, and file-based
   persistence. Payments are *simulated* — the specification explicitly says a confirmation message
   is sufficient.
2. **Report** on the detailed design and reflect on the Assignment 2 design, justifying every
   change **and non-change**.

### Source documents (in the repository root)

| File | What it is |
|------|-----------|
| `Assignment2_Final_Report.pdf` | The baseline design. 26 candidate classes, no attributes or methods, no UI, no persistence. **Must be attached to the submission as an appendix.** |
| `Assignment 3 - Design Implementation-2025-S2-1.pdf` | The specification. |
| `Assignment 3 Marksheet-2025-S2.doc` | The marking sheet — read this before writing anything. |
| `IMPLEMENTATION_PLAN.md` | Team build plan (WBS, task ids T0–T43, ownership, integration strategy). |
| `PartI_Design_Analysis_and_Plan.md` | Report plan for Part I, classifying every A2→A3 delta. |
| `Lecture Slide and Syllasbus/` | Course lectures — the vocabulary the report should use. |

### Mark allocation (120 points total)

| Area | Points | Status |
|------|-------:|--------|
| **I** — Detailed design + justification of changes/non-changes | 30 | Material ready, not written |
| **II** — Discussion of A2 design quality (good / missing / flawed / interpretation) | 20 | Notes accumulating |
| **III** — Lessons learnt | 10 | Notes accumulating |
| **IV** — Architecture style(s) | 10 | Drafted in `docs/ARCHITECTURE.md` |
| **V** — Source code quality + coding standard | 20 | On track |
| **VI** — Compilation and execution evidence | 30 | **Not started** |

**Penalties (not marks):** cover sheet unsigned (−5), contribution document missing (−10), and
**Assignment 2 not attached (−60, i.e. zero for Parts I, II and III)**. The last one is the single
biggest risk in the whole submission.

### The four business areas

These map one-to-one onto Assignment 2's four verification scenarios, which keeps the implementation
traceable to the design.

| # | Area | Use case | Controller | Owner |
|---|------|----------|-----------|-------|
| BA1 | Order & Quotation | Quote → place order → confirm → raise invoice | `OrderController` | Member B |
| BA2 | Vehicle & Driver Assignment | Find resources → assign → approve → shipment + tracking | `AssignmentController` | Member B |
| BA3 | Payment & Invoicing | Settle invoice → cash/card → receipt | `PaymentController` | Member A |
| BA4 | Reporting & Statistics | Shipment / resource / financial reports | `ReportingController` | Member A (service), C (UI) |

### Team

| Member | ID | Owns |
|--------|----|------|
| **A** — Hoang Huu Hoan | 105732188 | Architecture, foundation, BA3, BA4 service, integration, Parts I & IV |
| **B** — Nguyen Van Tuan Kiet | 104772099 | BA1, BA2, Parts II & III |
| **C** — Giap Hoang Gia Khanh | 104989475 | Seed data, UI, BA4 UI, validation, **demonstration evidence**, forms |

---

## 2. Current state — precisely

### Verified facts (re-check with the commands in §6)

- **288 tests pass**, `black --check` clean, `flake8` clean
- **2 of the 4 business areas are complete end to end**: BA3 Payment, BA4 Reporting
- **19 controller methods remain stubs** — all of them in BA1 Order (9) and BA2 Assignment (10)
- **3 of 6 blueprints registered** (`auth_routes`, `main_routes`, `payment_routes`)
- **8 templates exist** — the shell plus BA3's four screens

### DONE — Milestone M0 (contracts frozen)

Everything the four business areas code against is stable and merged.

| Component | File(s) | State |
|-----------|---------|-------|
| Entity base | `domain/entity.py` | Complete — identity semantics + serialization contract |
| Enumerations (10) | `domain/enums.py` | Complete — `Role`, `OrderStatus`, `InvoiceStatus`, `PaymentStatus`, `PaymentMethodType`, `AssignmentStatus`, `ShipmentStatus`, `VehicleStatus`, `DriverStatus`, `ReportType` |
| Value objects (7) | `domain/value_objects.py` | Complete — frozen dataclasses: `Address`, `Cargo`, `VehicleType`, `Schedule`, `TrackingUpdate`, `Receipt`, `Report`, plus `VEHICLE_TYPE_CATALOGUE` and `select_vehicle_type()` |
| Aggregates (11) | `domain/entities/*.py` | Complete — `Customer`, `UserAccount`, `Branch`, `Vehicle`, `Driver`, `Quotation`, `Order`, `Invoice`, `Payment`, `VehicleAssignment`, `Shipment`, all with guarded state transitions |
| Payment Strategy | `domain/payment_method.py` | Complete — `PaymentMethod` (abstract), `CashPayment`, `CardPayment`, `PaymentResult` |
| Repository contract | `persistence/repository.py` | Complete — `Repository[T]` abstract |
| Controller contracts | `services/*_controller.py` | **Signatures + docstrings frozen; bodies are stubs** |

### DONE — Milestone M1 (foundation runs)

| Component | File(s) | State |
|-----------|---------|-------|
| JSON persistence | `persistence/json_repository.py` | Complete — atomic writes, thread lock, id continuity across restart |
| Seed loading | `persistence/seed_loader.py` | Complete — copies committed seed into git-ignored `instance/data/` |
| Seed dataset | `persistence/data/*.json` | 3 branches, 7 users, 8 vehicles, 7 drivers, 3 customers, 3 orders, 3 quotations, 3 invoices, 2 payments, 1 assignment, 1 shipment |
| Composition root | `services/smartfm_system.py` | Complete — Singleton, builds 11 repositories, injects 4 controllers, authenticates |
| Cross-cutting core | `core/*.py` | Complete — `errors`, `validation`, `ids`, `security`, `serialization`, `session` |
| App factory | `app.py`, `config.py`, `wsgi.py` | Complete — blueprint registration, global error handlers, CLI commands |
| Auth | `api/auth_routes.py`, `core/session.py` | Complete — login/logout, `login_required`, `roles_required` |
| UI shell | `web/templates/`, `web/static/css/main.css` | Baseline — works, needs Member C's polish |
| Tests | `tests/*.py` | 222 tests, including `test_architecture.py` which enforces layering by parsing imports |
| CI | `.github/workflows/ci.yml` | Runs `black --check`, `flake8`, `pytest` on every push and PR |

### DONE — BA3 Payment & Invoicing (T24, T25)

| Component | File | State |
|-----------|------|-------|
| `PaymentController` | `services/payment_controller.py` | Complete — Factory Method for strategy creation, partial payment, receipt issuing |
| Payment routes | `api/payment_routes.py` | Complete — invoice list, detail, pay form, receipt |
| Payment templates | `web/templates/payment/` | Complete — 4 screens with empty states and error highlighting |
| Tests | `tests/test_payment.py` | 37 tests |

Key behaviour: the amount is checked against the invoice balance **before** the strategy runs
(`Invoice.ensure_can_accept`, DD-15), so a refused payment never produces a receipt.

### DONE — BA4 Reporting & Statistics service (T26)

| Component | File | State |
|-----------|------|-------|
| `ReportingController` | `services/reporting_controller.py` | Complete — shipment, resource-utilisation and financial reports, plus the dashboard summary |
| Dashboard wiring | `api/main_routes.py`, `web/templates/home.html` | Live figures, branch-scoped to the signed-in user |
| Tests | `tests/test_reporting.py` | 29 tests |

**The reporting UI (T27) is still to build** — the service returns `Report` objects that nothing
renders yet except the dashboard tiles.

### Task board

> **Caveat.** The rest of this document still describes the state at the end of M1 and has not been
> re-swept since. Where it and this table disagree, this table is right. A full refresh belongs
> with T40, when the same material is rewritten for Part I of the report.

**Implementation is complete; what remains is evidence and the report.**

| Task | What | Files | Owner | State |
|------|------|-------|-------|-------|
| **T20** | `OrderController` | `services/order_controller.py` | B | Done |
| **T21** | Order routes + templates | `api/order_routes.py`, `web/templates/order/` | B | Done |
| **T22** | `AssignmentController` | `services/assignment_controller.py` | B | Done |
| **T23** | Assignment routes + templates | `api/assignment_routes.py`, `web/templates/assignment/` | B | Done |
| **T27** | Reporting routes + templates | `api/reporting_routes.py`, `web/templates/reporting/` | C | Done |
| **T30** | Integration — all blueprints registered, nav unified | `app.py`, `base.html`, `home.html` | A | Done |
| **T31** | Cross-area scenario tests | `tests/test_scenarios.py` | A + B | Done — 22 scenario tests at controller and web level; found and fixed the missing approval route guard (DD-18) |
| **T32** | Validation hardening, error pages | templates, routes | C + B | **Next.** See "Known gaps" below for the two defects T31 surfaced |
| **T33** | Coding-standard pass, README final | all | A | Done — `black` and `flake8` clean, docstring rule stated in the README, README status refreshed |
| **T34** | **Demonstration evidence (30 pts)** | `evidence/` | C + B | Blocked on T32 |
| **T40** | Part I — detailed design + justification (30 pts) | report | A | Material in `DECISIONS.md`; prose outstanding |
| **T41** | Parts II & III — A2 quality + lessons (30 pts) | report | B | Ongoing |
| **T42** | Part IV — architecture style (10 pts) | report | A | `docs/ARCHITECTURE.md` drafted |
| **T43** | Cover sheet + contribution document | forms | C | Outstanding |

### Known gaps — found by T31, left for T32

Neither is a correctness bug in the domain; both will show up in the T34 demonstration if left.

1. **A report period that ends today excludes today's work.** `<input type="date">` submits a bare
   date, `Validator.iso_datetime` widens it to midnight, and `ReportingController._within` is
   inclusive of that midnight — so an invoice raised at 14:00 today falls outside a period ending
   today. Selecting today→today is rejected outright, since the period must be non-empty. Fix by
   widening the end bound to the end of its day in `reporting_routes.index`. Owner C + A.
2. **A confirmed order stays in "awaiting assignment" after an assignment is proposed.**
   `list_confirmed_unassigned` filters on order status, which only advances on *approval*, so the
   order appears in both queue sections at once and a second assignment can be proposed against it
   with a different vehicle. Filter out orders that already have a pending assignment. Owner B.

### Deliberately NOT done, and why

- **No `PricingStrategy` class.** One pricing rule exists; a Strategy with a single implementation
  is speculative generality. Reported as a justified non-change (DD-03).
- **No State pattern.** A2 deferred it as premature; upheld. Guarded transition tables give the
  safety without eleven classes (DD-09).
- **No Observer for tracking.** A2 deferred it; upheld.
- **No `Person` superclass.** A2 discarded it; implementation confirmed the judgement.
- **No real payment processing.** The specification says a message suffices.

---

## 3. Design decisions already made — do not re-litigate

Full rationale with alternatives in [`DECISIONS.md`](DECISIONS.md). The five that change how you
write code:

| ID | Decision | Consequence |
|----|----------|-------------|
| **DD-01** | Aggregate roots with **ID references**, not object graphs | `Branch` does **not** hold its vehicles. Use `vehicles.find(lambda v: v.branch_id == ...)`. |
| **DD-02** | Entities serialize themselves; repositories own the storage format | Every entity has `to_dict()`/`from_dict()`. The domain never imports `json`. |
| **DD-03** | Pricing stays on `Quotation` | Never compute cost in a controller. |
| **DD-04** | `Invoice` owns its balance; **entities never call repositories** | Controllers load, mutate, and save. |
| **DD-06** | A/B seam is **entities vs controllers**, not stubs-vs-bodies | Member A owns all of `domain/`; Member B owns the controllers. |

### Four rules the build enforces

1. Entities never call repositories — controllers orchestrate.
2. No controller imports another controller — areas exchange data through repositories.
3. No business logic in a route handler.
4. Contract change → log it in `DECISIONS.md` and tag Member A.

Rules 2 and parts of 1 are machine-checked: `python -m pytest tests/test_architecture.py`.

---

## 4. Architecture in one screen

```
api/ + web/     Presentation   Flask blueprints, Jinja templates
      |
      v
services/       Application    SmartFMSystem (Singleton root) + 4 controllers
      |
      v
domain/         Domain         entities, value objects, enums, Strategy
      ^                        <-- depends on NOTHING
      |
persistence/    Infrastructure Repository[T] <|-- JsonRepository

core/           cross-cutting, used by all, depends on none
```

**Styles:** Layered (primary) + Repository (at the domain/infrastructure seam). SOA was considered
and **rejected as a claim** — there is no network boundary or independent deployment; see
`ARCHITECTURE.md` §1.3.

**The load-bearing connector:** the four areas communicate through *persisted state*, not calls.
That is what lets BA3 be built and demonstrated while BA1 is unfinished, and it satisfies the
specification's "fully functional, even when having dependency on other areas".

---

## 5. Document map

| Document | Purpose | Feeds |
|----------|---------|-------|
| `docs/PROJECT_STATUS.md` | **This file** — cold-start context | — |
| `docs/DECISIONS.md` | 11 decisions + 3 open, with alternatives and rationale | Part I §I.2–I.4, Part III |
| `docs/ARCHITECTURE.md` | Components, connectors, constraints, quality attributes, limitations | Part IV |
| `docs/NEXT_STEPS.md` | Task hand-off with code examples and a day-by-day plan | Team execution |
| `docs/diagrams/D1a_*.puml` | Domain class diagram — attributes, methods, visibility, multiplicity | Part I (15 pts) |
| `docs/diagrams/D1b_*.puml` | Control/persistence/presentation class diagram | Part I |
| `docs/diagrams/D3_*.puml` | Bootstrap sequence, annotated with A2 deltas | Part I dynamic aspects |
| `README.md` | Platform, install, run — required by the rubric | Part V |

**Still to produce:** four revised sequence diagrams (D2, one per business area) — these are the
evidence for the "interaction scenarios" marks and cannot be drawn until the areas are built.

---

## 6. How to verify the current state

```bash
pip install -r requirements.txt
```

```bash
python -m pytest
```

Expect `222 passed`. Then the coding standard:

```bash
python -m black --check . ; python -m flake8 .
```

Boot the app and exercise sign-in in one command:

```bash
python smoke_check.py
```

Run the server:

```bash
flask --app wsgi run --debug
```

Restore the seed dataset to a known state:

```bash
flask --app wsgi reset-data
```

Sign in with `hcm.manager` / `manager123` (branch manager, can approve assignments). Full account
list is on the login page and in `README.md`.

---

## 7. Known traps

Things that have already cost time once.

1. **Jinja comments do not nest.** `{# ... {# ... #} ... #}` closes at the *first* `#}`, exposing the
   rest as live template code. This broke the dashboard once. See the note in `base.html`.
2. **`instance/` is git-ignored** and created on first boot. Never commit it. If data looks stale,
   `flask --app wsgi reset-data`.
3. **Seed passwords are plaintext in `users.json`** and hashed on load. That is intentional and only
   applies to the seed file — the runtime store never contains plaintext.
4. **Blueprint registration and nav entries are append-only** in a fixed order (`app.py`,
   `base.html`, `home.html`). Uncomment your line; do not reorder or reformat the others.
5. **The project path contains Vietnamese characters stored in NFD Unicode**
   (`Tài liệu`). Some tools cannot address it. Workaround used during development — an ASCII
   junction:
   ```bash
   cmd //c mklink /J C:\smartfm-work "C:\Users\hoanh\OneDrive\Tài liệu\CS material\SWE30003\Project\Assignment3"
   ```
6. **Do not edit files with PowerShell `Get-Content -Raw` + `Set-Content`** — it reads UTF-8 as ANSI
   and corrupts every em-dash. Nine files had to be repaired once.

---

## 8. Outstanding human tasks

Things no one can do from a code editor:

- [ ] Replace placeholder handles in `CODEOWNERS` (`@member-a`, `@member-b`, `@member-c`) with real
      GitHub usernames.
- [ ] Enable branch protection on `main` — require PR + green CI (GitHub settings).
- [ ] Render the `.puml` diagrams (needs Java + PlantUML, or paste into
      <https://www.plantuml.com/plantuml>). They have never been rendered, only written.
- [ ] Confirm the Canvas deadline and whether the 5-day pre-extension is being used.
- [ ] **Attach the Assignment 2 report as an appendix to the final PDF** (−60 points if missing).

---

## 9. If you are a new AI chat session

Read, in this order: this file → `docs/DECISIONS.md` → `docs/NEXT_STEPS.md` → the docstring at the
top of whichever controller you are implementing. Then run the tests to confirm the state matches
§2 before changing anything.

The project convention is that **every design decision is justified in writing**, because the
marksheet awards 30 points for exactly that. If you make a design choice, add a `DD-` entry to
`docs/DECISIONS.md` in the same shape as the existing ones — context, alternatives, decision,
justification, trade-off accepted.
