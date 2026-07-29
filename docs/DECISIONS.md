# SmartFM — Design Decision Log

Every entry records a decision forced by the detailed design or the implementation, the
alternatives considered, the resolution, and the OO principle that justifies it.

**Why this file exists.** Assignment 3 awards marks specifically for *justified changes and
non-changes* to the Assignment 2 design (Marksheet Area I, 15 of the 30 points). This log is the
raw material for Part I §I.2–§I.4 and for Area III (Lessons Learnt). It is written *as decisions
are made*, not reconstructed afterwards.

**Status key.** `DECIDED` — settled, code follows it. `OPEN` — still to be resolved.
`SUPERSEDED` — replaced by a later entry.

**Traceability.** IDs prefixed `DD-` (detailed design). Where an entry resolves an open item from
`PartI_Design_Analysis_and_Plan.md`, the dossier's ID (M1, R4, R5, M2, M4) is cited.

---

## DD-01 — Aggregate boundaries: cross-aggregate references are IDs, not object graphs

**Resolves dossier item M1.** Status: `DECIDED`. Part I heading: class level + responsibilities.

**Context.** Assignment 2 gives `Branch` the responsibilities *knows its vehicles*, *knows its
drivers*, *knows its staff*, *knows its orders*, drawn as composition. That is correct as a
conceptual statement of the domain. Once persistence exists, it becomes a question about object
ownership: when `BranchRepository` loads a branch, does it also load every vehicle, driver, staff
account and order at that branch?

**Alternatives.**

1. *Preserve A2 literally.* `Branch` holds `list[Vehicle]`, `list[Driver]`, `list[Order]`. Loading
   one branch transitively loads most of the database; saving a branch rewrites all of it. Any
   code holding a `Branch` can reach a `Payment` through four hops, which is precisely the chain
   the Law of Demeter forbids. Two branches referencing the same driver produce two divergent
   copies in memory.
2. *Aggregate roots with ID references.* Each root owns only what has no independent lifecycle.
   Everything else is referenced by ID and fetched through its own repository.

**Decision.** Alternative 2. The aggregate roots are `Customer`, `UserAccount`, `Branch`,
`Vehicle`, `Driver`, `Order`, `Quotation`, `Invoice`, `Payment`, `VehicleAssignment`, `Shipment` —
one repository and one JSON file each. Value objects with no independent lifecycle stay embedded
in their root: `Shipment` composes its `Schedule` and its `TrackingUpdate` list, `Order` composes
its `Cargo` and addresses, `Vehicle` composes its `VehicleType`.

**What actually changed.** The *relationship* is unchanged — a branch still has vehicles, and the
class diagram still shows the association with its multiplicity. What changed is its
**realisation**: from a stored composition to a derived query,
`VehicleRepository.find_by_branch(branch_id)`. This is a change to `Branch`'s responsibilities
(it no longer *knows* its vehicles; the repository does) and therefore belongs in Part I §I.3, not
merely §I.2.

**Justification.** Law of Demeter; Single Responsibility (a branch is a location, not a database);
Low Coupling. It is also what makes the implementation plan's decoupling work: the four business
areas communicate through persisted state, which is only safe if each area can load exactly the
aggregate it needs without dragging in the others.

**Trade-off accepted.** Traversal now costs a repository call, and there is no compile-time
guarantee that an ID points at a live object. Mitigated by `Repository.get_or_raise()`, which
turns a dangling reference into an explicit `NotFoundError` rather than an `AttributeError` on
`None`.

---

## DD-02 — Entities serialize themselves; repositories own the storage format

**Resolves dossier item R4.** Status: `DECIDED`. Part I heading: responsibilities.

**Context.** JSON persistence needs a mapping between an entity and a dictionary. A2 has no
opinion — persistence was out of scope. The dossier flagged the tension as unresolved: keep
data-holders pure and put mapping in a separate DTO/mapper module, or let entities serialize
themselves.

**Alternatives.**

1. *Separate mapper module.* Pure entities, `core/dto.py` holding ~13 `entity_to_dict` /
   `dict_to_entity` pairs. Argued from Single Responsibility. In practice it duplicates every
   field list in two files that must be edited together; forgetting one is a silent data-loss bug.
2. *Self-serializing entities.* `to_dict()` / `from_dict()` on each entity.
3. *Generic reflection.* `dataclasses.asdict()` plus a type-hint-driven generic loader. Least
   code, but nested value objects and enums need special cases, and failures surface as obscure
   runtime errors.

**Decision.** Alternative 2, constrained by a protocol. `core/serialization.Serializable` declares
`to_dict()` / `from_dict()`; `Repository[T]` is bound to it. Entities implement it.

**Justification.** The responsibility is split along the real seam:

- The entity is the **Information Expert** for its own field structure. Only `Invoice` knows that
  an invoice has a billed amount and an amount paid.
- The repository is the Information Expert for **the storage format and the I/O** — that the dict
  becomes UTF-8 JSON, written atomically to a named file.

So the domain produces plain dictionaries and never imports `json`, `os`, or Flask. It stays
framework-free and file-format-agnostic, which is what Dependency Inversion actually asks for.
Alternative 1 was rejected as unnecessary abstraction (YAGNI): it buys separation the protocol
already provides, at the cost of a duplicated field list per class.

**Trade-off accepted.** An entity changes for two reasons — a domain rule change or a persisted
field change. Accepted because those two almost always coincide: adding a field to an invoice
means it must be stored.

---

## DD-03 — Pricing stays on `Quotation`; no `PricingStrategy` is introduced

**Resolves dossier item R5.** Status: `DECIDED`. Part I heading: responsibilities — **non-change**.

**Context.** The dossier asked whether cost calculation should move from `Quotation` to a
`PricingStrategy` collaborator.

**Decision.** It stays on `Quotation`. A2's CRC card already assigns it *calculate estimated cost*,
collaborating with `Cargo` and `VehicleType`, and nothing discovered during detailed design
undermines that.

**Justification.** `Quotation` is the Information Expert: it holds the cargo and the selected
vehicle type, which are the only inputs the formula needs. Strategy is warranted when a family of
interchangeable algorithms must vary independently of the client — SmartFM has exactly one pricing
rule, and the case study identifies no second one. Introducing the pattern now would be
speculative generality (YAGNI), and adding an abstraction with a single implementation is the kind
of unjustified pattern use that costs marks rather than earning them. Extensibility is not lost:
the formula is one cohesive method, so extracting Strategy later is a local refactoring.

**Reported as a non-change.** The marksheet awards non-changes explicitly. This is one: a
responsibility that survived implementation pressure unaltered, and the reason it survived is
that A2 assigned it to the right class.

---

## DD-04 — `Invoice` tracks `amount_paid`; entities never call repositories

**Resolves dossier item M2.** Status: `DECIDED`. Part I heading: responsibilities.

**Context.** A2 assumption A8 supports partial payment, so an invoice's outstanding balance is
`billed − Σ payments`. Under DD-01 each `Payment` is its own aggregate, so an `Invoice` cannot see
its payments without a repository.

**Alternatives.**

1. Give `Invoice` a `PaymentRepository` reference and let it sum on demand. Rejected: it makes a
   domain entity depend on infrastructure, inverting the dependency the whole persistence design
   is built to protect, and makes `Invoice` untestable without a repository.
2. Have `PaymentController` compute the balance. Rejected: the rule *balance = billed − paid* is
   domain knowledge, and moving it to a controller drains behaviour out of the entity toward an
   anaemic model.
3. Have `Invoice` hold `amount_paid` and expose `record_payment(amount)`.

**Decision.** Alternative 3. `Invoice.balance` is a derived property. `record_payment()` validates
the amount (positive, not exceeding the balance), updates `amount_paid`, and recomputes
`InvoiceStatus` — `UNPAID` → `PARTIALLY_PAID` → `PAID`. `PaymentController` orchestrates:
create `Payment`, process it through the `PaymentMethod` strategy, then call
`invoice.record_payment()` and save both.

**Justification.** Information Expert with the invariant kept inside the entity, so an invoice can
never be over-paid or land in a status inconsistent with its balance. Establishes a rule the whole
codebase follows: **entities are pure and never touch repositories; controllers orchestrate.**

**Trade-off accepted.** `amount_paid` is derived data stored redundantly and could in principle
drift from the payment records. Accepted for the same reason ledgers carry running balances.
`tests/test_invoice.py` asserts the two agree.

---

## DD-05 — `OrderController` creates or reuses the `Customer` at order time

**Resolves dossier item M4.** Status: `DECIDED`. Part I heading: dynamic aspects.

A2 simplification treats a guest as an access state, not a class. In a B2B flow the customer must
still be persisted before an order can reference it. `OrderController.place_order()` looks up the
customer by email through `CustomerRepository` and creates one if absent. Justified by Creator
(the controller already coordinates order creation) and by keeping `Customer` free of workflow
logic. The A2 simplification is preserved — guest is still not a class.

---

## DD-06 — Entities are Member A's; controllers are Member B's

Status: `DECIDED`. Process decision; feeds Area III (Lessons Learnt).

**Context.** `IMPLEMENTATION_PLAN.md` §6 has Member A freeze entity *stubs* at T1 and Member B
fill in the bodies at T20/T22, and marks those tasks "Merge complexity: Med (fills entity stubs A
froze — coordinate via PR)".

**Problem.** That is the one place the plan violates its own principle. §9.2 makes parallel work
safe by giving each member their **own files**; T20/T22 deliberately puts two authors in the same
file, and the plan's own risk table ranks a wrong frozen contract as the highest-impact risk.
Over a one-week schedule there is no slack to absorb a merge conflict in the domain model.

**Decision.** Move the seam. Member A implements the domain layer **completely** — entities, value
objects, enums, the `PaymentMethod` family. Member B implements the **controllers, routes and
templates**, which is where the business workflows actually live.

**Justification.** The seam now falls on a natural architectural boundary rather than inside a
file: *entities are contract, controllers are behaviour*. Entities are small, guarded data
structures whose correctness the whole team depends on, so single authorship is right. Controllers
are where the four business areas genuinely differ, so they parallelise cleanly. Nobody edits a
file someone else owns, restoring the property §9.2 relies on.

**Consequence.** Member B's work does not shrink — the order/assignment workflows, validation,
routes and templates are the substantial part. Member C's tasks shift from value objects
(now A's) to seed data, the UI shell, the reporting UI, validation hardening, and the
demonstration evidence, which Area VI values at 30 of 120 points.

---

## DD-07 — Seed data is copied into a writable store on first boot

Status: `DECIDED`. Part I heading: dynamic aspects (bootstrap).

`smartfm/persistence/data/` holds a pristine, version-controlled demo dataset. On boot `SeedLoader`
copies any missing file into `instance/data/`, which is git-ignored and is what the repositories
actually read and write.

**Justification.** Separation of Concerns between fixture and mutable state. Practically it means
the demo dataset is never corrupted by a test run, and `flask --app wsgi reset-data` restores a
known state. That matters directly for marks: Area VI requires screenshots of an *empty* UI, then
valid input, then invalid input, then a change of mind, then success. Being able to reset to a
known state makes that sequence reproducible instead of a one-shot capture.

---

## DD-08 — Typed enumerations replace A2's attribute values

Status: `DECIDED`. Part I heading: class level. Dossier item E4.

A2 correctly modelled *order status* as an attribute value, following the RDD guideline "model
attribute values, not attributes". The detailed design formalises those values as enumerations:
`OrderStatus`, `InvoiceStatus`, `PaymentStatus`, `AssignmentStatus`, `ShipmentStatus`,
`VehicleStatus`, `DriverStatus`, `Role`, `PaymentMethodType`, `ReportType`.

This is a **refinement, not a reversal** — the values are still values, now with a name and a type.
The gain is that `CodedEnum.parse()` validates untrusted input at the boundary and raises
`ValidationError`, so an invalid status from a form is rejected with a readable message instead of
propagating as a bad string. That is directly worth marks: Area VI allocates 5 points to input
validation.

`ShipmentStatus`, `VehicleStatus` and `DriverStatus` are new — A2 named availability and shipment
progress in prose but never enumerated them. Recorded as a genuine **omission** in the A2 design
for Area II ("missing from original design").

---

## DD-09 — Guarded state transitions on `Order`, `VehicleAssignment` and `Shipment`

Status: `DECIDED`. Part I heading: responsibilities + dynamic aspects.

A2 §5.1 records that a State pattern was "considered but deferred" as premature. That judgement is
upheld — no `State` classes are introduced. Instead each lifecycle entity owns explicit guarded
transition methods: `Order.confirm()` raises `ConflictError` unless the order is `QUOTED`;
`VehicleAssignment.approve()` raises unless `PENDING_APPROVAL`, and requires a `UserAccount` whose
role may approve.

**Justification.** Information Expert — the entity owns its own lifecycle invariant, so no
controller can drive it into an illegal state. Full State would mean eleven classes to express
what four guard clauses express, against a fixed and simple lifecycle: unjustified complexity.
A2's deferral of State is therefore a **justified non-change**, and the guard methods are the
minimum needed to make the deferral safe.

---

## DD-10 — Package layout is flat; the plan's nested `smartfm/smartfm/` is not used

Status: `DECIDED`. Minor deviation from `IMPLEMENTATION_PLAN.md` §2.

The plan sketches `smartfm/` containing `wsgi.py` and a second nested `smartfm/` package. The
repository root now holds `wsgi.py`, `pyproject.toml` and the single `smartfm/` package. Purely a
packaging correction — no architectural content. The layer names and file ownership in the plan
are otherwise followed exactly.

---

## DD-11 — Password hashing lives in `core/security.py`, not in the domain

Status: `DECIDED`. Part I heading: class level.

`UserAccount` must verify a password without knowing how hashing works. `core/security.py` provides
PBKDF2-HMAC-SHA256 over the standard library; `UserAccount.verify_password()` delegates to it.

Flask ships `werkzeug.security`, which would have done the same job, but importing it into
`UserAccount` would put a web framework inside the domain layer and break the rule established in
DD-02. The standard-library implementation keeps the domain framework-free at negligible cost.

Scope note: this is a coursework authentication mechanism. It is not a hardened credential store —
there is no rate limiting, rotation, or account lockout, and none is required by the specification.

---

## DD-13 — `ReportingController` reads repositories, not the other controllers

Status: `DECIDED` (was open; settled while building BA4 at T26). Part I heading: responsibilities.

**Context.** A2 scenario 7.4 has `ReportingController` ask `Shipment`, `VehicleAssignment` and
`Payment` for their statistics. Once each of those is a separate aggregate behind a repository, the
controller has two ways to reach them: through the other three controllers, or through the
repositories directly.

**Decision.** Directly through the repositories.

**Justification.** Calling `OrderController` from `ReportingController` would couple the four
business areas at *compile* time — the exact coupling the parallel-development strategy exists to
prevent, and it would make BA4 unbuildable until BA1 was finished. Reading persisted state keeps
the areas independent, which is also what the specification requires ("fully functional, even when
having dependency on other areas"). `tests/test_architecture.py` now enforces it:
`test_controllers_do_not_import_one_another`.

**A related responsibility clarified.** A2 assigns *compile shipment statistics* to `Shipment`
itself. It is now done in the controller. A single shipment cannot compute a fleet utilisation rate
or an on-time percentage across a period — it lacks the information — so Information Expert points
at the *set*, not the element. Reported in Part I as a responsibility that moved, with that reason.

---

## DD-15 — `Invoice.ensure_can_accept()` extracted so a rejected payment issues no receipt

Status: `DECIDED` (arose while building BA3 at T24). Part I heading: responsibilities.

**Context.** `PaymentController.process_payment` must validate the amount against the invoice
balance *before* running the payment strategy. If it validated afterwards — by letting
`Invoice.record_payment` raise — the strategy would already have run and produced a `Receipt` for a
payment that was then refused.

**Alternatives.**

1. Re-check the balance in the controller. Rejected: it duplicates the rule in two places, and the
   copy in the controller would silently drift from the entity's.
2. Let `record_payment` raise and discard the receipt afterwards. Rejected: it makes correctness
   depend on cleanup, and a receipt that briefly existed is exactly the kind of thing that leaks
   into a log or a screen.
3. Extract the guard into a public `ensure_can_accept(amount)` that `record_payment` also calls.

**Decision.** Alternative 3. The rule lives in one place, the entity remains the authority, and a
caller can ask "would this be accepted?" without side effects. `record_payment` still calls it, so
the invariant holds even if a future caller forgets to check first.

**Justification.** Information Expert with a query/command split — the check is idempotent and
side-effect-free, the mutation is separate. It is a small addition to `Invoice`'s public API and a
genuine consequence of implementation, which is precisely the kind of change Part I asks for.

---

## DD-14 — Rejected assignments release resources

**Resolves dossier item DD-14.** Status: `DECIDED`. Part I heading: responsibilities.

**Context.** When a vehicle assignment is rejected by a manager, the reserved vehicle and driver must be released back to the `AVAILABLE` status. If they are not released, they will remain permanently locked in the `ASSIGNED` status and can never be used for other orders, silently shrinking the available fleet.

**Alternatives.**
1. *Keep them reserved.* Staff would have to manually edit the vehicle and driver status files or reset the database. This is a severe usability flaw.
2. *Automatically release them on rejection.* When the manager rejects the assignment, the system automatically transitions the status of both the vehicle and driver back to `AVAILABLE`.

**Decision.** Alternative 2. In `AssignmentController.reject_assignment`, after transitioning the assignment status to `REJECTED`, we call `vehicle.release()` and `driver.release()` and update their respective repositories.

**Justification.** Single Responsibility and Information Expert. The controller coordinates the workflow while the entities own their state transitions. Releasing the resources automatically prevents resource leaks and guarantees the system's operational consistency.

---

## DD-15b — Reporting authority is enforced at the route only, not on an entity

**Raised during T30 integration.** Status: `DECIDED`. Part I heading: responsibilities.

**Context.** `VehicleAssignment.approve` enforces the approver's role on the entity *as well as* at
the route, on the argument that the entity owns its invariant (DD-09). BA4 reporting is also
role-restricted — `Role.can_view_reports` excludes branch staff — so consistency would suggest the
same double guard.

**Alternatives.**
1. *Duplicate the check inside `ReportingController`.* Symmetrical with BA2, but there is no
   entity to put it on: a report is constructed, not transitioned, so the check would land on the
   controller and force every report method to take a `UserAccount` it otherwise does not need.
2. *Guard at the route boundary only,* with `@roles_required`.

**Decision.** Alternative 2.

**Justification.** The BA2 guard protects an *invariant*: an assignment must never reach `APPROVED`
without an authorised decision, and that fact outlives any one request. A report has no state and
no invariant — it is a projection of data the caller already supplied a period for. Adding a
`UserAccount` parameter to three report methods to re-check something the router has established
would couple the application layer to the session for no protection gained (Low Coupling), and
would make every report unit test construct a user. The asymmetry with BA2 is intentional and is
the interesting half of the answer.

**Trade-off accepted.** A future non-HTTP caller (a scheduled export, say) could reach the
reporting controller without a role check. Accepted because no such caller exists (YAGNI), and the
`test_architecture.py` layering rules make one hard to add unnoticed.

---

## DD-17 — Report scope follows the role; dashboard scope follows the user

**Raised during T30 integration.** Status: `DECIDED`. Part I heading: responsibilities.

**Context.** `main.home` passes `branch_id=user.branch_id` for every role, so a head-office manager
sees only their home branch's tiles. The reporting screen exempts `HEAD_OFFICE_MANAGER` and reports
company-wide. The two now scope differently, which looks like an inconsistency.

**Alternatives.**
1. *Scope both to the user's branch.* Consistent, but makes the head-office role pointless — a
   national manager who cannot see national figures.
2. *Scope both company-wide for head office.* Consistent the other way, but the dashboard becomes a
   national total on the screen a user lands on to see their own work.
3. *Let each screen scope for its purpose.*

**Decision.** Alternative 3, recorded rather than left implicit.

**Justification.** The two screens answer different questions. The dashboard is a personal work
queue, where "my branch" is the right default for everyone. A report is management information, and
producing the national view is precisely what the head-office role exists for (A2 assumption A6).
Forcing one rule on both would break one of them.

**Trade-off accepted.** A reader comparing the two call sites sees an apparent inconsistency, which
is why the divergence is commented at the call site and recorded here.

---

## DD-18 — The assignment approval route carries `@roles_required`, restoring DD-15b's premise

**Raised during T31 cross-area scenario testing.** Status: `DECIDED`. Part I heading: dynamic
behaviour / responsibilities.

**Context.** DD-15b argues that reporting is guarded at the route *only* by contrasting it with
assignment approval, which it describes as guarded "on the entity as well as at the route". The
first web scenario test written against that claim found it was half true: `VehicleAssignment`
enforced the role, but `assignment_routes.approve` carried only `@login_required`. Worse, the
route's own `except DomainError` caught the entity's `AuthorizationError` and re-rendered the
approval form with a flash message and **HTTP 200**. The assignment was correctly left
`PENDING_APPROVAL` — no invariant was broken — but the response told the browser the request had
succeeded, and any caller reading the status code would have believed it.

**Alternatives.**
1. *Leave the route unguarded and let the entity refuse.* The data stays correct, and the user does
   see a message. But the status code lies, `/reject` had the same hole, and a staff member could
   open an approval form they can never submit.
2. *Stop catching `DomainError` in this route,* letting the central handler in `app.py` map the
   error to 403. Fixes the status code with a one-line deletion, but also stops the *validation*
   errors (a malformed pickup time) from re-rendering the form with the user's input preserved,
   which is the behaviour `payment.pay_invoice` established and the A1 SRS usability requirements
   ask for.
3. *Add `@roles_required(*_APPROVER_ROLES)` at the route boundary,* keeping the entity guard.

**Decision.** Alternative 3, on `approve` and `reject` alike. The role tuple is derived from
`Role.can_approve_assignments` rather than listed, exactly as `reporting_routes` derives its
viewers, so the guard, the entity and `queue.html`'s conditional link cannot drift apart.

**Justification.** Authorisation and validation are different failures and deserve different
handling: "you may not do this" is final and belongs at the boundary, while "you typed this wrong"
is recoverable and belongs in the form. Alternative 2 collapses the two. Guarding the route also
means the form is never rendered to someone who cannot submit it, which is the same no-dead-links
rule the reporting navigation already follows. The entity check stays as defence in depth — it is
what makes the invariant true for *every* caller, not just HTTP ones, which is the whole argument
of DD-09.

**Trade-off accepted.** The rule is now stated twice, in the entity and on the route, so a future
role change must be made in one place — the enum — and both read it from there. That is the cost of
defence in depth, paid deliberately rather than by accident.

**Consequence for DD-15b.** Its reasoning is unchanged and its premise is now accurate.

---

## OPEN — carried into implementation

| ID | Question | Blocked on | Owner |
|----|----------|-----------|-------|
| DD-12 | Does the quotation formula need distance? The A1 SRS is not explicit; currently priced on weight, volume and vehicle type only. | Confirm against A1 SRS | A |
| DD-16 | A failed payment is persisted as part of the audit trail rather than discarded. Correct for auditing, but it means `payments.json` accumulates failures. Revisit only if it clutters the demonstration. | Review at integration | A |
