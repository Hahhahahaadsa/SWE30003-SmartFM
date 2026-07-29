# SmartFM — Smart Fleet Management System

Object-oriented implementation of the SmartFM system for **ABC-Trans Logistics**.
SWE30003 Software Architectures and Design, Assignment 3 — Swinsoft Consulting.

Built on the Assignment 2 high-level Responsibility-Driven Design. Every change and non-change to
that design is recorded in [`docs/DECISIONS.md`](docs/DECISIONS.md).

---

## Current status — M3 (integrated build)

| Milestone | State | What it means |
|-----------|-------|---------------|
| **M0 — Contracts frozen** | Done | Domain model, `Repository[T]`, controller signatures and the blueprint rule are merged and stable. |
| **M1 — Foundation runs** | Done | App boots, sign-in works against seeded accounts, JSON repositories read and write, seed data loads. |
| **M2 — Four business areas** | Done | BA1 Order, BA2 Assignment, BA3 Payment and BA4 Reporting are each implemented end to end — controller, routes and templates. |
| **M3 — Integrated** | Done | All 6 blueprints registered and reachable from one navigation. 353 tests pass, including a cross-area scenario suite driven through the web layer. |
| **M4 — Evidence captured** | In progress | Screenshots of the four scenarios. Worth 30 of 120 points. |

> **Joining this project, or starting a new session?** Read
> **[`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md)** first — it is the complete cold-start
> briefing: what exists, the decisions already made, and the known traps.

---

## Business areas implemented

The specification requires at least four areas of business operation to be covered fully. Ours are:

| # | Area | Core use case | Controller |
|---|------|---------------|-----------|
| BA1 | Order & Quotation | Request quotation → place order → confirm → raise invoice | `OrderController` |
| BA2 | Vehicle & Driver Assignment | Find resources → assign → manager approval → shipment + tracking | `AssignmentController` |
| BA3 | Payment & Invoicing | Settle invoice → cash/card payment → receipt | `PaymentController` |
| BA4 | Reporting & Statistics | Shipment, resource-utilisation and financial reports | `ReportingController` |

These map one-to-one onto Assignment 2's four verification scenarios, which keeps the
implementation traceable to the design.

**Payments are simulated.** The specification states the implementation need not support real
payment options; a confirmation message is issued and no transaction is performed.

**Cross-area independence.** The areas exchange data through *persisted state* — BA3 reads invoices
from `InvoiceRepository`, BA4 reads shipments and payments from theirs. No area calls another
area's controller. The seed dataset contains confirmed orders, invoices, a payment and a completed
shipment, so each area is demonstrable even where it depends on another.

---

## Development platform

| | |
|---|---|
| **Operating system** | Windows 11 Home (build 26200) |
| **Language** | Python 3.11+ (developed and tested on 3.14) |
| **Web framework** | Flask 3 with Jinja2 templates (server-rendered) |
| **Persistence** | JSON files — permitted by the specification in place of a database |
| **Testing** | pytest |
| **IDE** | Visual Studio Code |
| **Coding standard** | [PEP 8](https://peps.python.org/pep-0008/), enforced by `black` (line length 100) and `flake8` — both clean, see *Verifying the build* |
| **Docstrings** | [Google style](https://google.github.io/styleguide/pyguide.html#38-comments-and-docstrings). Every module, class and public method in `smartfm/` carries one, and it records *why* rather than restating the signature. Tests state their intent in the test name; a docstring is added there only when a case needs a rationale. |

---

## Install and run

Requires Python 3.11 or newer.

```bash
git clone https://github.com/Hahhahahaadsa/SWE30003-SmartFM.git
```

```bash
cd SWE30003-SmartFM
```

Create and activate a virtual environment — Windows PowerShell:

```bash
python -m venv .venv; .venv\Scripts\Activate.ps1
```

macOS or Linux:

```bash
python -m venv .venv && source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the development server:

```bash
flask --app wsgi run --debug
```

Then open <http://127.0.0.1:5000>. You will be redirected to the sign-in page.

### Demonstration accounts

Seeded by `SeedLoader` on first boot. Also listed on the sign-in page.

| Username | Password | Role | Branch |
|----------|----------|------|--------|
| `hcm.staff` | `staff123` | Branch Staff | Ho Chi Minh City |
| `hcm.fleet` | `fleet123` | Fleet Manager | Ho Chi Minh City |
| `hcm.manager` | `manager123` | Branch Manager | Ho Chi Minh City |
| `hn.staff` | `staff123` | Branch Staff | Hanoi |
| `hn.manager` | `manager123` | Branch Manager | Hanoi |
| `head.office` | `head123` | Head Office Manager | Ho Chi Minh City |
| `admin` | `admin123` | Administrator | Ho Chi Minh City |

Branch staff place, confirm and cancel orders, propose assignments, take payments and track
shipments. They may not **approve or reject** a vehicle assignment (Assignment 2 assumption A6) and
may not open the **reports**; every other role may do both. Sign in as `hcm.staff` and
`hcm.manager` in turn to demonstrate the split.

Both refusals are enforced twice over: at the route, so the page is never offered or served, and —
for approval — inside `VehicleAssignment.approve`, so the invariant holds for any caller. The two
read the same `Role` properties, so they cannot disagree. See `docs/DECISIONS.md` DD-15b and DD-18.

---

## Verifying the build

Run the test suite — 353 tests:

```bash
python -m pytest
```

Run only the cross-area scenario suite:

```bash
python -m pytest tests/test_scenarios.py
```

`tests/test_scenarios.py` walks the four verification scenarios end to end at two levels: once
through the controllers, which proves the domain hand-offs, and once through the Flask test client
using the real URLs and form field names, which proves the integration seam — blueprint
registration, cross-area redirects and the role guards. The remaining suites cover one area or one
layer each; `tests/test_architecture.py` enforces the inward-only layer rule below.

Check the coding standard — both must be clean:

```bash
python -m black --check . ; python -m flake8 .
```

Boot the app and exercise the sign-in flow in one command:

```bash
python smoke_check.py
```

Restore the seed dataset to a known state:

```bash
flask --app wsgi reset-data
```

`reset-data` matters for the demonstration: the marksheet wants each scenario captured from an
empty UI through valid input, rejected input, a change of mind, and success. Resetting makes that
sequence repeatable rather than a single-take capture.

---

## Project structure

```
smartfm/
  app.py                  create_app() factory, error handlers, CLI commands
  config.py               development / testing / production configurations
  core/                   cross-cutting: errors, validation, ids, hashing, session
  domain/                 entities, value objects, enums, PaymentMethod strategies
    entity.py               Entity base — identity + serialization contract
    enums.py                typed enumerations
    value_objects.py        frozen data holders (Address, Cargo, Schedule, ...)
    payment_method.py       Strategy family (Cash / Card)
    entities/               one aggregate root per file
  persistence/            Repository[T], JsonRepository, SeedLoader
    data/                   committed seed dataset
  services/               SmartFMSystem (Singleton root) + four use-case controllers
  api/                    one Flask blueprint per business area
  web/                    Jinja2 templates and CSS
tests/
  conftest.py             fixtures: temporary store, signed-in and manager clients, builders
  test_scenarios.py       the four verification scenarios, at controller and web level
  test_architecture.py    enforces the layer rule below
  test_*.py               one suite per area or layer
docs/
  DECISIONS.md            design decision log — changes and non-changes vs Assignment 2
  ARCHITECTURE.md         layer rules and architectural style
  PROJECT_STATUS.md       cold-start briefing: state, decisions, known traps
  NEXT_STEPS.md           task hand-off for Members B and C
  diagrams/               PlantUML sources
wsgi.py                   entry point
smoke_check.py            boots the app and exercises sign-in, without pytest
instance/data/            runtime data store (git-ignored, created on first boot)
```

### Layer rule

```
api  ->  services  ->  domain
                ^          ^
        persistence -------+          core is used by all layers
```

`domain` imports nothing from `persistence`, `services`, `api`, or Flask. That inward-only
dependency is what makes the JSON storage choice replaceable, and it is checked by
`tests/test_architecture.py`.

---

## Design documents

- [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) — **start here.** Complete project state:
  what is done, what remains, decisions already made, known traps.
- [`docs/DECISIONS.md`](docs/DECISIONS.md) — every design decision, with alternatives and rationale.
  The source material for Part I of the report.
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — architectural style, components, connectors,
  constraints. Feeds Area IV of the marksheet.
- [`docs/NEXT_STEPS.md`](docs/NEXT_STEPS.md) — what Members B and C build next, with code examples.
- [`docs/diagrams/`](docs/diagrams/) — PlantUML sources for the class and bootstrap diagrams.

## Team

| Member | ID | Responsibility |
|--------|-----|----------------|
| Hoang Huu Hoan | 105732188 | Architecture, foundation, BA3 Payment, BA4 Reporting, integration |
| Nguyen Van Tuan Kiet | 104772099 | BA1 Order, BA2 Assignment |
| Giap Hoang Gia Khanh | 104989475 | Seed data, UI, BA4 Reporting UI, validation, demonstration evidence |

Contributions are recorded in the contribution document accompanying the submission.
