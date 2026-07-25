"""The `Repository[T]` abstraction.

This is the contract the whole system codes against, frozen at milestone M0. It is what makes the
implementation plan's decoupling work: the four business areas hand data to one another through
persisted state rather than by calling each other's controllers, and that is only safe if every
area reaches storage the same way.

Dependency Inversion in practice -- services depend on this abstraction, never on `JsonRepository`.
Swapping JSON for a database means writing one new subclass and changing one line of the composition
root; no service, route, or entity changes. That is the Protected Variations the design is buying,
and it is the concrete realisation of the Repository architectural style from Lecture 8.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Callable, Generic, TypeVar

from smartfm.core.errors import NotFoundError
from smartfm.domain.entity import Entity

T = TypeVar("T", bound=Entity)


class Repository(ABC, Generic[T]):
    """Collection-like access to aggregates of one type.

    Intentionally narrow. There is no `query(sql)` or `find_by(**kwargs)`: a generic query surface
    would leak storage assumptions into callers and become impossible to reimplement over a
    different backend. Callers filter with `find`, which is a plain Python predicate and works
    identically whatever the storage is.
    """

    @abstractmethod
    def add(self, entity: T) -> T:
        """Store a new aggregate and return it.

        Raises:
            ConflictError: If an aggregate with the same id already exists.
        """

    @abstractmethod
    def get(self, entity_id: str) -> T | None:
        """Return the aggregate with `entity_id`, or None if there is none."""

    @abstractmethod
    def update(self, entity: T) -> T:
        """Persist changes to an existing aggregate and return it.

        Raises:
            NotFoundError: If the aggregate is not stored.
        """

    @abstractmethod
    def delete(self, entity_id: str) -> None:
        """Remove the aggregate with `entity_id`.

        Raises:
            NotFoundError: If the aggregate is not stored.
        """

    @abstractmethod
    def list_all(self) -> list[T]:
        """Return every stored aggregate."""

    def get_or_raise(self, entity_id: str) -> T:
        """Return the aggregate with `entity_id`, or raise.

        The counterpart to DD-01: because cross-aggregate references are plain ID strings, there is
        no compile-time guarantee that one points at a live object. This turns a dangling reference
        into an explicit 404 at the point of use, rather than an `AttributeError` on `None` several
        frames later.

        Raises:
            NotFoundError: If the aggregate is not stored.
        """
        entity = self.get(entity_id)
        if entity is None:
            raise NotFoundError(f"No {self.entity_name} found with id {entity_id}.")
        return entity

    def find(self, predicate: Callable[[T], bool]) -> list[T]:
        """Return every stored aggregate satisfying `predicate`."""
        return [entity for entity in self.list_all() if predicate(entity)]

    def find_one(self, predicate: Callable[[T], bool]) -> T | None:
        """Return the first stored aggregate satisfying `predicate`, or None."""
        for entity in self.list_all():
            if predicate(entity):
                return entity
        return None

    def count(self) -> int:
        """Return the number of stored aggregates."""
        return len(self.list_all())

    @property
    @abstractmethod
    def entity_name(self) -> str:
        """Return the aggregate type's display name, used in error messages."""
