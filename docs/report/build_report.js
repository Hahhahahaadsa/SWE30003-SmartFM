const fs = require('fs');
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType, PageBreak,
  Table, TableRow, TableCell, WidthType, ShadingType, BorderStyle, TableOfContents,
  Header, Footer, PageNumber, LevelFormat, convertInchesToTwip, TabStopType
} = require('docx');

// ---------- layout constants ----------
const CONTENT = 9026;           // A4 content width in DXA (11906 - 2*1440)
const ACCENT = '1F3864';
const MUTED  = '595959';
const TODO_BG = 'FFF2CC';
const TODO_BORDER = 'BF8F00';
const HDR_BG = 'D9E2F3';
const ALT_BG = 'F2F5FB';

// ---------- helpers ----------
const P = (text, opts = {}) => new Paragraph({
  spacing: { after: opts.after !== undefined ? opts.after : 120, line: 276 },
  alignment: opts.align,
  indent: opts.indent,
  children: [new TextRun({ text, italics: opts.i, bold: opts.b, size: opts.size, color: opts.color })]
});

// rich paragraph: array of [text, {b,i}] pairs
const RP = (runs, opts = {}) => new Paragraph({
  spacing: { after: opts.after !== undefined ? opts.after : 120, line: 276 },
  alignment: opts.align,
  indent: opts.indent,
  children: runs.map(r => new TextRun({
    text: r[0], bold: r[1] && r[1].b, italics: r[1] && r[1].i,
    font: r[1] && r[1].code ? 'Consolas' : undefined,
    size: r[1] && r[1].code ? 18 : undefined,
    color: r[1] && r[1].color
  }))
});

const H = (text, level, opts = {}) => new Paragraph({
  heading: level,
  pageBreakBefore: !!opts.pageBreak,
  spacing: { before: opts.before !== undefined ? opts.before : 260, after: 130 },
  children: [new TextRun({ text })]
});

const H1 = (t, o) => H(t, HeadingLevel.HEADING_1, o);
const H2 = (t, o) => H(t, HeadingLevel.HEADING_2, o);
const H3 = (t, o) => H(t, HeadingLevel.HEADING_3, o);

const BULLETS = (items, opts = {}) => items.map(it => new Paragraph({
  numbering: { reference: 'bullets', level: opts.level || 0 },
  spacing: { after: 80, line: 276 },
  children: Array.isArray(it)
    ? it.map(r => new TextRun({ text: r[0], bold: r[1] && r[1].b, italics: r[1] && r[1].i,
        font: r[1] && r[1].code ? 'Consolas' : undefined, size: r[1] && r[1].code ? 18 : undefined }))
    : [new TextRun({ text: it })]
}));

const NUMS = (items, ref) => items.map(it => new Paragraph({
  numbering: { reference: ref || 'nums', level: 0 },
  spacing: { after: 100, line: 276 },
  children: Array.isArray(it)
    ? it.map(r => new TextRun({ text: r[0], bold: r[1] && r[1].b, italics: r[1] && r[1].i,
        font: r[1] && r[1].code ? 'Consolas' : undefined, size: r[1] && r[1].code ? 18 : undefined }))
    : [new TextRun({ text: it })]
}));

// Table builder. rows = array of arrays of strings (or {t, b, i} objects). widths must sum to CONTENT.
function TBL(header, rows, widths, opts = {}) {
  const mk = (cell, isHeader, shade) => {
    const txt = (cell && typeof cell === 'object') ? cell.t : cell;
    const bold = isHeader || (cell && typeof cell === 'object' && cell.b);
    const ital = cell && typeof cell === 'object' && cell.i;
    const mono = cell && typeof cell === 'object' && cell.code;
    return new TableCell({
      width: { size: 0, type: WidthType.DXA },
      shading: shade ? { type: ShadingType.CLEAR, fill: shade, color: 'auto' } : undefined,
      margins: { top: 60, bottom: 60, left: 100, right: 100 },
      children: String(txt).split('\n').map((line, i) => new Paragraph({
        spacing: { after: 0, line: 250 },
        children: [new TextRun({
          text: line, bold, italics: ital,
          font: mono ? 'Consolas' : undefined,
          size: mono ? 17 : (opts.small ? 18 : 19)
        })]
      }))
    });
  };
  const trs = [];
  if (header) {
    trs.push(new TableRow({
      tableHeader: true,
      children: header.map((c, i) => {
        const cell = mk(c, true, HDR_BG);
        cell.options.width = { size: widths[i], type: WidthType.DXA };
        return cell;
      })
    }));
  }
  rows.forEach((r, ri) => {
    trs.push(new TableRow({
      children: r.map((c, i) => {
        const cell = mk(c, false, (ri % 2 === 1) ? ALT_BG : undefined);
        cell.options.width = { size: widths[i], type: WidthType.DXA };
        return cell;
      })
    }));
  });
  return new Table({
    columnWidths: widths,
    width: { size: CONTENT, type: WidthType.DXA },
    rows: trs
  });
}

const SPACER = (h) => new Paragraph({ spacing: { after: h || 160 }, children: [] });

// TODO / gap block — shaded, bordered, clearly not final prose
function TODO(title, lines) {
  const border = { style: BorderStyle.SINGLE, size: 8, color: TODO_BORDER };
  const cell = new TableCell({
    width: { size: CONTENT, type: WidthType.DXA },
    shading: { type: ShadingType.CLEAR, fill: TODO_BG, color: 'auto' },
    margins: { top: 140, bottom: 140, left: 160, right: 160 },
    borders: { top: border, bottom: border, left: border, right: border },
    children: [
      new Paragraph({
        spacing: { after: 100 },
        children: [new TextRun({ text: 'OUTSTANDING — ' + title, bold: true, color: '7F6000', size: 20 })]
      }),
      ...lines.map(l => new Paragraph({
        spacing: { after: 70, line: 260 },
        children: Array.isArray(l)
          ? l.map(r => new TextRun({ text: r[0], bold: r[1] && r[1].b, italics: r[1] && r[1].i,
              font: r[1] && r[1].code ? 'Consolas' : undefined, size: r[1] && r[1].code ? 18 : 19 }))
          : [new TextRun({ text: l, size: 19 })]
      }))
    ]
  });
  return new Table({
    columnWidths: [CONTENT],
    width: { size: CONTENT, type: WidthType.DXA },
    rows: [new TableRow({ children: [cell] })]
  });
}

const doc_children = [];
const add = (...xs) => xs.forEach(x => doc_children.push(x));

// Bold run-in sub-part: structures a section without entering the table of contents.
const SUB = (text) => new Paragraph({
  spacing: { before: 220, after: 100 },
  children: [new TextRun({ text, bold: true, size: 22, color: '2E5496' })]
});
const MARKS = (text) => RP([[text, { i: true }]], { after: 180 });

// ---------------------------------------------------------------- title
add(
  SPACER(1500),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 100 },
    children: [new TextRun({ text: 'Swinburne University of Technology', size: 24, color: MUTED })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 700 },
    children: [new TextRun({ text: 'School of Science, Computing and Emerging Technologies', size: 24, color: MUTED })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 160 },
    children: [new TextRun({ text: 'Assignment 3', bold: true, size: 44, color: ACCENT })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 160 },
    children: [new TextRun({ text: 'Object Design Implementation and Reflection', bold: true, size: 36, color: ACCENT })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 700 },
    children: [new TextRun({ text: 'Smart Fleet Management System (SmartFM) — ABC-Trans Logistics', size: 26 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 120 },
    children: [new TextRun({ text: 'SWE30003 Software Architectures and Design', bold: true, size: 24 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 600 },
    children: [new TextRun({ text: 'Semester May 2026', size: 24 })] })
);
add(TBL(['Name', 'Student ID'], [
  ['Hoang Huu Hoan', '105732188'],
  ['Nguyen Van Tuan Kiet', '104772099'],
  ['Giap Hoang Gia Khanh', '104989475']
], [5026, 4000]));
add(
  SPACER(600),
  new Paragraph({ alignment: AlignmentType.CENTER,
    children: [new TextRun({ text: 'Lecturer: Dr Le Minh Duc          Tutorial: ____________________', size: 22, color: MUTED })] }),
  new Paragraph({ children: [new PageBreak()] })
);

add(
  H1('Contents', { before: 0 }),
  P('This table of contents is a field. In Word, select all (Ctrl+A) and press F9, then choose “Update entire table”, to populate the page numbers.', { i: true, color: MUTED, after: 200 }),
  new TableOfContents('Contents', { hyperlink: true, headingStyleRange: '1-3' })
);

// ======================================================================
// 1. INTRODUCTION
// ======================================================================
add(H1('1.  Introduction', { pageBreak: true, before: 0 }));

add(P('This document reports the detailed object-oriented design and implementation of the Smart Fleet Management System (SmartFM) for ABC-Trans Logistics, and reflects on the initial high-level design produced in Assignment 2. It covers the detailed design and the justification of every change and non-change made to the Assignment 2 design (section 3); a discussion of the quality of that design, together with the architecture style of the resulting system (section 4); the implementation, its coding standard, how it is set up and run, and the testing and demonstration evidence (section 5); and the lessons drawn from the exercise (section 6). The Assignment 2 submission is attached as an appendix and is the baseline against which sections 3 and 4 are written.'));

add(P('Assignment 2 produced a deliberately high-level, Responsibility-Driven object design: twenty-six candidate classes — fourteen normal, five control and seven data-holder — described by CRC cards and a domain class diagram, with no attributes and no method signatures, and with user-interface and database design explicitly out of scope by its own assumption A10. This document reports what happened when that design was refined into one suitable for direct implementation, and then implemented.'));

add(H2('1.1  Scope of the implementation'));

add(P('The specification permits a partial implementation provided that at least four areas of business operation are covered fully and stated clearly. The four areas implemented are those below. They correspond one to one with the four verification scenarios of the Assignment 2 design, which keeps the implementation traceable to the design it came from.'));

add(TBL(['#', 'Area', 'Covered end to end', 'Coordinating class'], [
  ['BA1', 'Order and Quotation', 'Request a quotation, place an order, amend or cancel it, confirm it, raise an invoice', 'OrderController'],
  ['BA2', 'Vehicle and Driver Assignment', 'Find available resources, propose an assignment, approve or reject it, create the shipment, record tracking updates', 'AssignmentController'],
  ['BA3', 'Payment and Invoicing', 'List outstanding invoices, settle by cash or card in full or in part, issue a receipt', 'PaymentController'],
  ['BA4', 'Reporting and Statistics', 'Dashboard summary; shipment, resource-utilisation and financial reports over a chosen period', 'ReportingController']
], [560, 1900, 4566, 2000]));

add(SPACER(140));
add(P('The specification also requires the dependency between the chosen areas to be considered, so that each remains fully functional despite it. The areas exchange data through stored state rather than through direct calls: the payment area reads invoices from their store rather than calling the order controller, and the reporting area reads shipments, assignments and payments from theirs. No area calls another area’s controller, and that rule is checked automatically. The seeded dataset contains confirmed orders, invoices, a payment and a completed shipment, so each area can be exercised on its own even where its input would normally be produced by another. This arrangement is discussed as an architectural property in §4.5.'));

add(P('Two simplifications are taken, both permitted by the specification. Payment is simulated: the payment mechanisms validate their details and return a confirmation message and a reference, and no external system is contacted. Persistence uses files rather than a database.'));

add(P('Everything outside the four areas is out of scope for the implementation, and is neither claimed nor demonstrated. The domain model, however, is complete: all twenty-six Assignment 2 classes exist in the code, so the areas that were not built are not blocked by a missing abstraction.'));

// ======================================================================
// 2. SUMMARY OF DESIGN REVISION
// ======================================================================
add(H1('2.  Summary of Design Revision', { pageBreak: true, before: 0 }));

add(P('The revision divides into three kinds of work, and they are distinguished throughout section 3 because only the third represents a defect in the original design.'));

add(...NUMS([
  [['Refinement. ', { b: true }], ['Every retained class was given attributes with types, method signatures and explicit multiplicities. Assignment 2 omitted these by instruction, so supplying them is the expected progression from a high-level to a detailed design rather than a correction of it.', {}]],
  [['Extension. ', { b: true }], ['The two layers Assignment 2 placed out of scope — persistence and the user interface — were designed and built, together with a cross-cutting core supplying validation, an error taxonomy, identity allocation and session management, which neither layer can do without.', {}]],
  [['Correction. ', { b: true }], ['A small number of Assignment 2 decisions did not survive contact with the implementation. Each is identified in §3.2 and §3.3, and each is justified.', {}]]
]));

add(P('One rule governed the work: the Assignment 2 model is the baseline and is preserved unless the implementation demonstrated a concrete defect. Preserving a decision under pressure is itself a design decision, so the decisions that were reconsidered and deliberately kept are reported alongside those that changed.'));

add(SUB('The headline result'));
add(P('All twenty-six Assignment 2 classes are present in the implementation. None was removed, none was merged, and none was split. The class model needed no repair. What changed is not which abstractions exist, but how several of the relationships between them are realised and where a handful of responsibilities live. That distinction organises section 3: §3.2 reports on the classes, §3.3 on the responsibilities and collaborators, and §3.4 on the runtime behaviour.'));

add(TBL(['Category', 'Assignment 2', 'Detailed design', 'Net change'], [
  ['Normal classes', '14', '14', 'none — all retained'],
  ['Control classes', '5', '5', 'none — all retained'],
  ['Data-holder classes', '7', '7', 'all retained, but reclassified as value objects with behaviour — §3.2'],
  ['Domain base and result types', '0', '2', 'added — Entity, PaymentResult — §3.2'],
  ['Persistence classes', '0 — out of scope', '3', 'added — §3.2'],
  ['Enumerations', '0 — values named in prose', '10, over a shared base', 'added — §3.2'],
  ['Cross-cutting core classes', '0', '10', 'added — §3.2'],
  ['Presentation modules', '0 — out of scope', '6 route modules, 18 templates', 'added — §3.2'],
  ['Classes removed', '—', '0', 'no Assignment 2 abstraction was discarded']
], [2300, 2400, 2200, 2126]));

add(SPACER(140));
add(SUB('Where the changes fall'));
add(TBL(['Kind of change', 'Count', 'Reported in'], [
  ['Classes added', '26 classes, plus 6 route modules and 18 templates', '§3.2'],
  ['Classes removed, merged or split', '0', '§3.2'],
  ['Classes reclassified', '7 value objects, of which 1 became part of another class', '§3.2'],
  ['Abstractions considered and deliberately not added', '7', '§3.2'],
  ['Responsibilities removed', '1', '§3.3.1'],
  ['Responsibilities that existed on paper but not in code', '4 classes affected', '§3.3.2'],
  ['Responsibilities relocated to a different class', '3', '§3.3.3'],
  ['Responsibilities kept but given a concrete rule the design did not state', '4', '§3.3.4'],
  ['Responsibilities added beyond Assignment 2', '5', '§3.3.5'],
  ['Changes to the bootstrap process', '5', '§3.4.1'],
  ['Changes to the interaction scenarios', '2 common, plus 4 scenario-specific sets', '§3.4.2']
], [4200, 2400, 2426], { small: true }));

add(SPACER(160));
add(SUB('Feedback received on the Assignment 2 design'));
add(P('The Assignment 2 submission was returned with written feedback. The comments bearing on the design itself, as distinct from those on the writing, are answered as follows. Each is either corrected in the detailed design, or retained with a reason.'));
add(TBL(['Comment on Assignment 2', 'Response in the detailed design', 'Where'], [
  ['Assumptions A2 to A8 are domain rules, not assumptions', 'Accepted. They are treated as rules the system enforces rather than conditions it presumes, and each is now enforced at a named point in the design.', '§3.3.4'],
  ['VehicleType should be part of Vehicle', 'Corrected. It is no longer a standalone abstraction; it is an immutable value held by Vehicle, and the vehicle delegates its capacity check to it.', '§3.2'],
  ['Cargo, Schedule and Report are not data holders — they carry behaviour', 'Corrected. All seven are reclassified as value objects with behaviour, and the behaviour each carries is listed.', '§3.1, §3.2'],
  ['The compositions Order–Cargo and Shipment–Schedule / TrackingUpdate are wrong', 'Corrected. Values with no identity of their own are shown as typed attributes of the owning class, not as composed objects joined by a composition diamond.', '§3.1, §3.2'],
  ['“Resolves the many-to-many” is not a valid justification, as object-oriented design handles that', 'Accepted. The class is retained but the justification is replaced: an assignment is an abstraction with its own state, lifecycle and guarded transitions.', '§3.3, §4.1'],
  ['Branch responsibility “process shipment orders” is incorrect', 'Corrected. Branch holds no order-processing responsibility; the workflow belongs to the controller.', '§3.3.3'],
  ['Several collaborators do not appear as associations in the diagram', 'Corrected. The collaborations that had no counterpart were the derived ones, and they no longer exist; every association drawn now corresponds to a reference in the code.', '§3.3.2'],
  ['The bootstrap process needs a diagram', 'Accepted. A bootstrap diagram is supplied in addition to the narrative.', '§3.4.1'],
  ['SmartFMSystem and the control classes are not relevant at a high-level design stage', 'Accepted for that stage. At detailed design they become central: the root object is the composition root that wires the system, and the four controllers are where the business workflows live.', '§3.1, §3.3.5'],
  ['Quotation and Order could be combined', 'Retained as separate, with a reason the implementation supplied.', '§3.2'],
  ['Shipment: explore further classes such as Itinerary and Route', 'Retained without them, with a reason.', '§3.2'],
  ['Report is too generic', 'Retained as one parameterised class. Recorded as an open item rather than defended.', '§6.3'],
  ['User account with roles is too narrow a simplification', 'Retained. Recorded as a known limitation rather than defended.', '§6.3'],
  ['Database is better described as not a concern at this stage than as out of scope', 'Accepted, and the distinction matters: what was deferred was the storage decision, not the constraints storage imposes.', '§4.2']
], [2700, 4626, 1700], { small: true }));

// ======================================================================
// 3. DETAILED DESIGN
// ======================================================================
add(H1('3.  Detailed Design', { pageBreak: true, before: 0 }));
add(MARKS('Marking guideline: detailed object-oriented design with detailed description, including justification, of any refinements, extensions, changes and non-changes made to the original design from Assignment 2 — 30 points. The three sections that follow the class diagram carry the headings the specification requires: the class level, the level of responsibilities and collaborators, and the dynamic aspects, meaning the bootstrap process and the interaction scenarios.'));

// ------------------------------------------------------------- 3.1
add(H2('3.1  Final detailed class diagram'));

add(P('The final model is presented as two complementary class diagrams so that each remains readable when printed, as the specification requires. The first covers the domain layer; the second covers the control, persistence and presentation layers.'));

add(TODO('Figures 1 and 2 — render and insert the class diagrams', [
  [['Sources exist and are current: ', {}], ['docs/diagrams/D1a_domain_class_diagram.puml', { code: true }], [' and ', {}], ['docs/diagrams/D1b_infrastructure_class_diagram.puml', { code: true }], ['.', {}]],
  'Render with PlantUML, export at a resolution that stays legible when printed, and insert here as Figure 1 (domain) and Figure 2 (control, persistence and presentation).',
  'Check before inserting: every association end carries a multiplicity; visibility markers are present on attributes and operations; the generalisations PaymentMethod → CashPayment / CardPayment and Repository[T] → JsonRepository are drawn; and every association shown is one for which a corresponding reference exists in the code, so that the diagram and the responsibilities cannot disagree.',
  'Do NOT draw the value objects as separate boxes joined by composition diamonds. The Assignment 2 diagram drew Order–Cargo and Shipment–Schedule / TrackingUpdate as compositions and that was marked incorrect. In the detailed design they are immutable value types, so they appear as typed attributes on the owning class — cargo : Cargo, schedule : Schedule, tracking_updates : list[TrackingUpdate] — with the value types themselves shown once in a separate «value object» block. This is the correction described in §3.2.',
  'Owner: Member A.'
]));

add(SUB('Structure of the model'));
add(P('The classes are arranged in four layers plus a cross-cutting core, with dependencies pointing inward only. The domain layer imports nothing from any other layer and nothing from the web framework.'));
add(TBL(['Layer', 'Package', 'Contents'], [
  ['Presentation', 'smartfm/api, smartfm/web', 'Six route modules — one per business area, plus authentication and the dashboard — and eighteen templates'],
  ['Application', 'smartfm/services', 'SmartFMSystem and the four use-case controllers'],
  ['Domain', 'smartfm/domain', 'Entity base, eleven aggregate roots, seven value objects, ten enumerations, the PaymentMethod family'],
  ['Infrastructure', 'smartfm/persistence', 'Repository[T], JsonRepository, SeedLoader'],
  ['Cross-cutting', 'smartfm/core', 'Validator, the DomainError hierarchy, IdGenerator, SessionManager, the Serializable protocol'],
  ['Bootstrap', 'smartfm/app.py, config.py, wsgi.py', 'Application factory, configuration, route registration, error handlers']
], [1500, 2200, 5326]));

add(SUB('Aggregate roots — attributes and operations'));
add(P('Eleven classes have their own identity and their own persistent store. The Entity abstract base supplies identity semantics — equality and hashing by identifier rather than by field values — and declares the serialization contract. Attribute names are exactly those in the implementation.'));
add(TBL(['Class', 'Attributes', 'Public operations'], [
  ['Customer', '− id : str\n− company_name : str\n− contact_name : str\n− email : str\n− phone : str\n− address : Address', '+ update_contact_details(contact_name, email, phone)\n+ to_dict() / from_dict()'],
  ['UserAccount', '− id : str\n− username : str\n− full_name : str\n− role : Role\n− branch_id : str\n− password_hash : str', '+ create(...) «factory»\n+ verify_password(password) : bool\n+ can_approve_assignments : bool\n+ can_view_reports : bool'],
  ['Branch', '− id : str\n− name : str\n− address : Address\n− phone : str\n− is_head_office : bool', '+ to_dict() / from_dict()'],
  ['Vehicle', '− id : str\n− registration_number : str\n− branch_id : str\n− vehicle_type : VehicleType\n− status : VehicleStatus', '+ is_available : bool\n+ can_carry(cargo) : bool\n+ reserve()\n+ release()\n+ send_to_maintenance()'],
  ['Driver', '− id : str\n− full_name : str\n− licence_number : str\n− branch_id : str\n− phone : str\n− status : DriverStatus', '+ is_available : bool\n+ reserve()\n+ release()'],
  ['Quotation', '− id : str\n− customer_id : str\n− cargo : Cargo\n− vehicle_type : VehicleType\n− estimated_cost_vnd : float\n− created_at : datetime\n− valid_until : datetime', '+ create(...) «factory»\n+ calculate_estimated_cost(cargo, vehicle_type) : float\n+ is_valid_at(moment) : bool'],
  ['Order', '− id : str\n− customer_id : str\n− branch_id : str\n− cargo : Cargo\n− pickup_address : Address\n− delivery_address : Address\n− created_at : datetime\n− quotation_id : str | None\n− invoice_id : str | None\n− handled_by_user_id : str | None\n− status : OrderStatus', '+ is_cancellable : bool\n+ attach_quotation(quotation_id)\n+ confirm(invoice_id)\n+ mark_assigned()\n+ mark_in_transit()\n+ mark_delivered()\n+ cancel()\n+ update_cargo(cargo)\n− _transition_to(target)'],
  ['Invoice', '− id : str\n− order_id : str\n− customer_id : str\n− billed_amount_vnd : float\n− amount_paid_vnd : float\n− issued_at : datetime\n− status : InvoiceStatus', '+ balance_vnd : float «derived»\n+ is_settled : bool\n+ ensure_can_accept(amount_vnd)\n+ record_payment(amount_vnd)\n+ cancel()'],
  ['Payment', '− id : str\n− invoice_id : str\n− amount_vnd : float\n− method_type : PaymentMethodType\n− created_at : datetime\n− status : PaymentStatus\n− reference : str\n− message : str\n− receipt : Receipt | None', '+ process_with(method, now)\n+ is_successful : bool'],
  ['VehicleAssignment', '− id : str\n− order_id : str\n− vehicle_id : str\n− driver_id : str\n− requested_by_user_id : str\n− requested_at : datetime\n− status : AssignmentStatus\n− approved_by_user_id : str | None\n− decided_at : datetime | None\n− rejection_reason : str', '+ is_approved : bool\n+ is_pending : bool\n+ approve(approver, now)\n+ reject(approver, reason, now)\n− _require_pending(action)'],
  ['Shipment', '− id : str\n− order_id : str\n− assignment_id : str\n− schedule : Schedule\n− created_at : datetime\n− status : ShipmentStatus\n− tracking_updates : list[TrackingUpdate]', '+ tracking_updates : tuple «read-only»\n+ latest_update : TrackingUpdate | None\n+ add_tracking_update(status, location, remarks, now)\n+ is_delivered : bool']
], [1700, 3500, 3826], { small: true }));

add(SPACER(140));
add(RP([
  ['Two structural points follow from the table. Every cross-aggregate reference is an identifier — ', {}],
  [['order_id', { code: true }], [', ', {}], ['vehicle_id', { code: true }], [', ', {}], ['customer_id', { code: true }]],
  [' — and never an embedded object. Everything else an aggregate holds is an immutable value, and it is held as a typed attribute rather than as a composed object with its own identity: this is why the class diagram shows cargo, schedule and tracking updates as attributes of their owner rather than as separate classes joined by a composition diamond. The Assignment 2 diagram drew those relationships as compositions, which was incorrect for values that have no identity of their own; §3.2 records the correction. The reasoning behind the identifier references is in §3.3.2.', {}]
]));

add(SUB('Value objects and enumerations'));
add(P('All seven classes Assignment 2 listed as data holders are realised as immutable value objects: compared by value, validated on construction, and — importantly — carrying behaviour. The data-holder label was too weak, and the detailed design corrects it. A cargo computes its own total weight and volume; a vehicle type decides whether it can carry a given cargo; a schedule computes its duration and refuses a delivery earlier than its pickup; an address renders itself as a single line; a report titles itself. These are not struct-like records, and §3.2 records the reclassification as a change at the class level.'));
add(P('Immutability is what makes it safe to hold them as attributes of an aggregate and to return them from a store without copying, and it is why they are not drawn as composed objects with their own identity.'));
add(TBL(['Value object', 'Attributes', 'Behaviour'], [
  ['Address', 'street, ward, district, city, province, postcode, country', 'single_line : str'],
  ['Cargo', 'description, weight_kg, volume_m3, quantity, fragile, hazardous, requires_refrigeration', 'total_weight_kg, total_volume_m3'],
  ['VehicleType', 'code, name, max_payload_kg, max_volume_m3, refrigerated, base_rate_vnd', 'can_carry(cargo) : bool'],
  ['Schedule', 'pickup_at, delivery_at', 'duration_hours : float; rejects a delivery earlier than its pickup'],
  ['TrackingUpdate', 'recorded_at, status, location, remarks', '—'],
  ['Receipt', 'receipt_id, payment_id, invoice_id, amount_vnd, method_label, issued_at, message', '—'],
  ['Report', 'report_type, period_start, period_end, generated_at, rows, totals', 'title : str']
], [1500, 4600, 2926], { small: true }));

add(SPACER(140));
add(P('Ten enumerations were added over a shared abstract base. Assignment 2 correctly modelled status as an attribute value rather than as a class; the detailed design gives those values a name and a type, which refines the original decision rather than reversing it. The shared base validates untrusted input at the boundary, so an invalid status submitted from a form is refused with a message naming the field rather than propagating as a bad string.'));
add(TBL(['Enumeration', 'Members'], [
  ['Role', 'BRANCH_STAFF, FLEET_MANAGER, BRANCH_MANAGER, HEAD_OFFICE_MANAGER, ADMINISTRATOR'],
  ['OrderStatus', 'DRAFT, QUOTED, CONFIRMED, ASSIGNED, IN_TRANSIT, DELIVERED, CANCELLED'],
  ['InvoiceStatus', 'UNPAID, PARTIALLY_PAID, PAID, CANCELLED'],
  ['PaymentStatus', 'PENDING, COMPLETED, FAILED'],
  ['PaymentMethodType', 'CASH, CARD'],
  ['AssignmentStatus', 'PENDING_APPROVAL, APPROVED, REJECTED'],
  ['ShipmentStatus', 'SCHEDULED, PICKED_UP, IN_TRANSIT, DELIVERED, CANCELLED'],
  ['VehicleStatus', 'AVAILABLE, ASSIGNED, MAINTENANCE'],
  ['DriverStatus', 'AVAILABLE, ASSIGNED, OFF_DUTY'],
  ['ReportType', 'SHIPMENT, RESOURCE_UTILISATION, FINANCIAL'],
  ['CodedEnum «abstract»', 'Shared base supplying parse(value, field), which validates untrusted input, and a human-readable label']
], [2200, 6826], { small: true }));

add(SUB('The payment mechanisms'));
add(RP([
  ['This part of the Assignment 2 design was carried into the implementation unaltered. ', {}],
  [['PaymentMethod', { code: true }], [' is abstract and declares ', {}], ['method_type', { code: true }], [', ', {}]],
  [['validate_details()', { code: true }], [' and ', {}], ['process(amount_vnd, reference)', { code: true }], ['. ', {}]],
  [['CashPayment', { code: true }], [' and ', {}], ['CardPayment', { code: true }], [' implement it, each returning an immutable ', {}]],
  [['PaymentResult', { code: true }], [' carrying a success flag, a reference and a message. The controller is the single point at which a concrete mechanism is created, so that choice appears once rather than as conditional logic spread across ', {}]],
  [['Payment', { code: true }], [' and ', {}], ['Invoice', { code: true }], ['. Adding a third mechanism means adding one class and one branch in that one place.', {}]]
]));

add(SUB('Persistence design'));
add(P('The specification allows persistence to be added as part of the detailed design, and to use files in place of a database. It is designed in an object-oriented manner rather than as a data model: the domain declares the abstraction and the infrastructure conforms to it, so the dependency is inverted.'));
add(RP([
  [['Repository[T]', { code: true }], [' is generic and abstract, declaring ', {}], ['add', { code: true }], [', ', {}]],
  [['get', { code: true }], [', ', {}], ['update', { code: true }], [', ', {}], ['delete', { code: true }], [' and ', {}]],
  [['list_all', { code: true }], [', and supplying ', {}], ['get_or_raise', { code: true }], [', ', {}]],
  [['find(predicate)', { code: true }], [', ', {}], ['find_one(predicate)', { code: true }], [' and ', {}], ['count', { code: true }]],
  [[' on top of them. ', {}], ['JsonRepository', { code: true }], [' implements it over a file, writing atomically. ', {}]],
  ['SeedLoader', { code: true }],
  [' copies a committed demonstration dataset into a writable store on first boot, so the fixture is never corrupted by use and the store can be restored to a known state.', {}]
]));
add(P('There is one store per aggregate root, and exactly one class in the system names the concrete implementation. Replacing files with a database means adding one implementation and changing eleven lines in that one class; no entity, controller, route or template is affected.'));

add(SUB('User-interface design'));
add(P('The specification allows a user-interface design to be added, requires input fields to be labelled clearly, and requires appropriate validation of inputs. The interface is a server-rendered web application. Each business area has one route module and its own screens, so the presentation seam follows the same boundaries as the controllers.'));
add(TBL(['Business area', 'Screens'], [
  ['Authentication and dashboard', 'Sign-in; dashboard with summary figures and navigation to the four areas'],
  ['BA1 Order and Quotation', 'Quotation form; order list; new-order form; order detail; amend-cargo form'],
  ['BA2 Assignment', 'Assignment queue; assign-resources form; approval form; shipment detail with tracking'],
  ['BA3 Payment', 'Outstanding-invoice list; invoice detail; payment form; receipt'],
  ['BA4 Reporting', 'Report screen with period selection and the three report types']
], [2400, 6626]));
add(SPACER(120));
add(P('Every input field carries a visible label. Input is converted and checked at the presentation boundary before any controller is entered, and a refused value is reported against the field that caused it while the rest of the user’s input is preserved on the form, so that a correction does not mean re-typing everything.'));

add(SUB('Application and cross-cutting classes'));
add(RP([
  ['SmartFMSystem', { code: true }],
  [' constructs the eleven stores and injects itself into the four controllers, so all wiring appears in one place. The controllers keep the boundaries Assignment 2 gave them:', {}]
]));
add(TBL(['Controller', 'Public operations'], [
  ['OrderController', 'request_quotation · find_or_create_customer · place_order · confirm_order · update_order_cargo · cancel_order · get_order · list_orders · list_confirmed_unassigned'],
  ['AssignmentController', 'find_available_vehicles · find_available_drivers · create_assignment · approve_assignment · reject_assignment · record_tracking_update · get_assignment · list_pending_approvals · get_shipment_for_order · list_shipments'],
  ['PaymentController', 'create_payment_method · process_payment · get_invoice · list_outstanding_invoices · list_all_invoices · list_payments_for_invoice · get_payment · get_receipt'],
  ['ReportingController', 'shipment_report · resource_utilisation_report · financial_report · dashboard_summary']
], [2100, 6926], { small: true }));
add(SPACER(120));
add(P('The cross-cutting core supplies what the added layers require and Assignment 2 had no reason to model: Validator, with twelve typed validation methods that each name the offending field; a DomainError hierarchy of six exception classes, each carrying the response status appropriate to it; IdGenerator for identifier allocation; SessionManager for authentication state; and the Serializable protocol to which the store abstraction is bound.'));

// ------------------------------------------------------------- 3.2
add(H2('3.2  Changes and non-changes at the class level', { pageBreak: true }));

add(P('No Assignment 2 class was removed, renamed, merged or split. Every change at the class level is an addition, and every addition belongs either to a layer Assignment 2 explicitly placed out of scope or to a mechanism the implementation could not do without.'));

add(SUB('Classes retained'));
add(TBL(['Assignment 2 category', 'Classes', 'Outcome'], [
  ['Normal', 'Customer, Order, Quotation, Shipment, VehicleAssignment, Vehicle, Driver, Branch, Invoice, Payment, PaymentMethod, CashPayment, CardPayment, UserAccount', 'All fourteen retained. Refined with attributes and operations; several had responsibilities reassigned, which is reported in §3.3, but none changed identity.'],
  ['Control', 'SmartFMSystem, OrderController, AssignmentController, PaymentController, ReportingController', 'All five retained with their original boundaries. SmartFMSystem gained the wiring role (§3.3.5) and lost request routing (§3.3.1).'],
  ['Data holder', 'Cargo, VehicleType, Schedule, TrackingUpdate, Receipt, Address, Report', 'All seven retained, but reclassified — see below. They are value objects with behaviour, not struct-like data holders, and VehicleType is now part of Vehicle rather than a standalone abstraction.']
], [1700, 4400, 2926], { small: true }));
add(SPACER(120));
add(P('That the class list survived intact is a non-change in itself, and the reason it survived is that the classes were identified correctly in the first place. This is discussed further in §4.1.'));

add(SUB('Classes added, and the justification for each'));
add(TBL(['Added', 'Assignment 2 position', 'Justification'], [
  [{ t: 'Entity «abstract»', b: true }, 'Not modelled', 'Eleven classes needed the same identity semantics — equality and hashing by identifier, so that a reloaded object equals the one it replaces — and the same serialization contract. Without a base class the rule would be restated eleven times.'],
  [{ t: 'Repository[T] «abstract», JsonRepository, SeedLoader', b: true }, 'Database discarded; persistence out of scope', 'Assignment 3 requires persistent storage. Declaring the abstraction in the domain and implementing it in the infrastructure keeps the domain independent of the storage mechanism, which the specification deliberately leaves open by permitting files in place of a database.'],
  [{ t: 'Ten enumerations and the CodedEnum base', b: true }, 'Status modelled as an attribute value', 'Names and types for values Assignment 2 described only in prose. The shared base validates untrusted input at the boundary, which supports the specification’s requirement for appropriate validation of inputs.'],
  [{ t: 'Validator', b: true }, 'Not modelled — no user interface in scope', 'Twelve typed methods each name the offending field, so the same rule produces the same message on every screen rather than being restated per form.'],
  [{ t: 'DomainError and five subclasses', b: true }, 'Not modelled', 'Nothing in Assignment 2 describes what happens when a request is refused. Each subclass carries its own response status, so one handler translates every expected failure and no route invents its own behaviour.'],
  [{ t: 'IdGenerator', b: true }, 'CRC cards state “knows its ID”; nothing allocates one', 'Identifiers must remain unique across restarts. The generator observes every identifier loaded at start-up and allocates above the highest seen.'],
  [{ t: 'SessionManager', b: true }, 'Single responsibility “authenticate a user login”', 'A web application is stateless between requests, so the authenticated identity must be stored and re-established on each request.'],
  [{ t: 'Serializable «protocol»', b: true }, 'Not modelled', 'Binds the store abstraction to the guarantee that an entity can convert itself to and from a plain dictionary, without the domain depending on the persistence layer.'],
  [{ t: 'PaymentResult', b: true }, 'Not modelled', 'A payment outcome carries three facts — success, reference and message. Returning them as an immutable object keeps the payment mechanism free of side effects on the objects that call it.'],
  [{ t: 'Six route modules and eighteen templates', b: true }, 'User-interface classes discarded', 'The specification requires a user interface with clearly labelled inputs and validation. One route module per business area keeps the presentation seam aligned with the areas.'],
  [{ t: 'Application factory and configuration classes', b: true }, 'Bootstrap described narratively', 'A runnable application needs an explicit entry point, a configuration per environment, and one place where the route modules and error handlers are registered.']
], [2100, 2100, 4826], { small: true }));

add(SUB('Classes reclassified'));
add(P('Two changes at the class level are neither additions nor removals: a class changed category, and a group of classes changed what kind of thing they are. Both correct a classification Assignment 2 got wrong.'));
add(TBL(['Class', 'Assignment 2', 'Detailed design', 'Justification'], [
  [{ t: 'VehicleType', b: true }, 'A standalone data-holder class, listed alongside Cargo and Address', 'An immutable value held by Vehicle', 'A vehicle type has no existence independent of the vehicles that are of that type, and nothing refers to one on its own. Making it part of Vehicle also puts the capacity rule where it belongs: the vehicle answers whether it can carry a cargo by asking its type, so the rule is stated once and both classes stay cohesive.'],
  [{ t: 'Cargo, Schedule, Report, Address, VehicleType, TrackingUpdate, Receipt', b: true }, 'Data-holder classes — struct-like, described as data-structure definitions rather than normal classes', 'Value objects: immutable, compared by value, validated on construction, and carrying behaviour', 'The data-holder label understated them. A cargo computes its total weight and volume; a schedule computes its duration and refuses a delivery earlier than its pickup; a vehicle type decides whether it can carry a cargo; an address renders itself; a report titles itself. A class that owns a rule about its own data is not a data structure. The distinction Assignment 2 drew — between things with identity and things that are values — was right; the conclusion that values therefore hold no behaviour was not.']
], [1700, 2400, 1800, 3126], { small: true }));

add(SUB('Classes deliberately not added — justified non-changes'));
add(P('Each of the following was reconsidered during the detailed design and implementation and deliberately left out.'));
add(TBL(['Not added', 'The case for it', 'Why it was refused'], [
  [{ t: 'PricingStrategy', b: true }, 'The Strategy pattern is already used for payment, and cost calculation is real business logic.', 'Strategy is warranted when a family of interchangeable algorithms must vary independently of its client. SmartFM has one pricing rule and the case study identifies no second one, so the abstraction would have a single implementation. Quotation already holds the cargo and the vehicle type, which are the only inputs the formula needs, so it is the correct owner. The formula is one cohesive method and could be extracted later as a local change.'],
  [{ t: 'State classes for Order and Shipment', b: true }, 'Both entities have multi-step lifecycles, now made explicit by the enumerations.', 'Assignment 2 deferred State as premature and the implementation upheld that judgement. The pattern would require roughly eleven classes to express what four guard clauses express against a lifecycle that is fixed and simple. Each lifecycle entity instead owns guarded transition methods, so the entity enforces its own invariant and no controller can drive it into an illegal state (§3.3.4).'],
  [{ t: 'Observer for tracking notifications', b: true }, 'Customers want to be told when a shipment moves.', 'Assignment 2 deferred it, and the implementation created no second observer. Tracking updates are appended to the shipment and read on demand; with one consumer, an event mechanism would add indirection with no subscriber to justify it.'],
  [{ t: 'Person superclass', b: true }, 'Customer, Driver and UserAccount all carry a name and contact details.', 'Assignment 2 discarded it and the implementation confirmed the judgement. The three have different identity, different lifecycles and no shared behaviour, so the parent would carry data and nothing else while coupling three unrelated aggregates to one class.'],
  [{ t: 'A subclass per staff role', b: true }, 'Five roles with different permissions.', 'Roles remain data on UserAccount. The whole difference between them reduces to two boolean predicates derived from the Role enumeration. Five subclasses would carry no behaviour a predicate does not, and a user changing role would mean changing class.'],
  [{ t: 'Itinerary and Route', b: true }, 'A shipment travels somewhere, so its journey could be modelled as a planned route made of legs.', 'Nothing in the case study or the Assignment 1 specification asks for route planning, and no requirement consumes a route. Tracking is a sequence of point-in-time observations — where the shipment was, when, and with what remark — not a plan against which progress is measured, and that is what TrackingUpdate captures. The same silence is why the pricing formula takes no distance input (§3.3.4). Adding an itinerary would mean inventing both the abstraction and the requirement it serves; if a routing requirement appears, the tracking updates already record the ground truth a route would be compared against.'],
  [{ t: 'Database class, user-interface and menu classes, Guest Customer, Inventory or Fleet', b: true }, 'All four appear on the Assignment 2 discarded list.', 'All four remain discarded, for the reasons Assignment 2 gave. Persistence is realised as a store abstraction rather than a Database class; the user interface is route modules and templates rather than Menu classes; a guest is still an access state; and vehicle and driver collections are queries rather than an Inventory class.']
], [1700, 2700, 4626], { small: true }));

add(SUB('Classes removed'));
add(P('None. No Assignment 2 abstraction proved unnecessary, redundant or wrong at the class level.'));

add(SUB('Classes not merged'));
add(P('One merge was proposed and refused. Quotation and Order overlap — both reference a customer and both hold the cargo — which invites combining them into a single class with a status that begins at “quoted”.'));
add(P('The implementation supplied the argument against it. A quotation is a priced offer with an expiry: it records what was quoted, for what cargo, at what price, and until when. An order is a commitment with a branch, two addresses, a lifecycle and an invoice. The two are separable in time — a quotation may expire unused, and an order may be placed without one — but the decisive point is what happens when the cargo changes. Amending an order’s cargo invalidates the quotation it was priced from, because the price no longer describes the goods. In the implementation, amending the cargo detaches the quotation and returns the order to a draft state, so a new quotation must be obtained before it can be confirmed again. Had the two been one class, that amendment would have silently rewritten the priced offer the customer accepted, and the record of what was originally quoted would be gone.'));
add(P('The overlap is therefore real but shallow: it is a snapshot relationship, not duplication. A quotation holds the cargo as it was when the price was calculated, and an order holds the cargo as it currently stands. Those are two different facts that happen to be equal most of the time.'));

// ------------------------------------------------------------- 3.3
add(H2('3.3  Changes and non-changes to responsibilities and collaborators', { pageBreak: true }));

add(P('This is where the design changed. The classes survived; several of their responsibilities did not survive in the form Assignment 2 gave them. The changes fall into five kinds, and the sections below take them in order of how far each departs from the original design: one responsibility that had to be removed outright, a group that existed on the CRC cards but could not exist in code, two that existed but belonged to a different class, four that were kept but had to be given a rule the design never stated, and five that had no counterpart in Assignment 2 at all.'));

add(SUB('Responsibilities that survived unchanged'));
add(P('Before the changes, the non-changes. Each of the following was reconsidered under implementation pressure and kept exactly as Assignment 2 assigned it.'));
add(TBL(['Class', 'Responsibility retained', 'Why it survived'], [
  ['Quotation', 'Calculate the estimated cost, collaborating with Cargo and VehicleType', 'Quotation holds the cargo and the selected vehicle type, which are the only inputs the formula needs, so it is the right owner. The formula itself had to be invented, which is reported as a separate matter in §3.3.4.'],
  ['PaymentMethod, CashPayment, CardPayment', 'Validate details, execute processing, return a result', 'Used unaltered. The structure is unaffected by persistence, by the user interface, and by the fact that payment is simulated.'],
  ['PaymentController', 'Select and create the concrete payment method', 'The single creation point stayed exactly where Assignment 2 placed it.'],
  ['VehicleAssignment', 'Pair a vehicle with a driver and carry approval', 'It absorbed four attributes that had nowhere else to live — approval status, approver identity, decision time and rejection reason — and two operations that enforce them. It is retained because it is an abstraction in its own right with its own state and lifecycle, not because a many-to-many relationship needed resolving; object-oriented design handles that without an intermediate class.'],
  ['Order and Shipment as separate classes', 'Request as against physical execution', 'Confirmed by implementation. They have different lifecycles and different statuses, and an order may be cancelled without ever becoming a shipment.'],
  ['UserAccount', 'Role as data rather than as a class hierarchy', 'Five roles reduced to two boolean predicates.'],
  ['The four controllers', 'One controller per cohesive group of use cases', 'Adding the layers created no reason to merge or split them, and the boundaries turned out to be the boundaries along which the work divided between three people.']
], [1700, 2500, 4826], { small: true }));

// 3.3.1
add(H3('3.3.1  A responsibility that had to be removed'));
add(RP([['Assignment 2. ', { b: true }], ['SmartFMSystem: route a request to the correct controller.', {}]]));
add(P('This is the only responsibility in the Assignment 2 design that does not exist anywhere in the implementation. It was not moved and it was not renamed; it ceased to be a responsibility of the system at all.'));
add(P('In a web application the framework maps an incoming request to the handler that serves it. Retaining the responsibility would have meant writing a second router inside the application layer, dispatching on some internal request representation that would then have to be constructed from the real one — duplication with no benefit, and a component that would have to be maintained in step with the routing table it shadows. The handler now calls its controller directly.'));
add(P('It is worth being precise about the scope of the error. The rest of the SmartFMSystem CRC card was correct: a single root object that owns the four controllers, holds the authenticated user and anchors start-up survived, and its bootstrap responsibility was in fact widened (§3.3.5). What failed was one responsibility, not the class or the pattern.'));

// 3.3.2
add(H3('3.3.2  Responsibilities that existed on paper but not in code'));
add(P('Assignment 2 assigns a great deal of knowledge to its classes: a branch knows its vehicles, drivers, staff and orders; a customer knows its quotations, orders, invoices and payments; a user account knows the orders it handled and the assignments it approved; an invoice knows its payments. Every one of these is true as a statement about the business. None of them survived as a stored relationship.'));
add(P('The reason is the same in each case, and it emerged as soon as objects had to be loaded and saved rather than assumed to be in memory. Consider Branch, where the effect is largest because the diagram drew the four collections as composition. Loading one branch would transitively load most of the dataset, and saving it would rewrite most of it. Two branches referencing the same driver would hold divergent copies with no way to say which is correct. And any code holding a branch could reach a payment in four steps — branch to order to invoice to payment — which is the kind of chain the Law of Demeter warns against.'));
add(P('What changed is the realisation, not the relationship. A branch still has vehicles, and the class diagram still shows the association with its multiplicity; the collection is now a query filtered by branch identifier rather than a stored list. Branch no longer knows its vehicles — the store does. The same reasoning applies to the customer’s four collections and to the user account’s two, all of which are derivable from the other side of the relationship, and holding them as stored state would mean every write updates two objects that can then disagree.'));
add(P('Invoice is the one case where the knowledge had to be replaced rather than simply dropped, because a real rule depended on it. Assignment 2 assumption A8 allows an invoice to be settled by several payments, so the outstanding balance is the billed amount less the sum of the payments — which the invoice can no longer compute, since the payments are no longer inside it. Three options were considered. Giving Invoice a reference to the payment store was rejected because it makes a domain entity depend on the infrastructure layer, inverting the dependency the persistence design exists to protect, and makes the entity untestable without a store. Moving the balance calculation into the controller was rejected for the opposite reason: the rule is domain knowledge, and moving it out leaves the entity holding data and no behaviour. The resolution keeps the rule in the entity by having the invoice track the amount paid and derive the balance from it, with the controller recording each payment against it.'));
add(P('The trade-offs accepted are worth stating. Traversal now costs a lookup, and no compile-time check guarantees that an identifier points at a live object — the store raises an explicit not-found error rather than failing later with a null reference. And the amount paid is derived data stored redundantly, which could in principle disagree with the payment records; a test asserts that it does not.'));
add(P('The few forward references that were retained, such as an order’s reference to its invoice, are single-valued and point from the object created first to the object created later. Those are cheap to maintain and cannot become inconsistent in the way a collection can.'));
add(P('This change also resolved an internal inconsistency in the Assignment 2 document, which is worth recording because it was found by the same reasoning. Several collaborations named on the CRC cards had no corresponding association on the class diagram — a customer collaborating with its invoices, payments and shipments, a quotation collaborating widely, a tracking update collaborating with a customer. Those were precisely the derived collaborations described above. Once knowledge that is derivable stopped being modelled as a stored relationship, the discrepancy disappeared rather than being patched: every association on the detailed class diagram now corresponds to a reference that exists in the code, and every collaboration in this section is either an identifier reference or a query, both of which the diagram shows.'));

// 3.3.3
add(H3('3.3.3  Responsibilities that existed, but in the wrong class'));
add(P('Two responsibilities were correctly identified by Assignment 2 and assigned to a class that could not carry them.'));
add(RP([['Compiling statistics. ', { b: true }], ['Assignment 2 scenario 7.4 has the reporting controller ask Shipment for its activity statistics, VehicleAssignment for resource-utilisation data and Payment for its financial figures. A single shipment cannot compute an on-time percentage or a fleet utilisation rate across a period, because it does not hold the information: those figures are properties of a set of shipments over an interval, not of any member of the set. The responsibility moved to the reporting controller, which reads the stores and aggregates across the period itself. The expert for an aggregate over a collection is not a member of the collection.', {}]]));
add(P('A second reason reinforces the same move. Reaching the data through the other three controllers would couple the four business areas directly to one another, which would prevent each from being built, run and demonstrated independently — a property the specification requires when it asks that the chosen areas remain fully functional even where they depend on other areas.'));
add(RP([['Updating an invoice’s status. ', { b: true }], ['The Payment CRC card carries the responsibility of updating the invoice status, with Invoice as its collaborator. Once each is a separate aggregate with its own store, a payment cannot reach its invoice without one, and giving an entity a store inverts the dependency the persistence design protects. The rule belongs to Invoice, which is what knows what its balance is and what status follows from it; the coordination belongs to the controller, which loads both, applies the payment and saves both. Payment now delegates the transaction to its payment mechanism and reports the outcome, and touches nothing else.', {}]]));
add(RP([['Processing shipment orders. ', { b: true }], ['The Branch CRC card carries the responsibility of processing shipment orders, collaborating with Order. A branch is a place of business: it has a location, a telephone number and a standing as head office or otherwise. It does not process anything — the staff working at it do, and the workflow that sequences quotation, order, confirmation and invoice belongs to the controller that coordinates those steps. In the implementation Branch holds no such responsibility, and an order records the branch it belongs to rather than a branch holding the orders it processes. The same reasoning removed “manage vehicle availability” and “manage driver availability” from Branch: a vehicle manages its own availability through the reservation lifecycle of §3.3.4, and the controller decides which vehicle to reserve.', {}]]));
add(P('This established a rule the rest of the implementation follows, and it is the single most load-bearing consequence of the persistence layer: entities never call stores; controllers load, change and save.'));

// 3.3.4
add(H3('3.3.4  Responsibilities that had to be given a concrete rule'));
add(P('Four responsibilities were assigned to the right class and kept there, but Assignment 2 stated no rule for them. In each case the rule had to be invented, and inventing it is itself a design decision that section 4.4 counts as interpretation.'));

add(P('A related point of framing applies to this section as a whole. Assignment 2 listed a set of statements as assumptions, A1 to A10. Most of them are not assumptions at all: an assumption is something the design presumes and cannot verify, whereas these are rules the business obeys and the system is therefore obliged to enforce. Treating them as assumptions left them stated but unenforced. The detailed design treats them as rules, and each has an enforcement point.'));
add(TBL(['Assignment 2 statement', 'Kind', 'Where the detailed design enforces it'], [
  ['A2 — vehicle and driver availability is always branch-specific', 'Rule', 'Vehicle and Driver each hold a branch identifier, and resource discovery filters by branch, so an assignment cannot draw on another branch’s fleet'],
  ['A3 — roughly 50 to 100 orders per branch per day', 'Assumption', 'Genuinely an assumption. It is a load estimate, and it is what makes the single-process file store acceptable (§6.3)'],
  ['A4 — staff categories are roles of one kind of user', 'Rule', 'One UserAccount carrying a Role, with permissions derived from it as predicates'],
  ['A5 — an order and the shipment fulfilling it are distinct', 'Rule', 'Two classes with separate lifecycles and separate status enumerations; a shipment is created only on approval'],
  ['A6 — a vehicle assignment requires manager approval before execution', 'Rule', 'Enforced twice, at the request boundary and inside the approval operation, from one shared role predicate — described below'],
  ['A7 — payment is by cash or card, and a receipt is issued for every completed payment', 'Rule', 'The payment mechanism family and its enumeration bound the options; a receipt is produced on success and, by the ordering of §3.3.5, never on refusal'],
  ['A8 — an invoice may be settled by one or more payments', 'Rule', 'Invoice tracks the amount paid and moves through unpaid, partially paid and paid; the guard refuses an amount exceeding the balance']
], [2600, 900, 5526], { small: true }));
add(SPACER(120));
add(P('The reclassification matters beyond terminology. An assumption that turns out to be false invalidates the design; a rule that is stated but unenforced is a defect the moment a user does the thing it forbids. Three of the seven above — branch scoping, approval authority and the payment ceiling — are enforced by code that refuses the operation, and each is demonstrated as a refusal in §5.3.2.'));
add(RP([['Quotation: calculate the estimated cost. ', { b: true }], ['No formula is given, and the Assignment 1 specification does not settle it either. The implementation prices on cargo weight, cargo volume and the selected vehicle type. Whether distance should be a factor remains genuinely unresolved and is recorded as such rather than silently decided.', {}]]));
add(RP([['VehicleAssignment: obtain manager approval. ', { b: true }], ['Assumption A6 requires approval before execution but names no role, and the design provides no enforcement point. The rule adopted is that fleet managers, branch managers, head-office managers and administrators may approve, and branch staff may not. It is enforced twice: at the request boundary, so an approval form is never shown to a user who cannot submit it, and inside the approval operation itself, so the rule holds for any caller and not only for requests arriving over the web. Both read the same role predicate, so they cannot disagree.', {}]]));
add(P('Reporting authority is deliberately not enforced the same way — it is checked at the boundary only. The asymmetry is intentional: an assignment has an invariant that outlives any one request, in that it must never become approved without an authorised decision, whereas a report has no state and no invariant, being a projection over data for a period the caller supplied. Re-checking authority inside the report operations would require each of them to accept a user it otherwise does not need.'));
add(RP([['Vehicle and Driver: report availability. ', { b: true }], ['Assignment 2 names the responsibility but not the states or the transitions. Both classes now carry a status and a matched pair of operations to reserve and release. Proposing an assignment reserves both; approving it leaves them reserved; rejecting it releases both. The release-on-rejection rule corrects a defect rather than refining a decision — without it, a rejected assignment leaves its vehicle and driver reserved permanently, shrinking the usable fleet with every rejection. Assignment 2 has no rejection path at all, so the problem could not have appeared there.', {}]]));
add(RP([['Order and Shipment: lifecycle. ', { b: true }], ['Assignment 2 names no states, so the seven order states and the rules governing movement between them are inventions: only a quoted order may be confirmed, only a confirmed order may be assigned, and an order may be cancelled only while it remains amendable. Each entity owns guarded transition methods that refuse an illegal move, so the invariant is enforced by the entity rather than depended upon by every controller. This is what made it reasonable to uphold Assignment 2’s deferral of the State pattern (§3.2).', {}]]));

// 3.3.5
add(H3('3.3.5  Responsibilities added beyond Assignment 2'));
add(P('Five responsibilities have no counterpart in the original design. Four follow from the layers Assignment 2 placed out of scope; the fifth was forced by a failure case the original scenarios do not contain.'));
add(RP([['Every entity serializes itself. ', { b: true }], ['Persistence requires a mapping between an entity and a plain dictionary, and Assignment 2 has no position on it. A separate mapper module — pure entities and one module holding the conversion functions for all of them — was considered and rejected: it duplicates every field list across two files that must be edited together, and omitting one produces silent data loss. Each entity therefore converts itself, under a protocol the store abstraction is bound to. The responsibility divides along the real boundary: the entity is the expert on its own field structure, and the store is the expert on the storage format and on reading and writing files. The domain produces plain dictionaries and never touches a file, a serialization library or the web framework.', {}]]));
add(RP([['Invoice can be asked whether an amount would be accepted. ', { b: true }], ['Building the payment area exposed an ordering problem that Assignment 2 could not have shown, because its payment scenario has no failure branch. The controller must check the amount against the balance before running the payment mechanism; had it checked afterwards, by letting the recording step refuse, the mechanism would already have run and produced a receipt for a payment that was then rejected. The check was therefore made a separate operation on Invoice, which the recording step also calls, so the rule lives in one place, the entity remains its authority, and a caller can ask the question without causing any change. Re-checking the balance in the controller was rejected because the copy would drift from the entity’s; discarding the receipt afterwards was rejected because it makes correctness depend on cleanup.', {}]]));
add(RP([['OrderController finds or creates the customer. ', { b: true }], ['Assignment 2 treats a guest as an access state rather than a class, which is the right simplification. In a business-to-business flow the customer must nonetheless be stored before an order can reference it, and Assignment 2 does not say where that happens. The controller looks the customer up by email address and creates one if absent, because it already coordinates order creation and because doing so keeps Customer free of workflow logic. The original simplification is preserved: a guest is still not a class.', {}]]));
add(RP([['SmartFMSystem wires the system. ', { b: true }], ['Assignment 2 has it create the four controllers. It now also constructs the eleven stores and injects itself into each controller, so that all wiring appears in one place. This is what makes the storage decision replaceable: it is the only class in the system that names a concrete store implementation.', {}]]));
add(RP([['SessionManager holds the authenticated identity. ', { b: true }], ['Assignment 2 gives SmartFMSystem the single responsibility of authenticating a user login, which implicitly assumes a session that continues between operations. A web application provides no such thing. Verifying credentials remains with SmartFMSystem; storing the identity between requests and re-establishing it on each one is a separate responsibility that had to be created.', {}]]));

// ------------------------------------------------------------- 3.4
add(H2('3.4  Changes and non-changes to dynamic aspects', { pageBreak: true }));

add(H3('3.4.1  Bootstrap process'));
add(P('Assignment 2 described bootstrap narratively: the entry point creates the SmartFMSystem singleton; SmartFMSystem creates the four controllers and loads every branch, populating each with its vehicles, drivers, staff accounts and addresses; SmartFMSystem then authenticates a user and routes each request to the owning controller. The implemented sequence is as follows.'));
add(...NUMS([
  ['The entry point calls the application factory.'],
  ['The factory resolves the configuration and initialises SmartFMSystem.'],
  ['SeedLoader copies any missing file from the committed dataset into the writable store.'],
  ['Eleven stores are constructed, one per aggregate root. Each reads its file, reconstructs its entities, and reports every identifier it loaded to the identifier generator.'],
  ['The four controllers are constructed, each receiving the system so that it can reach the stores it needs.'],
  ['The six route modules are registered in a fixed order, the error handlers that translate the error hierarchy into responses are installed, and the application is ready to serve.'],
  ['At run time, signing in verifies the credentials and stores the identity for subsequent requests; each later request re-establishes the user through the route guards.']
], 'nums2'));

add(SPACER(120));
add(P('Five changes from the Assignment 2 bootstrap require justification.'));
add(TBL(['Change', 'Assignment 2', 'Detailed design', 'Justification'], [
  ['Branches are no longer populated', 'SmartFMSystem loads every branch and populates it with its vehicles, drivers, staff and addresses', 'Eleven stores load flat collections independently; there is no population step', 'Direct consequence of §3.3.2. Object graphs are not assembled at start-up; associations are resolved by query when needed, so start-up cost is proportional to the data rather than to the depth of the graph.'],
  ['A seed-copy step was added', 'Not present', 'The committed dataset is copied into a writable store on first boot; the store is excluded from version control', 'It separates the fixture from mutable state, so the demonstration dataset is not corrupted by use and can be restored to a known state. This matters for the demonstration, which must show each scenario from an empty interface through to successful completion.'],
  ['An identifier-observation step was added', 'Not present; CRC cards state “knows its ID” but nothing allocates one', 'Every store reports the identifiers it loads before any new identifier is allocated', 'Without it the generator would restart from zero after every restart and reissue identifiers already in use. Assignment 2 could not have shown this because it did not model identity allocation.'],
  ['Request routing left the design', 'SmartFMSystem routes each request to the owning controller', 'The framework maps a request to its handler, which calls the controller directly', 'See §3.3.1.'],
  ['The session became an explicit participant', 'One responsibility, “authenticate a user login”, with an implicit continuing session', 'Authentication verifies credentials once; the session stores the identity; route guards re-establish it per request', 'See §3.3.5. Assignment 2 implicitly assumed a session that survives between operations, which a web application does not provide of its own accord.']
], [1500, 2100, 2200, 3226], { small: true }));

add(SPACER(140));
add(TODO('Figure 3 — bootstrap diagram', [
  [['Source exists and is current: ', {}], ['docs/diagrams/D3_bootstrap_sequence.puml', { code: true }], ['.', {}]],
  'Render and insert here as Figure 3. Check that the seed-copy step, the identifier-observation step and the route registration step are visible as messages, since those are the three additions justified in the table above.',
  'This figure answers a comment made on Assignment 2, which described the bootstrap in prose only and was marked as needing a diagram. It is therefore required rather than optional, and the narrative above should be read as its caption rather than as a substitute for it.',
  'Owner: Member A.'
]));

add(H3('3.4.2  Interaction scenarios'));
add(P('Assignment 2 verified its design with four sequence diagrams, one per business area, and those four areas are the four implemented here. Two changes are common to all four and are stated once.'));
add(...BULLETS([
  [['The actor and the entry point changed. ', { b: true }], ['Assignment 2 shows a customer or a staff member calling SmartFMSystem directly. In the implementation a request arrives at a route handler, and SmartFMSystem takes no part at run time — it built the object graph at start-up and is not on any interaction path thereafter.', {}]],
  [['A validation step precedes every controller call. ', { b: true }], ['Each handler converts and checks its input before entering the controller, so a malformed value is refused at the boundary with the offending field named. Assignment 2 has no validation step in any scenario, because it had no user interface.', {}]]
]));

add(SPACER(60));
add(SUB('Scenario 1 — Place a shipment order and generate a quotation'));
add(...BULLETS([
  [['Unchanged: ', { b: true }], ['Quotation still determines the required vehicle category and calculates the estimated cost itself, and OrderController still creates the order and raises the invoice rather than letting the entities do it.', {}]],
  [['Added: ', { b: true }], ['a customer lookup-or-create step before the order is created (§3.3.5); store reads and writes wherever Assignment 2 assumed objects were already to hand; and a guarded transition, so that confirming an order refuses unless it has been quoted (§3.3.4).', {}]],
  [['New branches: ', { b: true }], ['refused input, and a change of mind — the cargo may be amended, or the order cancelled, while it is still amendable. Assignment 2 shows neither, and both are explicitly required by the demonstration criteria.', {}]],
  [['Limitation: ', { b: true }], ['confirming an order writes two files, the order and the new invoice, with no enclosing transaction. Each write is atomic; the pair is not.', {}]]
]));

add(SPACER(60));
add(SUB('Scenario 2 — Assign a vehicle and driver. This scenario changed the most'));
add(...BULLETS([
  [['One interaction became two. ', { b: true }], ['Assignment 2 shows the controller requesting approval from a user account and receiving it within a single interaction. Approval is a human decision, made by a different user, at a later time, against state that must persist in between, so it cannot be a synchronous return value. The scenario divides into a proposal by branch staff and a later approval or rejection by a manager. This changed the class model as well as the diagram, because the assignment must carry approver identity, decision time and a rejection reason.', {}]],
  [['Resource discovery changed hands. ', { b: true }], ['Assignment 2 has the controller ask the branch to find available resources. Branch no longer knows its vehicles (§3.3.2), so the controller queries the stores, filtering by branch, by availability and, for vehicles, by whether the type can carry the cargo.', {}]],
  [['Added: ', { b: true }], ['reservation on proposal and release on rejection; creation of the shipment only on approval, with a schedule supplied by the approving manager; and tracking updates appended thereafter.', {}]],
  [['New branch: ', { b: true }], ['a rejection path, absent from Assignment 2 entirely.', {}]]
]));

add(SPACER(60));
add(SUB('Scenario 3 — Process a payment and issue a receipt'));
add(...BULLETS([
  [['Unchanged: ', { b: true }], ['the controller still selects and creates the concrete payment mechanism at a single creation point, and the payment is still executed by delegation to it.', {}]],
  [['Reordered: ', { b: true }], ['the balance check now precedes the payment mechanism, so a refused payment cannot produce a receipt (§3.3.5). Assignment 2 shows the check but, having no failure branch, does not settle the ordering.', {}]],
  [['Moved: ', { b: true }], ['Payment no longer updates the invoice; the controller records the payment against the invoice and saves both (§3.3.3).', {}]],
  [['New branches: ', { b: true }], ['a partial-payment path, since an invoice may be settled by several payments, and a refusal path for an amount exceeding the balance.', {}]],
  [['Simulated, as the specification permits: ', { b: true }], ['the payment mechanism validates its details and returns a confirmation message and a reference; no external system is contacted.', {}]]
]));

add(SPACER(60));
add(SUB('Scenario 4 — Generate reports and statistics'));
add(...BULLETS([
  [['Changed: ', { b: true }], ['the controller no longer asks the entities for their own statistics; it reads the stores and aggregates across the period itself, because no single element holds the information a rate or a percentage requires (§3.3.3).', {}]],
  [['Added: ', { b: true }], ['a role guard at the boundary, so the reporting screen is neither offered nor served to a user who may not read it, and scoping by branch, so a branch manager sees their own branch and a head-office manager the whole company.', {}]],
  [['Unchanged: ', { b: true }], ['Report remains an immutable value produced by a dedicated controller rather than by a user account.', {}]]
]));

add(SPACER(140));
add(TODO('Figures 4 to 7 — the four revised sequence diagrams', [
  'The narrative above is complete; only the diagrams are missing. Draw one per business area, evolved from Assignment 2 figures 3 to 6.',
  'Each must show the route handler as the new entry lifeline, the validation step, the controller, the stores it reads and writes, and the domain objects. Include the alternative fragments named in the bullets above: refused input in all four, change of mind in scenario 1, rejection in scenario 2, partial payment and refusal in scenario 3.',
  'The change from Assignment 2 must be visible, since that is what this section is marked on.',
  [['The interactions are already executed end to end by ', {}], ['tests/test_scenarios.py', { code: true }], [', which walks all four scenarios at both controller and web level; the call order there is the diagram.', {}]],
  'Owner: Members A and B.'
]));

// ======================================================================
// 4. DESIGN QUALITY
// ======================================================================
add(H1('4.  Design Quality', { pageBreak: true, before: 0 }));
add(MARKS('Marking guideline: discussion of the quality of the original design from Assignment 2 — 20 points, allocated across the four questions the specification asks and answered in §4.1 to §4.4 — and the architecture style of the system design — 10 points, answered in §4.5. How each omission, error and ambiguity was addressed is reported in section 3 and cross-referenced here rather than repeated.'));

add(H2('4.1  Aspects the original design addressed adequately'));

add(RP([['1.  The class identification was correct and complete.', { b: true }]]));
add(P('All twenty-six candidate classes are present in the working implementation. None was removed as unnecessary, none was merged, none had to be split, and no new domain abstraction had to be invented. Everything added belongs to persistence, presentation, validation, error handling or identity — mechanisms rather than concepts. The noun-phrase analysis and the class-selection guidelines produced the right model.'));

add(RP([['2.  Separating Order from Shipment was right.', { b: true }]]));
add(P('The two turned out to have different lifecycles and different states, and to be created at different times by different actors. An order exists from the moment a quotation is accepted and may be cancelled without ever becoming a shipment. Had they been one class, it would have carried two status attributes and a large number of empty fields.'));

add(RP([['3.  Making VehicleAssignment a class of its own was the strongest decision in the design.', { b: true }]]));
add(P('The justification originally given for it — that it resolves a many-to-many relationship between shipments and fleet resources — does not hold, because object-oriented design handles a many-to-many relationship with references on both sides and needs no intermediate class for it. The decision was nonetheless correct, for a reason the original design understated: an assignment is an abstraction in its own right. In the implementation it absorbed four attributes and two operations that have nowhere else to live — approval status, the identity of the approver, the time of the decision, the reason for a rejection, and the guarded approve and reject transitions. Had the pairing been a direct association between shipment and vehicle, all six would have been pushed onto Shipment, which would then carry approval workflow it has no reason to know about, and the rejection path of §3.3.4 would have had no home at all. The class is right; the argument for it was wrong.'));

add(RP([['4.  Modelling staff roles as data rather than as a hierarchy has held.', { b: true }]]));
add(P('Five roles appear in the running system and the entire difference between them reduces to two boolean predicates. A subclass per role would have produced five classes with no behaviour of their own, and a user changing role would have required changing an object’s class.'));

add(RP([['5.  Both deferred patterns were correctly deferred.', { b: true }]]));
add(P('Assignment 2 recorded that an Observer for tracking notifications and a State pattern for the order and shipment lifecycles were considered and judged premature. Both judgements survived implementation, as §3.2 records. Considering a pattern and refusing it with a reason is better design than either adopting it reflexively or never raising it.'));

add(RP([['6.  The patterns that were adopted are used unaltered.', { b: true }]]));
add(P('Strategy for payment mechanisms, a single creation point for the concrete mechanism, the singleton root, and one controller per cohesive group of use cases rather than a single façade: all four were carried into the implementation unchanged. The controller boundaries proved more useful than intended, because they were also the boundaries along which the work divided between three people.'));

add(RP([['7.  The normal-class and data-holder distinction anticipated immutability.', { b: true }]]));
add(P('All seven data-holder classes became immutable, value-compared classes. None had to be promoted to an entity with its own identity, and no entity had to be demoted. The line between things with identity and things that are values was drawn in the right place.'));

add(H2('4.2  Aspects missing from the original design'));
add(P('Two of the omissions below were declared and are defensible for a high-level design; the rest were simply absent. The final column states where section 3 reports the change made to address each.'));
add(TBL(['Missing', 'Declared', 'Consequence', 'Addressed in'], [
  [{ t: 'Persistence', b: true }, 'Yes — but described as “out of scope”, which was the wrong framing', 'The largest single source of change, though not of error. Every relationship had to be re-examined for whether it is owned, referenced or derived, which altered the responsibilities of Branch, Customer, UserAccount and Invoice. The framing matters: what was legitimately deferred was the storage decision, not the constraints storage imposes. Calling it out of scope suggested the design owed it nothing, whereas persistence was always going to determine which relationships could be stored and which had to be derived. Saying instead that it was not a concern at that stage would have left the door open to recording those constraints without designing the mechanism.', '§3.1, §3.3.2'],
  [{ t: 'User interface and input validation', b: true }, 'Yes — assumption A10', 'No validation responsibility existed anywhere in the model. Validator, the error hierarchy and field-level error reporting are all new. The specification requires appropriate validation of inputs, so the gap is material rather than presentational.', '§3.1, §3.2'],
  [{ t: 'Enumerated status values', b: true }, 'No', 'Assignment 2 names order status, availability and shipment progress in prose but never lists their values. Ten enumerations had to be defined, some of which encode workflow the design never states — that a quoted order differs from a draft one, or that an assignment pending approval differs from one approved.', '§3.1, §3.3.4'],
  [{ t: 'Any model of failure', b: true }, 'No', 'No class, responsibility or scenario describes what happens when a request is refused, and all four sequence diagrams show only success. One refusal — an amount exceeding an invoice balance — turned out to impose an ordering constraint on the payment scenario.', '§3.2, §3.3.5'],
  [{ t: 'Identity allocation', b: true }, 'No', 'Several CRC cards state that a class knows its identifier, but nothing allocates one or guarantees uniqueness. The identifier generator is new, and it imposes an ordering constraint on the bootstrap.', '§3.2, §3.4.1'],
  [{ t: 'Authentication beyond one responsibility', b: true }, 'No', 'A single responsibility, “authenticate a user login”, was the entire treatment. Credential storage, session lifetime, per-request authorisation and which role may do what all had no home.', '§3.3.4, §3.3.5'],
  [{ t: 'A position on transactions', b: true }, 'No', 'Several workflows write two aggregates. Each write is atomic; the pair is not. The limitation is accepted at this scope rather than solved.', '§3.4.2']
], [1800, 900, 4526, 1800], { small: true }));

add(H2('4.3  Errors introduced in the original design'));
add(P('Six errors, in descending order of how far each propagated. Each was found by implementing the design rather than by re-reading it, and each is corrected in the section named.'));

add(RP([['1.  Branch as the owner of four collections — corrected in §3.3.2.', { b: true }]]));
add(P('Branch is given knowledge of its vehicles, drivers, staff and orders, drawn as composition. As a statement about the business this is true. As a statement about object structure it is wrong, and it becomes wrong as soon as objects must be loaded and saved: loading one branch would transitively load most of the dataset, two branches referencing the same driver would hold divergent copies, and any code holding a branch could reach a payment in four steps. This is the error that affected the most other things.'));

add(RP([['2.  SmartFMSystem as a request router — corrected in §3.3.1.', { b: true }]]));
add(P('Routing a request to the correct controller does not survive into a realistic deployment, because the framework owns that. Retaining it would have meant writing a second router inside the application layer. The rest of the SmartFMSystem card was correct and its bootstrap responsibility was in fact widened, so the error was one responsibility, not the class.'));

add(RP([['3.  Shipment computing its own statistics — corrected in §3.3.3.', { b: true }]]));
add(P('A single shipment cannot compute an on-time percentage or a utilisation rate across a period, because it does not hold the data. The expert for an aggregate over a set is not a member of the set. The same error appears, less visibly, in asking VehicleAssignment for utilisation data and Payment for financial figures.'));

add(RP([['4.  Payment updating the invoice’s status — corrected in §3.3.3.', { b: true }]]));
add(P('The Payment card carries the responsibility of updating the invoice status with Invoice as its collaborator. Once each is a separate aggregate, a payment cannot reach its invoice without a store, and giving an entity a store inverts the dependency the persistence design exists to protect. The rule belongs to Invoice and the coordination to the controller.'));

add(RP([['5.  Bidirectional knowledge modelled as stored state — corrected in §3.3.2.', { b: true }]]));
add(P('Customer knows its quotations, orders, invoices and payments; Order knows its invoice and its shipment; UserAccount knows the orders it handled and the assignments it approved. Every one of these can be derived from the other side of the relationship, and holding them as stored state would mean every write updates two objects that can then disagree.'));

add(RP([['6.  Approval modelled as a synchronous call — corrected in §3.4.2.', { b: true }]]));
add(P('Scenario 7.2 shows the controller requesting approval and receiving it within one interaction, as though approval were a method returning a value. Approval is a human decision made by a different user at a later time. Recognising this changes more than the diagram: the assignment must persist between the two events and must record who decided, when, and why if refused.'));

add(H2('4.4  Level of interpretation required'));
add(P('Assignment 2 was high-level by instruction, so some interpretation is expected and is not in itself a criticism. The useful question is where the ambiguity fell, and the answer is sharply asymmetric: the static model required almost no interpretation, while the behaviour required a great deal.'));
add(TBL(['Level', 'Where', 'What had to be decided', 'Recorded in'], [
  [{ t: 'Little or none', b: true }, 'The class list; the three-way categorisation; the control-layer structure; the choice and placement of all four patterns; the Order and Shipment split; the data-holder boundary', 'Directly implementable as written.', '§3.2'],
  [{ t: 'Moderate', b: true }, 'Association direction', 'The class diagram carries multiplicities, but the CRC cards imply directions the diagram does not settle — whether an order knows its shipment or a shipment its order. Resolved in favour of the shipment referencing the order, because the shipment is created later.', '§3.1'],
  [{ t: 'Moderate', b: true }, 'The pricing formula', 'Quotation is told to calculate an estimated cost, but no formula is given. Priced on weight, volume and vehicle type. Whether distance should be a factor is not settled by the Assignment 1 specification either, and remains open.', '§3.3.4'],
  [{ t: 'Moderate', b: true }, 'Schedule ownership', 'Shipment knows its schedules, in the plural, and Schedule carries its own identifier, which together suggest an independent entity. Implemented as one embedded, immutable schedule per shipment, because nothing in the case study describes a shipment with several.', '§3.1'],
  [{ t: 'High', b: true }, 'The order and shipment lifecycles', 'Assignment 2 names no states. The seven order states, and the rules that only a quoted order may be confirmed and only a confirmed order assigned, are inventions — and they now enforce correctness across two business areas.', '§3.3.4'],
  [{ t: 'High', b: true }, 'Who may approve an assignment', 'Assumption A6 requires manager approval but never says which role qualifies, and the design provides no enforcement point. Interpreted as fleet manager, branch manager, head-office manager and administrator, with branch staff excluded, and encoded once so that the boundary guard, the entity guard and the interface all read the same rule.', '§3.3.4'],
  [{ t: 'High', b: true }, 'Report content', 'Three report categories and a set of periods are named; no fields, metrics or totals are. The on-time percentage, the utilisation rate and the comparison of revenue collected against amount outstanding are all invented.', '§3.3.3'],
  [{ t: 'High', b: true }, 'What a fully functional area means when areas depend on one another', 'A specification requirement rather than an Assignment 2 gap, but Assignment 2 offered no guidance because it modelled no boundaries between areas. Resolved by having the areas exchange data through stored state rather than through direct calls.', '§4.5']
], [1200, 2100, 4526, 1200], { small: true }));

add(SPACER(140));
add(P('The pattern is consistent. Where Assignment 2 followed its instructions — identify abstractions, assign responsibilities, omit attributes and methods — it produced a model that could be implemented almost literally. Where it was silent about behaviour over time, the implementation had to invent, and those inventions are now load-bearing. The instruction to omit methods was followed correctly; the instruction to model attribute values rather than attributes was read as permission to leave the values themselves unnamed, and that is where most of the interpretation was required.'));

add(H2('4.5  Architecture style', { pageBreak: true }));
add(P('The specification asks for the architecture style of the system design, explained and discussed in terms of the specific components, connections and constraints between them, and notes that a component is at a higher level of abstraction than a class and may consist of more than one class.'));

add(SUB('The styles'));
add(P('SmartFM combines two. Assignment 2 named neither, and could not have: at a high-level design stage there was no persistence and no user interface, and an architectural style is a statement about how such parts are arranged.'));
add(RP([['Layered, as the primary style. ', { b: true }], ['Four layers, each depending only inward, with a cross-cutting core used by all of them and depending on none. The dominant concerns were the ability to change the storage mechanism and the ability to develop the four business areas in parallel. Layering addresses both: a change of storage is confined to one layer, and each business area is a vertical slice through the upper layers that touches no other area’s files. What makes the layering real rather than aspirational is that the inward-only rule is checked automatically, as the constraints below describe.', {}]]));
add(RP([['Repository, as a secondary style at the boundary between the domain and the infrastructure. ', { b: true }], ['The domain declares the storage abstraction and the infrastructure conforms to it, so the dependency is inverted: the inner layer owns the interface and the outer layer implements it. The purpose is to protect the system against a decision the specification deliberately leaves open by permitting files in place of a database. Moving to a database means adding one implementation and changing eleven lines in one class.', {}]]));
add(P('Two other styles were considered and are not claimed. A service-oriented architecture was rejected because the controllers are in-process objects called directly: there is no network boundary, no independent deployment and no service contract, so the label would describe an architecture the system does not have. Model–view–controller is partly present, since the templates are views and the route modules are controllers, but it describes the presentation layer alone and says nothing about the domain and persistence arrangement that is the substance of this design.'));

add(SUB('Components'));
add(P('Ten components, each above the class level, with the classes each contains. Three lie within the domain layer but are separate components because they have different reasons to change: the value objects and enumerations are the most stable part of the system, while the payment mechanisms are the part most likely to gain a member.'));
add(TBL(['#', 'Component', 'Layer', 'Responsibility', 'Classes it contains'], [
  ['C1', 'Domain Model', 'Domain', 'Business entities, their invariants and their lifecycles', 'Entity, Customer, Order, Quotation, Invoice, Payment, Shipment, VehicleAssignment, Vehicle, Driver, Branch, UserAccount'],
  ['C2', 'Value Objects and Enumerations', 'Domain', 'Immutable data holders and typed attribute values', 'Address, Cargo, VehicleType, Schedule, TrackingUpdate, Receipt, Report and the ten enumerations'],
  ['C3', 'Payment Mechanisms', 'Domain', 'Interchangeable ways of taking a payment', 'PaymentMethod, CashPayment, CardPayment, PaymentResult'],
  ['C4', 'Persistence', 'Infrastructure', 'Aggregate storage and retrieval; hides the storage format', 'Repository[T], JsonRepository, SeedLoader'],
  ['C5', 'Application Services', 'Application', 'Coordinate multi-aggregate use-case workflows', 'OrderController, AssignmentController, PaymentController, ReportingController'],
  ['C6', 'Composition Root', 'Application', 'Construct and wire the whole system; authenticate', 'SmartFMSystem'],
  ['C7', 'Cross-cutting Core', 'All', 'Validation, error taxonomy, identity allocation, hashing, session', 'Validator, the DomainError hierarchy, IdGenerator, SessionManager, Serializable'],
  ['C8', 'Request Handling', 'Presentation', 'Translate a request into a service call; one module per business area', 'The six route modules'],
  ['C9', 'User Interface', 'Presentation', 'Render pages and forms', 'The eighteen templates and the stylesheet'],
  ['C10', 'Application Composition', 'Bootstrap', 'Application factory, route registration, error handling', 'The application factory, the configuration classes, the entry point']
], [500, 1700, 1100, 2400, 3326], { small: true }));

add(SUB('Connections'));
add(P('Seven kinds of connection between components. Each carries a constraint, which is what makes it a connection in the architectural sense rather than merely a call.'));
add(TBL(['#', 'Connection', 'Between', 'Mechanism', 'Constraint it carries'], [
  ['K1', 'Direct call', 'C8 to C5, C5 to C1', 'In-process call', 'Downward only. A request handler never touches a store directly; a controller never renders.'],
  ['K2', 'Call through an abstraction', 'C5 to C4', 'The store interface', 'Services name only the abstraction. Exactly one component names the concrete class.'],
  ['K3', 'Dependency injection', 'C6 to C5', 'Constructor parameter', 'Controllers receive their dependencies; they never look up a global.'],
  ['K4', 'Shared stored state', 'C5 to C5, between business areas', 'Files, reached through stores', 'No controller calls another controller. The four areas exchange data only through stored aggregates.'],
  ['K5', 'Request and response', 'Client to C8', 'The framework’s routing', 'The only entry point into the system.'],
  ['K6', 'Template rendering', 'C8 to C9', 'A prepared context', 'Templates receive prepared values. No business logic in a template.'],
  ['K7', 'Exception propagation', 'Any to C10', 'The error hierarchy', 'Every expected failure carries its own response status; one handler translates all of them.']
], [500, 1800, 1900, 1500, 3326], { small: true }));

add(SPACER(140));
add(P('K4 is the load-bearing connection and the one that most distinguishes this architecture from the one Assignment 2 implied. Because the payment area reads invoices from their store rather than calling the order controller, payment can be built, run and demonstrated while the order area is incomplete; the same holds for reporting. This is what satisfies the specification’s requirement that the chosen areas remain fully functional even where they depend on other areas, and it is why the dependency between areas is a data connection rather than a call. The cost is that a mismatch between what one area writes and another reads appears when the system runs rather than when it is built, which is why round-trip tests exist.'));

add(SUB('Constraints'));
add(P('Ten rules the code is required to obey. The first four are executable — a test reads the source and fails the build on a violation — and the remainder are enforced by review. That the first four are executable is the point: a constraint checked only in review survives exactly as long as reviewer attention does.'));
add(TBL(['#', 'Constraint', 'Enforced by'], [
  ['CN1', 'Dependencies point inward. The domain imports nothing from the persistence, application or presentation layers.', 'Automated test'],
  ['CN2', 'The domain imports no web framework and performs no file access.', 'Automated test'],
  ['CN3', 'Only the composition root names a concrete store class.', 'Automated test'],
  ['CN4', 'No controller imports another controller.', 'Automated test'],
  ['CN5', 'Entities never call stores; controllers coordinate.', 'Review'],
  ['CN6', 'One store per aggregate root; references between aggregates are identifiers.', 'Review'],
  ['CN7', 'Request handlers contain no business logic.', 'Review'],
  ['CN8', 'Route registration and navigation entries are append-only, in a fixed order.', 'Review'],
  ['CN9', 'All input is validated at the presentation boundary.', 'Review'],
  ['CN10', 'Every expected failure is an error-hierarchy subclass carrying a response status.', 'Review']
], [500, 6226, 2300], { small: true }));

// ======================================================================
// 5. IMPLEMENTATION AND TESTING
// ======================================================================
add(H1('5.  Implementation and Testing', { pageBreak: true, before: 0 }));
add(MARKS('Marking guideline: source code and executable code, including a suitable coding standard — 20 points; evidence of compilation — 5 points; and evidence of correct execution — 25 points. The source code accompanies this document as a separate archive.'));

add(H2('5.1  Mapping design to code'));
add(P('Each element of the detailed design has one home in the source tree, and the package boundaries are the layer boundaries of §3.1. A marker looking for a class named in section 3 will find it at the path below.'));
add(TBL(['Design element (§3.1)', 'Path in the source archive', 'Contents'], [
  ['Entry point and bootstrap', { t: 'wsgi.py, smartfm/app.py, smartfm/config.py', code: true }, 'Application factory, configuration per environment, route registration, global error handlers, command-line commands'],
  ['Cross-cutting core', { t: 'smartfm/core/', code: true }, 'errors.py, validation.py, ids.py, security.py, session.py, serialization.py'],
  ['Domain — base and building blocks', { t: 'smartfm/domain/', code: true }, 'entity.py, enums.py, value_objects.py, payment_method.py'],
  ['Domain — aggregate roots', { t: 'smartfm/domain/entities/', code: true }, 'One file per root: customer, user_account, branch, vehicle, driver, quotation, order, invoice, payment, vehicle_assignment, shipment'],
  ['Persistence', { t: 'smartfm/persistence/', code: true }, 'repository.py, json_repository.py, seed_loader.py, and data/ holding the committed seed dataset'],
  ['Composition root and controllers', { t: 'smartfm/services/', code: true }, 'smartfm_system.py and one file per controller'],
  ['Request handling', { t: 'smartfm/api/', code: true }, 'auth_routes, main_routes, order_routes, assignment_routes, payment_routes, reporting_routes'],
  ['User interface', { t: 'smartfm/web/', code: true }, 'templates/ grouped by business area, and static/css'],
  ['Tests', { t: 'tests/', code: true }, 'Shared fixtures plus one suite per business area or layer, one architectural suite and one cross-area scenario suite'],
  ['Runtime data', { t: 'instance/data/', code: true }, 'Created on first boot from the seed dataset; excluded from version control']
], [2100, 2600, 4326], { small: true }));

add(SPACER(140));
add(P('Two mappings are worth calling out because they are what the design turns on. Each of the eleven aggregate roots in §3.1 has exactly one file in the entities package and exactly one data file in the store, which is the aggregate-boundary decision of §3.3.2 made visible in the file system. And exactly one class in the tree — the composition root — names the concrete store implementation, which is the constraint that makes the storage choice replaceable.'));

add(H3('5.1.1  Coding standard'));
add(P('The specification prescribes no particular coding standard but requires that the code follow one suitable for professionally developed software, and that a reference be provided.'));
add(TBL(['Aspect', 'Standard adopted', 'Reference', 'How it is enforced'], [
  ['Code layout, naming and structure', 'PEP 8, the style guide for the implementation language', 'van Rossum, Warsaw and Coghlan — see §7', 'An automatic formatter and a linter, both configured in the repository and both clean across the whole package. Both also run automatically on every change.'],
  ['Documentation comments', 'Google Python Style Guide, section 3.8', 'Google — see §7', 'Review. Every module, class and public method carries one.'],
  ['Type annotations', 'PEP 484 type hints, applied to every public signature', 'PEP 484 — see §7', 'Review. The annotations also supply the attribute and parameter types shown in §3.1.']
], [1700, 1900, 1800, 3626], { small: true }));
add(SPACER(120));
add(P('One project convention goes beyond the standard: a documentation comment records why the code is as it is, rather than restating what the signature already says. Where a decision has a rationale, the comment names the alternative that was rejected.'));

add(H2('5.2  Compilation and execution'));

add(H3('5.2.1  Development and testing platform'));
add(P('The specification requires the platform to be stated explicitly.'));
add(TBL(['Item', 'Value'], [
  ['Operating system', 'Windows 11 Home, build 26200'],
  ['Language', 'Python 3.11 or newer; developed and tested on Python 3.14'],
  ['Web framework', 'Flask 3, with Jinja2 templates rendered on the server'],
  ['Persistence', 'JSON files, as the specification permits in place of a database'],
  ['Test framework', 'pytest'],
  ['IDE', 'Visual Studio Code'],
  ['Version control', 'Git and GitHub, with the formatter, linter and test suite run automatically on every change']
], [2400, 6626]));

add(H3('5.2.2  How to set up and run the program'));
add(P('The application is a server-rendered web application run from a single process. The steps below are the complete procedure from a clean copy of the source archive.'));
add(TBL(['Step', 'Command'], [
  ['1. Create and activate a virtual environment', { t: 'python -m venv .venv; .venv\\Scripts\\Activate.ps1', code: true }],
  ['2. Install dependencies', { t: 'pip install -r requirements.txt', code: true }],
  ['3. Run the server', { t: 'flask --app wsgi run --debug', code: true }],
  ['4. Open the application', { t: 'http://127.0.0.1:5000', code: true }],
  ['5. Run the test suite', { t: 'python -m pytest', code: true }],
  ['6. Check the coding standard', { t: 'python -m black --check .   and   python -m flake8 .', code: true }],
  ['7. Restore the dataset to a known state', { t: 'flask --app wsgi reset-data', code: true }]
], [3600, 5426]));
add(SPACER(120));
add(P('Step 7 matters for the demonstration in §5.3.2, which must show each scenario from an empty interface through to successful completion. Restoring the dataset makes that sequence repeatable rather than a single capture.'));
add(P('Sign-in accounts are seeded on first boot and listed on the sign-in page. The roles differ in what they may do, which is what makes the authorisation behaviour of §3.3.4 demonstrable.'));
add(TBL(['Username', 'Password', 'Role', 'Branch', 'May approve', 'May view reports'], [
  ['hcm.staff', 'staff123', 'Branch Staff', 'Ho Chi Minh City', 'No', 'No'],
  ['hcm.fleet', 'fleet123', 'Fleet Manager', 'Ho Chi Minh City', 'Yes', 'Yes'],
  ['hcm.manager', 'manager123', 'Branch Manager', 'Ho Chi Minh City', 'Yes', 'Yes'],
  ['hn.staff', 'staff123', 'Branch Staff', 'Hanoi', 'No', 'No'],
  ['hn.manager', 'manager123', 'Branch Manager', 'Hanoi', 'Yes', 'Yes'],
  ['head.office', 'head123', 'Head Office Manager', 'Ho Chi Minh City', 'Yes', 'Yes, company-wide'],
  ['admin', 'admin123', 'Administrator', 'Ho Chi Minh City', 'Yes', 'Yes']
], [1400, 1200, 1900, 1800, 1500, 1226], { small: true }));

add(SPACER(140));
add(SUB('Evidence of compilation'));
add(P('The implementation language is interpreted rather than compiled to a separate executable, so the equivalent evidence is that the package compiles to byte-code without error, that its dependencies resolve, and that the automated build passes.'));
add(TBL(['#', 'Capture', 'Command', 'What it must show'], [
  ['C1', 'Byte-code compilation of the package', { t: 'python -m compileall smartfm', code: true }, 'Every module compiled with no error'],
  ['C2', 'Dependency installation', { t: 'pip install -r requirements.txt', code: true }, 'A clean install into a fresh virtual environment, ending successfully'],
  ['C3', 'Full test suite', { t: 'python -m pytest', code: true }, 'The summary line showing 353 tests passing'],
  ['C4', 'Coding-standard check', { t: 'python -m black --check .  /  python -m flake8 .', code: true }, 'Both clean; this is also evidence for §5.1.1']
], [500, 2100, 2700, 3726], { small: true }));
add(SPACER(140));
add(TODO('Insert captures C1 to C4', [
  'Capture each as a full terminal window including the command that was typed, so the marker can see what produced the output.',
  'Owner: Member C.'
]));

add(H2('5.3  Testing'));

add(H3('5.3.1  Automated tests'));
add(RP([['The suite contains ', {}], ['353 tests', { b: true }], [', all passing. It is organised one suite per business area or per layer, with two suites that carry claims made elsewhere in this document.', {}]]));
add(TBL(['Suite', 'What it covers'], [
  [{ t: 'test_domain.py', code: true }, 'Entities, value objects and enumerations, including every guarded transition of §3.3.4. Runs with no file access, which is what the pure-domain rule buys.'],
  [{ t: 'test_persistence.py', code: true }, 'Store behaviour: round-tripping every entity, atomic writes, and identifier continuity across a restart'],
  [{ t: 'test_bootstrap_and_auth.py', code: true }, 'The start-up sequence of §3.4.1, sign-in, and the route guards'],
  [{ t: 'test_order.py, test_assignment.py, test_payment.py, test_reporting.py', code: true }, 'One per business area, at controller level'],
  [{ t: 'test_reporting_routes.py, test_validation.py', code: true }, 'The reporting screens and the validation rules of §3.1'],
  [{ t: 'test_architecture.py', code: true }, 'Reads every import statement in the package and fails the build if constraints CN1 to CN4 of §4.5 are broken. This is the executable form of those constraints.'],
  [{ t: 'test_scenarios.py', code: true }, 'Walks the four verification scenarios end to end twice: once through the controllers, which proves the domain hand-offs, and once through the web layer using the real addresses and form field names, which proves route registration, cross-area redirects and the role guards. This suite exposed the authorisation defect described in §3.3.4.']
], [2600, 6426], { small: true }));

add(H3('5.3.2  Manual scenario testing'));
add(P('The specification requires a number of scenarios demonstrating the implemented capabilities, a brief description of how the user enters the information each needs including the options available, and for each scenario a set of captures showing an empty interface, correct input, validation of incorrect input, a change of mind, and successful completion. Four scenarios are demonstrated, one per implemented business area, and each follows the same five-step structure.'));

add(TBL(['Step', 'What it must show'], [
  ['(i) Empty interface', 'The screen as first presented, before any input'],
  ['(ii) Correct input', 'Every field labelled and filled with valid data, before submission'],
  ['(iii) Incorrect input validated', 'Invalid data submitted, and the resulting message naming the field at fault, with the user’s other input preserved'],
  ['(iv) Change of mind', 'The input changed, or the record amended, cancelled or rejected after the fact'],
  ['(v) Successful completion', 'The confirmation, the resulting record, and the change of state it produced']
], [2000, 7026], { small: true }));

add(SPACER(140));
add(TODO('Fix these two defects before capturing any evidence', [
  [['Both are visible in the user interface and would otherwise appear in the screenshots.', { b: true }]],
  [['1.  A report period that ends today excludes today’s work. ', { b: true }], ['The date field submits a bare date, which widens to midnight, and the period test is inclusive of that midnight — so an invoice raised during today falls outside a period ending today, and selecting today to today is refused outright. Fix by widening the end bound to the end of its day. Owner: Members C and A.', {}]],
  [['2.  A confirmed order remains in the queue awaiting assignment after an assignment has been proposed. ', { b: true }], ['The queue filters on order status alone, and the order status only advances on approval, so the order appears in two sections at once and a second assignment can be proposed against it with a different vehicle. Filter out orders that already have a pending assignment. Owner: Member B.', {}]]
]));

add(SUB('Home screen'));
add(TODO('Insert two captures', [
  'The sign-in page as first reached.',
  'The dashboard immediately after signing in, showing the navigation to all four business areas. State which account is signed in, because the visible navigation differs by role.'
]));

const scenarios = [
  ['Scenario 1 — Order and Quotation', 'hcm.staff', [
    '(i)  The new-quotation form, empty; then the order list.',
    '(ii)  Request a quotation with valid cargo — description, weight, volume, quantity and the handling options — and show the estimate returned and the vehicle type selected. Then place the order against that quotation with valid pickup and delivery addresses.',
    '(iii)  Submit a blank cargo description, and separately a negative or non-numeric weight. Capture the message naming the field, and show that the other fields the user typed are still filled.',
    '(iv)  Amend the order’s cargo after placing it and show the revised figures; then cancel a different order and show it move to cancelled.',
    '(v)  Confirm the order and show the invoice raised against it, with the order now confirmed. Attempting to confirm it a second time should be refused — capture that as well, since it evidences the guarded lifecycle of §3.3.4.'
  ]],
  ['Scenario 2 — Vehicle and Driver Assignment', 'hcm.staff, then hcm.manager', [
    '(i)  The assignment queue showing confirmed orders awaiting assignment, and the assignment form empty.',
    '(ii)  Select an available vehicle and driver for a confirmed order and propose the assignment. Show the vehicle and driver becoming reserved.',
    '(iii)  Submit a schedule whose delivery time precedes its pickup time. Then, signed in as branch staff, attempt to reach the approval screen and show that it is neither offered nor served — this evidences the boundary guard of §3.3.4.',
    '(iv)  Signed in as the manager, reject the assignment with a reason, and show the vehicle and driver returning to available. This is the release-on-rejection behaviour of §3.3.4 and is worth naming in the caption.',
    '(v)  Propose the assignment again, approve it with a valid schedule, and show the shipment created. Then record a tracking update and show it appear on the shipment.'
  ]],
  ['Scenario 3 — Payment and Invoicing', 'hcm.staff', [
    '(i)  The outstanding-invoice list, and the payment form empty with both payment options offered.',
    '(ii)  Pay part of an invoice by cash. Show the invoice becoming partially paid with the balance reduced, which demonstrates the partial-payment support of Assignment 2 assumption A8.',
    '(iii)  Attempt to pay more than the outstanding balance and capture the refusal, showing that no receipt was issued — this evidences the ordering constraint of §3.3.5. Also capture an invalid card number refused by the card mechanism.',
    '(iv)  Change the payment option or the amount before submitting, and show the form retaining the corrected values.',
    '(v)  Settle the remaining balance by card. Show the invoice becoming paid and capture the receipt. Note in the caption that payment is simulated, as the specification permits.'
  ]],
  ['Scenario 4 — Reporting and Statistics', 'hcm.manager, then head.office', [
    '(i)  The reporting screen before a period has been chosen.',
    '(ii)  Submit a valid period and show all three reports populated.',
    '(iii)  Submit a period whose end precedes its start and capture the refusal with the chosen dates preserved. Then, signed in as branch staff, show that the reports are neither offered nor served.',
    '(iv)  Change the period and re-run, showing the figures change accordingly.',
    '(v)  Signed in as the head-office manager, show the same reports company-wide rather than scoped to one branch.'
  ]]
];
scenarios.forEach(([title, who, steps]) => {
  add(SUB(title));
  add(RP([['Signed in as: ', { b: true }], [who, { code: true }]], { after: 100 }));
  add(TODO('Captures required, and the description of how the user enters the information', steps.concat([
    'Write the brief description of how the user enters the information for this scenario, and what options are available, from the captured screens so that the description and the evidence agree.'
  ])));
});

add(SUB('Exit and test screens'));
add(TODO('Insert these captures', [
  'Signing out, showing the return to the sign-in page and that a protected page is no longer reachable afterwards.',
  'Shutting the server down cleanly from the terminal, with no error on exit.',
  [['The full test run — ', {}], ['python -m pytest -v', { code: true }], [' — showing the suite names and the passing summary; and a separate run of ', {}], ['python -m pytest tests/test_scenarios.py -v', { code: true }], [' so that the four scenario test names are legible, since they correspond one to one with the four demonstrations above.', {}]],
  [['The architectural constraint test — ', {}], ['python -m pytest tests/test_architecture.py -v', { code: true }], [' — since it is the executable form of constraints CN1 to CN4 in §4.5.', {}]]
]));

// ======================================================================
// 6. CONCLUSION
// ======================================================================
add(H1('6.  Conclusion', { pageBreak: true, before: 0 }));

add(H2('6.1  Summary'));
add(P('The Assignment 2 design was refined and extended into a detailed design suitable for direct implementation, and four areas of business operation were implemented fully: order and quotation, vehicle and driver assignment, payment and invoicing, and reporting and statistics.'));
add(P('The central finding is that the Assignment 2 class model needed no repair. All twenty-six classes are present in the working system; none was removed, merged or split, and no new domain abstraction had to be invented. Everything added — the storage abstraction, the enumerations, the validation and error classes, the route modules and templates — belongs to a layer Assignment 2 explicitly placed out of scope, or supplies a mechanism it had no reason to model.'));
add(P('The changes fall almost entirely on responsibilities rather than on classes, and they cluster around one cause. Assignment 2 assigned knowledge freely — a branch knows its vehicles, a customer knows its invoices, a user account knows what it approved — and every one of those statements is true about the business and false about object structure once objects must be loaded and saved independently. One responsibility had to be removed outright, four classes lost knowledge that became derived queries, two responsibilities belonged to a different class, four had to be given rules the design never stated, and five had no counterpart at all. Six errors are identified in §4.3 and each is corrected in a named section.'));
add(P('Four abstractions were reconsidered under implementation pressure and deliberately left out: a pricing strategy, State classes, an observer for tracking, and a shared person superclass. Two of those refusals uphold judgements Assignment 2 had already made, which is itself evidence about the quality of the original design.'));

add(H2('6.2  Lessons learnt'));
add(MARKS('Marking guideline: lessons learnt from the detailed design and implementation experience — 10 points. Specifically, given that experience, how we would tackle a high-level initial object-oriented design problem differently next time.'));
add(P('Eight lessons, each drawn from something that happened during this project rather than from general principle, ordered by how much difference each would have made.'));

add(RP([['1.  Name the states, even when omitting the methods.', { b: true }]]));
add(P('This is the change with the highest return. The instruction to model attribute values rather than attributes was followed, but it was read as licence to leave the values themselves unnamed. Listing the lifecycle of each entity — that an order is draft, quoted, confirmed, assigned, in transit, delivered or cancelled — costs about ten lines in a high-level design, and it would have pre-empted the ten enumerations that had to be invented, the guard clauses that enforce them, and most of the interpretation catalogued in §4.4. A state name is neither a method nor an attribute; it is part of the abstraction, and omitting it hides the workflow.'));

add(RP([['2.  Design one failure path per scenario.', { b: true }]]));
add(P('All four Assignment 2 sequence diagrams show only success. In the built system, handling refusal is a large fraction of both the controller code and the interface, and the specification allocates marks to input validation specifically. A single alternative branch per scenario would have forced the questions that were instead discovered while coding: who validates, what a refusal returns, and whether the invoice balance is checked before or after the payment mechanism runs. That last question determines whether a refused payment can leave a receipt behind, and it was found only when the code was written.'));

add(RP([['3.  Knowing something is not the same as storing it.', { b: true }]]));
add(P('Most of the errors in §4.3 reduce to this one confusion. A branch does know its vehicles; it should not hold them. A customer does know its invoices; that knowledge is a query. Next time we would annotate every knowledge responsibility on a CRC card as owned, referenced or derived — three words per card. That distinction would have produced the aggregate-boundary decision during design rather than during implementation, and it is the change that affected the most other things.'));

add(RP([['4.  Declaring something out of scope does not remove the constraints it imposes.', { b: true }]]));
add(P('Excluding persistence and the user interface from a high-level design is legitimate and we would do it again. What we would not do again is exclude them silently. Persistence is what forced the aggregate boundaries; the user interface is what forced a validation layer and an error model. A high-level design can omit the classes while still recording, in a sentence each, the constraints the missing layers will impose — that objects must be loadable independently, and that every input will need a validation rule and a refusal path.'));

add(RP([['5.  A responsibility that crosses a human boundary cannot be a synchronous call.', { b: true }]]));
add(P('Approval looked like a method call on a CRC card and was drawn as one on a sequence diagram. It is in fact a second request, by a different user, at a later time, against state that must persist in between. Recognising this changes the class model and not merely the interaction, because the assignment must record who decided, when, and why if refused. Next time, the first question asked of any responsibility involving authorisation, confirmation or review is whether the same person performs it within the same request.'));

add(RP([['6.  Where the parallel-work boundary falls is a design decision.', { b: true }]]));
add(P('The original build plan had one member freeze entity outlines and another fill in their bodies — two authors in the same files, at the most safety-critical point in the model, on a one-week schedule. Moving the boundary to entities as against controllers put it on a real architectural seam: entities are contract, controllers are behaviour, and nobody edits a file someone else owns. That the four business areas could then be built and demonstrated independently is a property of the architecture, not of the timetable, and choosing that boundary deliberately is design work that belongs at design time.'));

add(RP([['7.  Make the architectural rules executable.', { b: true }]]));
add(P('Four of the constraints listed in §4.5 are enforced by a test that reads every import statement in the package and fails the build on a violation. This took about an hour to write and caught real violations. A rule checked only in review survives exactly as long as reviewer attention does.'));

add(RP([['8.  Record decisions as they are made, including the refusals.', { b: true }]]));
add(P('Decisions were recorded during implementation rather than reconstructed afterwards, which is why the alternatives that were rejected and the trade-offs accepted are available to section 3 rather than lost. It is also why section 3 can say why an abstraction was refused and not merely that it is absent. A design that can explain its refusals is a considered design; one that cannot is indistinguishable from an under-designed one.'));

add(H2('6.3  Remaining work'));
add(P('Two categories: work outstanding on this submission, and work that would be needed before the system could be used in production.'));

add(SUB('Outstanding on this submission'));
add(TODO('Complete before submitting — delete this block afterwards', [
  '1.  Render the class diagrams (§3.1) and the bootstrap diagram (§3.4.1) from the PlantUML sources in the repository, and insert them.',
  '2.  Draw and insert the four revised sequence diagrams (§3.4.2). The prose is written; only the figures are missing.',
  '3.  Fix the two defects listed in §5.3.2, then capture the demonstration evidence for §5.2 and §5.3.2.',
  '4.  Attach the complete Assignment 2 submission as the appendix. If it is omitted, no marks are given for sections 3, 4 and 6.2.',
  '5.  Complete and sign the Assignment and Project Cover Sheet, and prepare the contribution document — both are separate parts of the submission, listed in the appendix.',
  '6.  Package the source code and executable code as a single archive, separate from this document.'
]));

add(SUB('Known limitations of the delivered system'));
add(P('Each follows from a decision taken deliberately at this scope rather than from an oversight, and each is stated because concealing it would misrepresent what was built.'));
add(...NUMS([
  [['Single node, single process. ', { b: true }], ['The store holds records in memory and rewrites the whole file on each change. This is correct for the load Assignment 2 assumes — fifty to a hundred orders per branch per day — and for one application process, and wrong for horizontal scaling, where two processes would overwrite one another. A database is the answer, and the store abstraction of §3.1 is what makes that a contained change.', {}]],
  [['No transaction across aggregates. ', { b: true }], ['A workflow touching an order and an invoice writes two files. Each write is atomic; the pair is not, so a failure between them leaves the two inconsistent. This is why controllers save every affected aggregate inside a single method rather than leaving it to their callers.', {}]],
  [['One item of derived data is stored redundantly. ', { b: true }], ['An invoice’s amount paid could in principle disagree with its payment records. Asserted consistent by test rather than guaranteed by construction.', {}]],
  [['Identifier counters live in memory. ', { b: true }], ['Correct because every store reports its loaded identifiers at start-up, but it makes the generator’s correctness depend on that step running first — an ordering constraint rather than a structural guarantee.', {}]],
  [['Authentication is coursework-grade. ', { b: true }], ['Passwords are salted and hashed, but there is no rate limiting, no account lockout, no password rotation and no cross-site request forgery protection. This is out of scope per the specification, but the system should not be described as secure.', {}]],
  [['A user account carries exactly one role, and drivers have no account. ', { b: true }], ['This was raised against the Assignment 2 design as too narrow a simplification, and it is not defended here. One role per account cannot express a person who covers two functions, which a twenty-branch operation will certainly have; and because Driver is an operational record rather than an account, a driver cannot sign in. The consequence is visible in the implementation: tracking updates, which the case study describes as arising from the driver during transport, are recorded by branch staff on the driver’s behalf. Widening this means allowing an account to hold a set of roles, and giving Driver an optional account so that a driver can record their own updates. Neither is large, but both change the authorisation model, so they were not attempted late in the schedule.', {}]],
  [['Report is a single parameterised class. ', { b: true }], ['One Report class carries a type, a period and open collections of rows and totals, so the three report types differ in their contents rather than in their structure. This was raised against the Assignment 2 design as too generic and the criticism still applies: nothing in the type system distinguishes a financial report from a shipment report, and a caller must know which keys to expect. The alternative is three classes with named fields, which would let each report state what it contains. The counter-argument is that a report is a projection rather than a domain object and is never stored, so the cost of being wrong is low. This is recorded as unresolved rather than settled.', {}]]
], 'nums3'));

// ======================================================================
// 7. REFERENCES
// ======================================================================
add(H1('7.  References', { pageBreak: true, before: 0 }));
add(...BULLETS([
  'Gamma, E., Helm, R., Johnson, R. and Vlissides, J. (1994) Design Patterns: Elements of Reusable Object-Oriented Software. Addison-Wesley.',
  'Google (n.d.) Google Python Style Guide. Available at: https://google.github.io/styleguide/pyguide.html',
  'Larman, C. (2004) Applying UML and Patterns. 3rd edn. Prentice Hall.',
  'Riel, A. J. (1996) Object-Oriented Design Heuristics. Addison-Wesley.',
  'Swinburne University of Technology (2026) SWE30003 Software Architectures and Design, Lecture Notes 1–11.',
  'Swinsoft Consulting (2026) SmartFM Software Requirements Specification (Assignment 1).',
  'Swinsoft Consulting (2026) SmartFM Object Design Document (Assignment 2). Attached as the appendix to this document.',
  'van Rossum, G., Warsaw, B. and Coghlan, A. (2001) PEP 8 — Style Guide for Python Code. Python Software Foundation. Available at: https://peps.python.org/pep-0008/',
  'van Rossum, G., Lehtosalo, J. and Langa, Ł. (2014) PEP 484 — Type Hints. Python Software Foundation. Available at: https://peps.python.org/pep-0484/',
  'Wirfs-Brock, R., Wilkerson, B. and Wiener, L. (1990) Designing Object-Oriented Software. Prentice Hall.'
]));

// ======================================================================
// APPENDICES
// ======================================================================
add(H1('Appendices', { pageBreak: true, before: 0 }));
add(P('The specification requires the Assignment 2 submission to be included as an appendix, as the basis for the discussion in sections 3, 4 and 6.2 and so that this document is self-contained.'));
add(TODO('Appendix A — attach the complete Assignment 2 submission here', [
  'Attach the whole Assignment 2 submission, not an extract, including its own appendix — the Assignment 1 Software Requirements Specification.',
  'Sections 3 and 4 reference it by section: §3.1 for the candidate class list, §4 for the CRC cards, §5.1 for the design patterns, §6 for the bootstrap narrative and §7.1 to §7.4 for the four verification scenarios. Check those references still resolve once it is attached.',
  'If it is omitted, no marks are given for the design, discussion and reflection parts of this submission.'
]));
add(SPACER(200));
add(TODO('Submission checklist — delete this block before submitting', [
  'The specification requires the submission to have four parts.',
  '1.  The source code and executable code, packaged in a single archive, separate from this document.',
  '2.  This document as a single PDF, with the Assignment 2 submission attached as the appendix.',
  '3.  The completed and signed Assignment and Project Cover Sheet declaration form.',
  '4.  A contribution document signed by all group members, listing the time spent by each member on each significant part, describing each member’s contribution briefly and specifically, and providing evidence of genuine group collaboration including group review of all major parts and meeting minutes with time, place, attendees, issues discussed and decisions made.'
]));
// DOCUMENT ASSEMBLY
// ======================================================================
const numCfg = (ref) => ({
  reference: ref,
  levels: [{
    level: 0, format: LevelFormat.DECIMAL, text: '%1.', alignment: AlignmentType.START,
    style: { paragraph: { indent: { left: 460, hanging: 300 } } }
  }]
});

const doc = new Document({
  creator: 'Swinsoft Consulting — SWE30003 Group',
  title: 'SmartFM — Object Design Implementation and Reflection',
  description: 'SWE30003 Assignment 3',
  styles: {
    default: {
      document: { run: { font: 'Calibri', size: 21 }, paragraph: { spacing: { line: 276 } } },
      heading1: { run: { font: 'Calibri', size: 34, bold: true, color: ACCENT },
                  paragraph: { spacing: { before: 320, after: 160 } } },
      heading2: { run: { font: 'Calibri', size: 27, bold: true, color: ACCENT },
                  paragraph: { spacing: { before: 280, after: 130 } } },
      heading3: { run: { font: 'Calibri', size: 23, bold: true, color: '2E5496' },
                  paragraph: { spacing: { before: 220, after: 110 } } }
    }
  },
  numbering: {
    config: [
      {
        reference: 'bullets',
        levels: [
          { level: 0, format: LevelFormat.BULLET, text: '•', alignment: AlignmentType.START,
            style: { paragraph: { indent: { left: 460, hanging: 260 } } } },
          { level: 1, format: LevelFormat.BULLET, text: '◦', alignment: AlignmentType.START,
            style: { paragraph: { indent: { left: 900, hanging: 260 } } } }
        ]
      },
      numCfg('nums'), numCfg('nums2'), numCfg('nums3')
    ]
  },
  sections: [{
    properties: { page: { margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 } } },
    headers: {
      default: new Header({ children: [new Paragraph({
        alignment: AlignmentType.RIGHT,
        border: { bottom: { style: BorderStyle.SINGLE, size: 4, color: 'BFBFBF', space: 6 } },
        children: [new TextRun({ text: 'SmartFM — Object Design Implementation and Reflection   |   SWE30003 Assignment 3', size: 16, color: MUTED })]
      })] })
    },
    footers: {
      default: new Footer({ children: [new Paragraph({
        alignment: AlignmentType.CENTER,
        children: [new TextRun({ children: ['Page ', PageNumber.CURRENT, ' of ', PageNumber.TOTAL_PAGES], size: 16, color: MUTED })]
      })] })
    },
    children: doc_children
  }]
});

const out = process.argv[2] || 'SmartFM_A3_Report.docx';
Packer.toBuffer(doc).then(buf => { fs.writeFileSync(out, buf); console.log('written:', out, buf.length, 'bytes'); });
