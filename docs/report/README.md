# Report build

`build_report.js` generates `SmartFM_A3_Report.docx` from source, so the report can be
regenerated after edits rather than being hand-maintained in Word.

```bash
npm install docx
node build_report.js ../../SmartFM_A3_Report.docx
```

Sections marked `OUTSTANDING` in the generated document are the gaps: rendered diagrams,
demonstration evidence, the Assignment 2 appendix, the cover sheet and the contribution
document. Each block states what it is blocked on and who owns it.

Once the outstanding items are filled in Word, stop regenerating from this script — edit the
`.docx` directly, or the inserted figures will be lost.
