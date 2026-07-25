# Assignment 3 — Part I Preparation Dossier
## Detailed Object-Oriented Design: Change Analysis, Rubric Map, UML Requirements, Evidence Checklist, and Writing Plan

**Scope.** This dossier prepares **Part I** of Assignment 3 — the *Detailed Object-Oriented Design, with explanation and justification of changes and non-changes to the Assignment 2 design* (Marksheet Area I, **30 points**). It also flags where Part I connects to Areas II–IV.

**Marker's note on sequencing.** Part I is not free-standing prose; the specification requires it to reflect *"your experience with the detailed design and implementation."* No source code or UML exists in the repository yet. Consequently, several changes below are **predicted** from the implementation plan and must be **confirmed, corrected, or extended** once the code exists. Phases 1–4 (analysis, rubric mapping, UML requirements, evidence checklist) are executed now. **Phase 5 (writing) is gated on the Phase 4 evidence.** Writing the reflection before implementation would be inauthentic and is precisely the kind of unsupported claim that costs HD marks.

**Rubric target for Part I (from the marksheet):**

| Sub-item | Max | What earns full marks |
|----------|-----|-----------------------|
| Detailed design (final class diagram + description/justification) | 15 | A readable, implementation-ready class diagram with attributes, methods, visibility, multiplicities, and relationships, described and justified. |
| Overall changes/non-changes at the **class level** | 5 | Every class added/removed/split/merged/kept is named and justified. |
| Changes/non-changes to **responsibilities and collaborators** | 5 | Reassigned responsibilities and altered collaborations justified against OO principles. |
| Changes/non-changes to **dynamic aspects** (bootstrap, interaction scenarios) | 5 | Revised bootstrap + sequence diagrams, with the deltas from A2 justified. |

The specification is explicit that these must appear *"with corresponding headings"* for the class level, the responsibility level, and the dynamic aspects. Part I is therefore structured around exactly those three headings, preceded by the detailed design + class diagram.

---

# PHASE 1 — Assignment 2 vs. Implementation Plan: Change Analysis

**Baseline (A2).** A deliberately *high-level* Responsibility-Driven Design: **26 candidate classes** (14 normal, 5 control, 7 data-holder), **no attributes or methods**, **no UI, no persistence** (both explicitly discarded as out of scope), four patterns justified (Singleton, GRASP Controller, Strategy, Factory Method), a bootstrap narrative, and four verification scenarios.

**Delta source (Implementation Plan).** Introduces a layered architecture that *realises* the parts A2 deferred: a persistence layer (Repository + JSON), a presentation layer (Flask blueprints + Jinja2), a cross-cutting core (validation, errors, IDs, session, DTOs), and detailed elaboration (attributes, methods, enums) of the A2 classes.

The changes fall into four categories. Each is tagged with the **Part I heading** it belongs under (CLASS = class-level; RESP = responsibilities/collaborators; DYN = dynamic aspects) and the **OO principle** that justifies it.

## 1.1 Extensions — new abstractions A2 legitimately deferred

| # | Extension | A2 position | Why it now exists | Heading | Principle |
|---|-----------|-------------|-------------------|---------|-----------|
| E1 | **Persistence layer**: `Repository<T>` (abstract) + `JsonRepository` + `SeedLoader` | "Database" discarded — persistence out of scope | A3 requires persistent data. A Repository interface keeps the domain ignorant of storage; JSON is the concrete mechanism. | CLASS + DYN | Dependency Inversion, Protected Variations, Separation of Concerns; realises the course's **Repository architectural style** (L8). |
| E2 | **Presentation layer**: Flask blueprints (`*_routes.py`) + Jinja2 templates | "UI / Menu classes" discarded — UI out of scope | A3 requires a UI with validated input. Blueprints translate HTTP↔service; templates render. One blueprint per business area. | CLASS + DYN | Separation of Concerns; GRASP Controller extended to a thin web controller; **Layered style**. |
| E3 | **Cross-cutting core**: `Validator`, `DomainError` hierarchy, `IdGenerator`, `SessionManager`, DTO mappers | Not modelled (high-level) | Input validation (rubric-scored), consistent error handling, ID allocation, authentication state, and serialization are real implementation concerns. | CLASS + RESP | DRY, High Cohesion, Single Responsibility. |
| E4 | **Typed enums**: `OrderStatus`, `PaymentStatus`, `Role`, `AssignmentStatus` | "order status" modelled as an *attribute value* | Detailed design formalises attribute-values as typed enumerations for type safety and validation. | CLASS | "Model attribute values, not attributes" (RDD, L5); refinement not reversal. |
| E5 | **App composition/config**: `create_app()` factory, `config.py`, `wsgi.py` | Bootstrap described narratively only | A runnable web app needs an explicit entry point and composition root wiring. | DYN | Creator (GRASP); Singleton root preserved. |

## 1.2 Refinements — existing classes elaborated to implementation readiness

| # | Refinement | A2 position | Detailed-design elaboration | Heading | Principle |
|---|-----------|-------------|------------------------------|---------|-----------|
| R1 | **All entities gain attributes + method signatures** | None by design | A2 deliberately omitted these; the detailed design supplies them (types, visibility, parameters). This is the *expected* A2→A3 elaboration and must be documented, not hidden. | CLASS + RESP | RDD lifecycle from high-level to detailed design (L5–L6). |
| R2 | **`SmartFMSystem` becomes the composition root / DI container** | Singleton entry point: authenticates, routes, holds branch registry + controllers | It now also *instantiates and owns the repositories* and injects them into controllers. Role widens from "router" to "wirer." | RESP + DYN | Creator, Low Coupling (wiring centralised, not scattered). |
| R3 | **Controllers gain a repository collaborator** | Controllers coordinate entities directly | Each controller now fetches/persists aggregates through a repository instead of assuming in-memory objects. | RESP + DYN | Information Expert + Indirection; changes every sequence diagram. |
| R4 | **Data-holder classes gain `to_dict()/from_dict()`** | Pure struct-like records | JSON persistence requires (de)serialization. Decision to make: keep them pure and move mapping into a separate DTO/mapper, or let them self-serialize. | CLASS + RESP | Tension between "keep data-holders pure" and Information Expert — **must be resolved during implementation** (see Phase 4). |
| R5 | **Pricing logic location for `Quotation`** | "Quotation calculates estimated cost" | Detailed design must decide the cost formula and whether pricing belongs on `Quotation` or in a `PricingStrategy` collaborator. | RESP | High Cohesion; possible new Strategy — confirm during implementation. |
| R6 | **Authentication elaborated** | "SmartFMSystem authenticates a user login" | Now realised via `SessionManager` + a `login_required` route guard. | RESP + DYN | Separation of Concerns. |

## 1.3 Modifications / open decisions — likely changes to confirm during implementation

These are genuine design tensions the implementation *will force a decision on*. They are the richest material for the "changes and justification" marks, but each must be settled with real code before it can be written up truthfully.

| # | Open decision | The tension | Candidate resolution | Heading |
|---|---------------|-------------|----------------------|---------|
| M1 | **Aggregate boundaries vs. A2 compositions.** A2 has `Branch` *know* its vehicles, drivers, staff, orders (composition). With repositories, who owns these collections — `Branch`, or `VehicleRepository`/`OrderRepository`? | A2's rich composition vs. repository-per-aggregate-root. | Treat `Branch`, `Order`, `Shipment`, `Invoice`, `Payment`, `VehicleAssignment`, `Customer`, `UserAccount` as aggregate roots with their own repositories; `Branch` holds *IDs/lightweight references*, not deep object graphs. | CLASS + RESP |
| M2 | **`Payment` ↔ `Invoice` ↔ partial payments.** A2 (A8) supports partial payment. | Where does outstanding-balance logic live? | `Invoice` owns balance = billed − Σ payments; `PaymentController` orchestrates. | RESP |
| M3 | **`TrackingUpdate` growth.** A2 stores tracking as records on `Shipment`. | Unbounded list on an aggregate. | Keep as append-only list within the `Shipment` aggregate for A3 scope (YAGNI); note Observer as future work (A2 already deferred it). | RESP + DYN |
| M4 | **Guest/Customer creation.** A2 (A1, simplification) treats guest as an access state. | Where do new customers get persisted in a B2B flow? | `OrderController` creates/looks up `Customer` via `CustomerRepository` at order time. | RESP + DYN |

## 1.4 Non-changes — decisions deliberately preserved (and why)

The rubric explicitly awards marks for *justified non-changes*. Preserving good design under new pressure is itself evidence of design quality.

| # | Preserved decision | Why it survives the detailed design | Principle |
|---|--------------------|--------------------------------------|-----------|
| N1 | **Singleton root + four use-case controllers** (no god controller) | Still the right coordination structure; layering did not create a reason to merge or split them. | GRASP Controller, Low Coupling. |
| N2 | **Strategy + Factory Method for payments** (`PaymentMethod` abstract; `CashPayment`/`CardPayment`; controller as factory) | Extensible payment methods still required; the pattern is unchanged by persistence/UI. Payment is *simulated* per spec, but the structure is retained. | Open–Closed, Protected Variations. |
| N3 | **`Order` vs. `Shipment` separation** | Request vs. physical execution remain distinct abstractions. | One key abstraction per class. |
| N4 | **`VehicleAssignment` as a first-class class** (resolves many-to-many + carries approval) | Still the cleanest home for the pairing + approval state. | Information Expert, High Cohesion. |
| N5 | **`UserAccount` role-as-data, not a subclass-per-role hierarchy** | Roles remain data; no inheritance introduced. | "Delay inheritance"; Low Coupling. |
| N6 | **Data-holder vs. normal-class distinction** | Still valid; data-holders stay thin (subject to R4's serialization decision). | Riel heuristics. |
| N7 | **Discarded `Person` superclass** | Customer/Driver/UserAccount remain distinct; no thin shared parent introduced. | Composition over inheritance. |

**Phase 1 summary.** The A2 design is **preserved wholesale at the domain core** (N1–N7): every entity, the control layer, and all four patterns survive. The changes are **additive layers** (E1–E3, E5) and **detailed elaboration** (R1–R6), plus four **implementation-forced decisions** (M1–M4). This is the ideal HD narrative: *the high-level design was sound; detailed design extended rather than repaired it, and the few genuine changes were localised and principled.*

---

# PHASE 2 — Mapping to the Part I Report Structure

The specification mandates headings for class level, responsibility level, and dynamic aspects. Part I is organised as follows; every rubric sub-item is covered, and each change from Phase 1 is routed to exactly one home (no repetition).

| § | Section | Rubric sub-item (pts) | Phase-1 items routed here |
|---|---------|------------------------|----------------------------|
| I.0 | **Detailed Design Overview** — approach, layering, how high-level RDD became implementation-ready | Detailed design (15) | Framing; E1–E5 introduced as the layer story |
| I.1 | **Final Detailed Class Diagram + walkthrough** — the diagram, per-layer description | Detailed design (15) | R1 (attributes/methods), E4 (enums), the whole model |
| I.2 | **Changes and Non-Changes at the Class Level** | Class level (5) | E1, E2, E3, E4, E5 (added); N3, N5, N6, N7 (kept); M1 (aggregate/class boundaries) |
| I.3 | **Changes and Non-Changes to Responsibilities and Collaborators** | Responsibilities/collaborators (5) | R2, R3, R4, R5, R6; M2, M4; N1, N2, N4 |
| I.4 | **Changes and Non-Changes to Dynamic Aspects (Bootstrap + Scenarios)** | Dynamic aspects (5) | E1/E2/E5 (bootstrap), R2/R3/R6 (revised sequences), M3, M4 |
| I.5 | **(Bridge to Area IV)** Architecture style note — Layered + Repository + thin Controller | Area IV (10, separate) | Points forward; not scored in Part I but strengthens coherence |

**Coverage check.** All four Part I sub-items have a dedicated section. Every Phase-1 item (E1–E5, R1–R6, M1–M4, N1–N7) is assigned to exactly one section. Areas II (A2 quality discussion), III (lessons learnt) and IV (architecture style) are *out of Part I scope* but their hooks are noted so the full report stays consistent.

**Anti-repetition rule.** A class that is *added* is justified once in I.2; its *responsibilities* are discussed only in I.3; its *runtime behaviour* only in I.4. The class diagram (I.1) is described structurally, not re-justified.

---

# PHASE 3 — Required UML Diagrams

Grounded in the course's documentation framework (Kruchten 4+1 and the Module / Component-and-Connector / Allocation view categories, L11). Each diagram states what it shows, the UML elements it must contain, and its rubric linkage.

## Required for Part I

**D1 — Final Detailed Class Diagram** *(Module / Logical view)* — **the central Part I artefact (15 pts).**
- Shows: all retained + new classes across the four layers (domain, persistence, services, presentation/core), grouped in packages.
- Must contain: attributes and methods with **visibility** (+ − #), **types**, **multiplicities** on every association end, **inheritance** (`PaymentMethod`→Cash/Card; `Repository<T>`→`JsonRepository`), **composition** (filled diamond: e.g. `Shipment`◆–`TrackingUpdate`/`Schedule`), **aggregation** (hollow diamond where lifecycles are independent), **dependencies** (dashed arrows: controllers→repositories), and **stereotypes** («abstract», «singleton», «data holder», «enumeration», «repository»).
- Readability: must print legibly — split into a domain sub-diagram and an infrastructure/control sub-diagram if needed (the spec demands "readable form when printed").

**D2 — Revised Sequence Diagrams (×4)** *(Scenarios / C&C view)* — dynamic aspects (part of 5 pts).
- One per business area, evolved from A2's four:
  - S1 Place order + generate quotation — now shows the web boundary → `OrderController` → `Quotation`/`PricingStrategy` → `OrderRepository`/`InvoiceRepository`.
  - S2 Assign vehicle + driver — `AssignmentController` → `Branch`/`Vehicle`/`Driver` via repositories → approval → `Shipment` created + persisted.
  - S3 Process payment + receipt — must visibly show **Factory Method** (controller creates concrete `PaymentMethod`) and **Strategy** (delegated processing), plus `Receipt` + `Invoice` update; payment is *simulated*.
  - S4 Generate report — `ReportingController` reads `Shipment`/`VehicleAssignment`/`Payment` repositories, builds `Report`.
- Must contain: lifelines, activation bars, synchronous/return messages, `create` messages, and any `alt`/`opt` fragments (e.g. partial-payment branch, validation-failure branch).
- Purpose: they *are* the evidence for the "interaction scenarios" change marks — the delta from A2 (added repositories + web actor) must be visible.

**D3 — Bootstrap Diagram** *(Scenarios / creation view)* — dynamic aspects (part of 5 pts).
- Shows: the startup creation chain — `wsgi`→`create_app()`→`SmartFMSystem` (Singleton)→repositories→`SeedLoader` hydrates domain objects from JSON→controllers injected with repositories→Flask registers blueprints.
- Form: a startup sequence diagram (preferred) or an object diagram of the wired system at t=0.
- Purpose: directly answers the spec's "bootstrap" dynamic-aspect requirement; shows the delta from A2's narrative bootstrap.

## Strongly recommended (carry Part I readability + Area IV/implementation marks)

**D4 — Package / Layer Diagram** *(Module + Development view)*.
- Shows: the four layers + core, with allowed dependency directions (presentation→services→domain; persistence implements domain-facing interfaces; core is cross-cutting). Illustrates the Layered + Repository styles for Area IV and makes D1 navigable.

**D5 — Persistence Model (JSON schema view)** *(Allocation/Data view)*.
- Shows: each aggregate → its JSON file, field structure, and how references (IDs) link files. Substitutes for an ER diagram since persistence is file-based; evidences that "database design" was addressed in an OO-appropriate way.

**D6 — UI Mockups + Navigation Map** *(supports UI/usability requirement)*.
- Shows: wireframes of home/login and one screen per business area (empty state, filled state, validation-error state), plus a screen-flow map. Feeds the Part V/VI screenshots and demonstrates usability was designed, not improvised.

## Optional (cheap marks, only if time permits)

**D7 — State Machine for `Order`/`Shipment` lifecycle** — leverages the new enums (E4); strengthens dynamic-aspects coverage. A2 explicitly deferred a State pattern, so even a small state diagram shows considered evolution.

**D8 — Deployment Diagram** *(Physical/Allocation view)* — single node running the Flask app + JSON store; trivial to draw, completes the 4+1 set for Area IV.

**Diagram → rubric matrix**

| Diagram | Part I (30) | Area IV (10) | Impl. evidence |
|---------|:----------:|:-----------:|:--------------:|
| D1 Class diagram | ● (core) | ○ | ● |
| D2 Sequences ×4 | ● | ○ | ● |
| D3 Bootstrap | ● | ○ | ● |
| D4 Package/layer | ○ | ● | ● |
| D5 Persistence | ○ | ○ | ● |
| D6 UI mockups | | | ● |
| D7 State | ○ | | ○ |
| D8 Deployment | | ● | |

---

# PHASE 4 — Missing-Evidence Checklist (gate before Phase 5 writing)

Nothing in this list currently exists. Part I writing (Phase 5) should not begin until the items marked **[BLOCKER]** are available, because the reflection must describe the design *as built*.

**Diagrams**
- [ ] **[BLOCKER]** D1 Final detailed class diagram (attributes, methods, visibility, multiplicity, relationships, stereotypes)
- [ ] **[BLOCKER]** D2 Four revised sequence diagrams (with repository + web boundary, alt/opt fragments)
- [ ] **[BLOCKER]** D3 Bootstrap diagram (composition root + seed loading + blueprint registration)
- [ ] D4 Package/layer diagram
- [ ] D5 Persistence (JSON schema) model
- [ ] D6 UI mockups + navigation map
- [ ] (opt) D7 state machine, D8 deployment

**Implementation-derived facts (needed to make changes *authentic*)**
- [ ] **[BLOCKER]** Working source code for the 4 business areas — confirms/settles M1–M4 and R4–R5
- [ ] **[BLOCKER]** Resolution of M1 (aggregate boundaries) — decided in code, then documented
- [ ] Resolution of R4 (data-holder serialization: pure + mapper, or self-serialize)
- [ ] Resolution of R5 (pricing on `Quotation` vs `PricingStrategy`)
- [ ] Final attribute/method lists per class (extracted from code so diagram = code)
- [ ] **Design decision log** — capture every change discovered *while coding* (the implementation plan's "contract-drift log"). This log is the raw material for the changes/justification marks and for Area III lessons.

**Reference / standards**
- [ ] Coding-standard reference (PEP 8 + tool config) — cited in Part V but confirms E3 validation approach
- [ ] Confirmation of the **exact four business areas** implemented "fully" (spec requirement), stated explicitly

**Cross-section hooks (not Part I, but gather while fresh)**
- [ ] Area II notes: which A2 aspects were adequate / missing / flawed / ambiguous (fed by M1–M4 discoveries)
- [ ] Area III notes: lessons learnt (fed by the decision log)
- [ ] Area IV notes: architecture-style narrative (fed by D4/D5/D8)

**Definition of "ready to write Part I":** D1–D3 drawn from real code; M1, R4, R5 resolved; decision log populated; the four implemented areas confirmed.

---

# PHASE 5 — Section-by-Section Writing Plan (execute after Phase 4)

For each section: its purpose, the rubric it targets, the OO principles to invoke, and a **status** — *Writable now* (design-derivable), *Needs evidence* (blocked on Phase 4), or *Mixed*. This is a plan and scaffold, **not** the final prose; per the spec, the prose is written once evidence exists.

### I.0 Detailed Design Overview — *Writable now (framing)*
- Purpose: state the approach — high-level RDD (A2) elaborated into a layered, implementation-ready design; name the four layers and the two added styles (Layered, Repository).
- Rubric: detailed design (15). OO principles: Separation of Concerns, Protected Variations, Dependency Inversion.
- Write: 2–3 paragraphs framing E1–E5 as *additive layers over an unchanged domain core*. Avoid detail that belongs in I.2–I.4.

### I.1 Final Detailed Class Diagram + Walkthrough — *Needs evidence (D1)*
- Purpose: present D1; walk each layer's classes structurally (not re-justifying — that's I.2–I.4).
- Rubric: detailed design (15). Principles: High Cohesion, Low Coupling shown structurally.
- Write after: D1 exists and matches code (R1, E4 resolved).

### I.2 Changes and Non-Changes at the Class Level — *Mixed*
- Purpose: enumerate added classes (E1 repositories, E2 blueprints, E3 core, E4 enums, E5 app factory) and preserved classes (N3, N5, N6, N7); settle class-boundary decision M1.
- Rubric: class level (5). Principles: each addition tied to SRP/DIP/SoC; each non-change to "one abstraction per class," "delay inheritance," composition-over-inheritance.
- Writable now: the *added-layer* narrative and non-changes. Needs evidence: M1's final resolution.
- Technique: a **change table** (Class | A2 status | A3 status | Change type | Justification | Principle) — dense, non-repetitive, marker-friendly.

### I.3 Changes and Non-Changes to Responsibilities and Collaborators — *Needs evidence*
- Purpose: document reassigned responsibilities — R2 (`SmartFMSystem` as composition root), R3 (controllers gain repository collaborator), R4 (serialization home), R5 (pricing home), R6 (auth), M2 (balance logic), M4 (customer creation); preserved responsibilities N1, N2, N4.
- Rubric: responsibilities/collaborators (5). Principles: Information Expert, Creator, Low Coupling, Indirection, Open–Closed (payments).
- Write after: R4, R5, M2, M4 resolved in code (so collaborators are real).
- Technique: **CRC-delta cards** — show A2 vs A3 responsibilities/collaborators side by side for the classes that changed only.

### I.4 Changes and Non-Changes to Dynamic Aspects — *Needs evidence (D2, D3)*
- Purpose: present the revised bootstrap (D3) and the four revised sequences (D2); justify the deltas from A2 — added repository round-trips (R3), composition-root wiring (R2/E5), auth guard (R6), validation-failure and partial-payment `alt` fragments (M2), customer creation (M4), tracking append (M3).
- Rubric: dynamic aspects (5). Principles: Controller, Indirection, Protected Variations; note Strategy+Factory remain visible in S3 (N2).
- Write after: D2, D3 drawn from working code.

### I.5 Bridge to Architecture Style (Area IV hook) — *Writable now (brief)*
- Purpose: one paragraph naming the styles (Layered + Repository + thin Controller) with components/connectors/constraints, pointing to D4; full treatment belongs to Area IV.
- Keep short to avoid duplicating Area IV.

## Academic-style writing rules (apply throughout)
1. **Justify, don't describe.** Every design statement ends in a *why* tied to a named principle or a rubric concern.
2. **Original vs revised, always explicit.** Use consistent phrasing: "In A2 …; in the detailed design …; this change is justified because …."
3. **Reference OO principles by name** (SOLID, GRASP, Riel heuristics, GoF patterns) — the unit rewards vocabulary precision (L5–L7).
4. **State implementation impact.** For each change, note what it changed in code structure, responsibilities, interactions, or bootstrap.
5. **No repetition.** Each fact lives in one section (see the anti-repetition rule in Phase 2).
6. **Tie to the rubric explicitly** where natural ("this preserved decision addresses the *non-changes* criterion …").
7. **Evidence-backed.** Every claimed change must be visible in D1–D3 or the code; no unsupported assertions.

---

## Recommended next actions (in order)
1. **Build the four business areas** per the implementation plan (resolves M1, R4, R5; populates the decision log).
2. **Generate D1–D3 from the built code** (class, four sequences, bootstrap) — ideally as PlantUML in-repo so diagrams track code.
3. **Draw D4–D6**; optionally D7–D8.
4. **Then execute Phase 5**, writing I.0→I.5 in order, filling each section from the now-real evidence.
5. Keep Area II/III/IV notes updated from the decision log as you go.

*Prepared as Part I groundwork. The analysis (Phases 1–4) is complete and stable; the writing (Phase 5) is planned and gated on the implementation evidence listed in Phase 4.*
