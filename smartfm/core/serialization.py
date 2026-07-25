"""The serialization contract between the domain and the persistence layer.

This protocol is the whole of docs/DECISIONS.md DD-02. The split of responsibility is:

* the **entity** knows its own field structure and produces a plain dictionary -- Information
  Expert, and no other class can know what fields an `Invoice` has;
* the **repository** knows the storage format and performs the I/O -- that the dictionary becomes
  UTF-8 JSON written atomically to a named file.

So the domain never imports `json`, `os`, or Flask, and swapping JSON for a database would not
touch a single entity. `Repository[T]` is bound to this protocol rather than to any concrete
entity, which is what makes the dependency point inwards.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class Serializable(Protocol):
    """An object that can round-trip through a plain dictionary.

    `runtime_checkable` allows `isinstance` checks in tests; it verifies only that the methods
    exist, which is all the repository needs to assume.
    """

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary representing this object."""
        ...

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Any:
        """Rebuild an instance from a dictionary previously produced by `to_dict`."""
        ...
