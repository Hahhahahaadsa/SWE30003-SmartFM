"""Base class for aggregate roots.

`Entity` supplies exactly two things: identity semantics, and the serialization contract. It
deliberately supplies nothing else -- no `save()`, no repository reference, no framework base
class. Under DD-04 entities are pure and never reach into infrastructure; controllers orchestrate.

Identity is by id, not by value: two `Order` objects with the same id are the same order even if
one has been modified, which is what lets a repository return a fresh instance without breaking
equality. Value objects (Address, Cargo, ...) get the opposite treatment -- frozen dataclasses
compared by value.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class Entity(ABC):
    """An object with a stable identity that outlives any particular in-memory instance."""

    #: Identifier prefix used by `IdGenerator`, e.g. "ORD". Subclasses must override.
    id_prefix: str = "ENT"

    def __init__(self, entity_id: str) -> None:
        """Initialise with an immutable identity.

        Args:
            entity_id: The aggregate's identifier, allocated by `IdGenerator`.
        """
        self._id = entity_id

    @property
    def id(self) -> str:
        """Return the identifier. Read-only: an aggregate's identity never changes."""
        return self._id

    @abstractmethod
    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary representing this entity."""

    @classmethod
    @abstractmethod
    def from_dict(cls, data: dict[str, Any]) -> "Entity":
        """Rebuild an entity from a dictionary produced by `to_dict`."""

    def __eq__(self, other: object) -> bool:
        """Two entities are equal when they are the same type with the same id."""
        if not isinstance(other, Entity):
            return NotImplemented
        return type(self) is type(other) and self._id == other._id

    def __hash__(self) -> int:
        return hash((type(self).__name__, self._id))

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self._id}>"
