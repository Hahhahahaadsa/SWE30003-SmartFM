"""The domain layer: entities, value objects, enumerations, the payment Strategy family.

Pure Python. This package must never import Flask, `json`, `os`, or anything from `persistence`,
`services`, or `api`. Entities produce plain dictionaries and let the persistence layer decide what
to do with them (docs/DECISIONS.md DD-02); they never call a repository (DD-04).
"""
