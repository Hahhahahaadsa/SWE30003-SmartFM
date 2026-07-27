# Next Steps — Members B and C

**Status: M0 and M1 are done.** The contracts are frozen, the app boots, sign-in works, the JSON
repositories read and write, and the seed data loads. 222 tests pass; `black` and `flake8` are clean.

**This is a one-week project.** The four business areas are the only thing standing between the
current state and a submittable implementation. Everything below is ordered so the critical path
clears first.

---

## Read this first (15 minutes, not optional)

0. [`docs/PROJECT_STATUS.md`](PROJECT_STATUS.md) — what exists, what does not, and the known traps.
   If you have no context on this project at all, start there rather than here.
1. [`docs/DECISIONS.md`](DECISIONS.md) — the design decisions the code follows. **DD-01** (IDs, not
   object graphs) and **DD-04** (entities never call repositories) will change how you write code.
2. The docstring at the top of your controller file. It states the rules for that class and what
   each method must do.
3. [`smartfm/api/auth_routes.py`](../smartfm/api/auth_routes.py) — the reference blueprint. Copy its
   shape: read the request, validate, call **one** controller method, render.

### The four rules that must not be broken

| # | Rule | Why |
|---|------|-----|
| 1 | **Entities never call repositories.** Controllers load, mutate, and save. | DD-04. An entity that can reach storage becomes untestable and unpredictable. |
| 2 | **No controller imports another controller.** Areas exchange data through repositories. | It is what lets you build BA2 while BA3 is unfinished. Enforced by `test_architecture.py`. |
| 3 | **No business logic in a route handler.** It goes in the controller. | A route needs an HTTP request to test; a controller does not. |
| 4 | **Contract change → `docs/DECISIONS.md` + tag Member A.** Never patch a shared file locally. | Every justified change is worth marks in Part I. Silent changes lose them twice — once in the report, once in the merge. |

Rules 2 and part of 1 are machine-checked. `python -m pytest tests/test_architecture.py` will fail
the build if you break them.

---

## Member B — BA1 Order, then BA2 Assignment

**BA1 is the critical path.** Its `Invoice` feeds BA3 and its `Order` feeds BA2. Build it first even
though BA2 looks more interesting.

### T20 — `OrderController` (do this first)

File: `smartfm/services/order_controller.py`. Every method is specified with its docstring, its
arguments and the exceptions it must raise. Replace `raise NotImplementedError` with the body.

Everything you need already exists:

- `Quotation.create(id, customer_id, cargo)` selects a vehicle type and prices it. **Do not write
  pricing logic in the controller** — it lives on `Quotation` (DD-03).
- `Order.attach_quotation()`, `.confirm()`, `.cancel()`, `.update_cargo()` guard their own
  transitions and raise `ConflictError`. Do not re-check status in the controller.
- `self._system.orders`, `.invoices`, `.quotations`, `.customers` are the repositories.
- `repository.next_id()` allocates the id; `repository.save(entity)` persists it.

The shape of a controller method:

```python
def confirm_order(self, order_id: str) -> Invoice:
    order = self._system.orders.get_or_raise(order_id)
    quotation = self._system.quotations.get_or_raise(order.quotation_id)

    invoice = Invoice(
        entity_id=self._system.invoices.next_id(),
        order_id=order.id,
        customer_id=order.customer_id,
        billed_amount_vnd=quotation.estimated_cost_vnd,
        issued_at=self._now(),
    )
    order.confirm(invoice.id)          # raises ConflictError unless QUOTED

    self._system.invoices.add(invoice)  # save BOTH aggregates, in this method
    self._system.orders.update(order)
    return invoice
```

Write the tests alongside. `tests/conftest.py` gives you the `system` fixture (a wired system over a
temporary store) and builders like `make_cargo()`, `make_address()`.

### T21 — Order routes and templates

Files: `smartfm/api/order_routes.py`, `smartfm/web/templates/order/`.

To register the blueprint, **uncomment your two lines** in `_register_blueprints` in
`smartfm/app.py`, and your nav entry in `base.html` and card in `home.html`. Do not reorder or
reformat the other lines — that is what turns a trivial merge into a conflict.

Pages needed: quotation form, order form, order list, order detail, edit-cargo, cancel confirmation.

Validate every field through `Validator` and catch nothing — `DomainError` is handled globally in
`app.py` and rendered with the right status code.

**Capture screenshots as you go.** Marksheet Area VI is worth 30 of 120 points and wants, per
scenario: empty UI → valid input → *invalid input rejected* → change or delete after a change of
mind → success. `flask --app wsgi reset-data` returns the system to a known state so you can retake
a sequence.

### T22 / T23 — BA2 Assignment

Same pattern. Two things to get right:

- **Reserve the vehicle and driver when the assignment is created, not when it is approved.**
  Reserving late leaves a window where two staff can propose the same vehicle — the exact "double
  bookings" problem in the case study. `Vehicle.reserve()` raises if already taken.
- **Rejecting an assignment must release both resources** (`vehicle.release()`,
  `driver.release()`), or they are out of service forever. This resolves open item DD-14 — record
  the decision in `docs/DECISIONS.md` when you implement it.

### T41 — Report, Areas II and III (20 + 10 points)

Start collecting notes *now*, not at the end. Every time the frozen contract turned out to be wrong,
or A2 was ambiguous, or something was missing — write it down the same day. Area II asks
specifically what was **good**, **missing**, **flawed**, and **how much interpretation** A2 needed;
`docs/DECISIONS.md` already contains several answers (DD-01, DD-08 and DD-14 are genuine A2 gaps).

---

## Member C — data, UI, reporting screens, evidence

Your work changed from the original plan. Value objects and seed data are now Member A's, because
they had to be frozen as part of the contract (DD-06). What you have instead is worth more marks:
**Area VI, the demonstration evidence, is 30 of 120 points** — a quarter of the assignment, and the
single largest block after the design.

### T9b — Extend the seed dataset (do this first, it unblocks demos)

File: `smartfm/persistence/data/*.json`.

There are 3 branches, 7 users, 8 vehicles, 7 drivers, 3 customers, 3 orders, 3 invoices, 2 payments
and 1 shipment. Assignment 2 assumption A2 says ABC-Trans has roughly 20 branches — add more so the
demonstration looks like a real system rather than a toy.

Copy the shape of the existing records exactly. Rules:

- IDs follow `PREFIX-0000` and must be unique. Keep numbering contiguous.
- Every `branch_id`, `customer_id`, `order_id` must point at a record that exists — a dangling
  reference raises `NotFoundError` at runtime (DD-01).
- `users.json` may use a plaintext `password`; it is hashed on load and never written back.
- After editing: `flask --app wsgi reset-data`, then `python smoke_check.py` to confirm it loads.

### T10b — Finish the UI shell

Files: `smartfm/web/static/css/main.css`, `base.html`, `home.html`, `auth/login.html`.

The current stylesheet is a working baseline, not a finished design. Improve it, but **keep the
class names** — the area templates depend on them. Worth attention: form field spacing, error-state
styling (`.field.has-error`, `.form-error`), the status pills, and readable tables.

Check the A1 SRS usability requirements and make sure each is visibly met. Every input needs a
label, required fields need a marker, and error messages must say what to do about it.

One trap already hit: **Jinja comments do not nest.** Putting `{# ... #}` inside a `{# ... #}` block
closes it early and exposes the rest as live code. See the note in `base.html`.

### T27 — Reporting UI — **unblocked now, T26 is done**

Files: `smartfm/api/reporting_routes.py`, `smartfm/web/templates/reporting/`.

Read-only, so it is the lowest-risk area: a period-selection form and a table per report type.
Copy the shape of `api/payment_routes.py` and `web/templates/payment/invoice_list.html`.

The three report methods are implemented and tested — call them and render the result:

```python
report = SmartFMSystem.instance().reporting_controller.financial_report(
    period_start, period_end, branch_id=current_user().branch_id
)
```

Each returns a `Report` with `.title`, `.rows` (a tuple of dicts — the keys are the column names)
and `.totals` (a dict of headline figures). `rows` can be rendered generically:

```jinja
<table>
  <thead><tr>{% for key in report.rows[0].keys() %}<th>{{ key.replace('_',' ').title() }}</th>{% endfor %}</tr></thead>
  <tbody>{% for row in report.rows %}<tr>{% for value in row.values() %}<td>{{ value }}</td>{% endfor %}</tr>{% endfor %}</tbody>
</table>
```

Validate the two dates with `Validator.iso_date`; the controller rejects an end date that is not
after the start. Guard the blueprint with `@roles_required(Role.BRANCH_MANAGER, ...)` — reports are
management information, and `Role.can_view_reports` already says who may see them.

### T32 — Validation hardening (with Member B)

Walk every form and try to break it: blank fields, letters in number fields, negative weights,
a delivery date before the pickup date, a payment larger than the balance. Each should produce a
readable message naming the field, not a stack trace. Screenshot the good ones — this is exactly
what "validate inputs" scores against.

### T34 — Demonstration evidence (the 30-point item)

For **each of the four business areas**, capture in order:

1. The empty screen at the start of the scenario
2. Correct input being entered
3. **Incorrect input being rejected**, with the validation message visible
4. A change or deletion after a change of mind
5. Successful completion

Plus, once each: the home screen, evidence the app starts (terminal showing `flask run`), the test
suite passing (`python -m pytest` output), and the sign-out screen. The marksheet lists "exit and
test screens" as a separate 5-point item — a passing pytest run and the logout page cover it, and
they are easy marks to miss.

### T43 — Cover sheet and contribution document

Penalties, not marks — up to 15 points if missing. The contribution document needs time per member
per task, a description of what each person did, and **evidence of genuine collaboration**: meeting
minutes with date, attendees, what was discussed and what was decided. The git history and PR
reviews are supporting evidence, so keep committing under your own account.

**Also confirm the Assignment 2 report is attached as an appendix.** Omitting it carries a penalty
of up to 60 points — zero for Parts I, II and III. It is the single largest risk in the submission.

---

## Member A — status

| Task | State |
|------|-------|
| T24/T25 BA3 Payment (service, routes, templates) | **Done** — 37 tests |
| T26 BA4 Reporting service | **Done** — 29 tests |
| T30 Integration, T31 cross-area scenario tests | Waiting on B and C |
| T40 Part I detailed design, T42 architecture style | Material ready in `DECISIONS.md` / `ARCHITECTURE.md`; prose after T30 |

**BA3 is a worked example.** If you are unsure what a finished area looks like, read
`services/payment_controller.py`, `api/payment_routes.py` and `web/templates/payment/` together —
they show the controller/route/template split, the empty state, the validation error handling, and
the "successful completion" screen the marksheet wants a screenshot of.

---

## Working agreement

Branch, one task per branch:

```bash
git checkout -b feature/order-service
```

Before every push:

```bash
python -m black . ; python -m flake8 . ; python -m pytest
```

All three must pass. `main` is protected and CI runs the same three checks — a red build blocks the
whole team, which in a one-week project is expensive.

Commit messages use Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`), because the history
doubles as contribution evidence for T43.

---

## Suggested order for the week

| Day | Member A | Member B | Member C |
|-----|----------|----------|----------|
| 1 | Review contracts with B and C; start T24 Payment | **T20 Order service** | T9b seed data; T10b UI shell |
| 2 | T24 → T25 Payment slice | T20 → **T21 Order routes** | T10b; start evidence capture for auth |
| 3 | T26 Reporting service | T22 Assignment service | T27 Reporting UI |
| 4 | Review; help wherever it is slipping | T23 Assignment routes | T32 validation hardening |
| 5 | **T30 integration**, T31 scenario tests | T31 scenarios; T41 Areas II/III | **T34 evidence capture** |
| 6 | T40 Part I, T42 Area IV | T41 lessons learnt | T34 evidence; T43 forms |
| 7 | Final review, assemble submission | | Check A2 is attached as appendix |

Day 1 is the one to protect. If BA1 Order is not working by the end of day 2, tell Member A rather
than pushing on — BA2 and BA3 both wait on it, and re-planning on day 2 is cheap where re-planning
on day 5 is not.
