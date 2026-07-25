## What this changes

<!-- One or two sentences. -->

## Task

<!-- WBS id from IMPLEMENTATION_PLAN.md §6, e.g. T20. -->

## Design impact

- [ ] No change to the frozen contract (domain entities, `Repository[T]`, controller signatures)
- [ ] Changes the frozen contract — **logged in `docs/DECISIONS.md`** and Member A tagged

> Contract drift is not patched locally (IMPLEMENTATION_PLAN.md §10). Raise it, log it, and the
> whole team updates together. Every such change is worth marks in Part I — do not lose it.

## Checks

- [ ] `black .` and `flake8 .` clean
- [ ] `pytest` passes
- [ ] New behaviour has a test
- [ ] Public methods have docstrings

## Evidence

<!-- Screenshot for any UI change. Area VI of the marksheet is worth 30 points — capture as you
     go rather than at the end. -->
