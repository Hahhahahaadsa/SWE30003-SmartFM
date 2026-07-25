"""A `Repository[T]` backed by one JSON file per aggregate type.

The specification permits files instead of a database. This is the only class in the system that
knows storage is JSON: entities produce plain dictionaries (DD-02) and services depend on the
`Repository` abstraction, so nothing above this file would change if it were replaced.

**Consistency model.** Records are held in memory and the whole file is rewritten on every change.
That is the right trade for this system -- A2 assumption A3 puts the load at 50-100 orders per
branch per day, so the largest file stays in the low thousands of records, and rewriting a few
hundred kilobytes is imperceptible. It also makes every write atomic at the aggregate-type level.
It would be the wrong trade at a scale this system is not built for.

**Durability.** Writes go to a temporary file which is then moved over the target. `os.replace` is
atomic on both POSIX and Windows, so an interrupted write cannot leave a half-written JSON file --
the previous version survives intact. Without this, a crash mid-write loses the entire file, which
in a file-backed system means losing every order.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Generic, TypeVar

from smartfm.core.errors import ConflictError, NotFoundError
from smartfm.core.ids import IdGenerator
from smartfm.domain.entity import Entity
from smartfm.persistence.repository import Repository

T = TypeVar("T", bound=Entity)


class JsonRepository(Repository[T], Generic[T]):
    """Stores aggregates of one type in a single JSON file.

    Args:
        file_path: The JSON file backing this repository.
        entity_cls: The aggregate class, used for `from_dict` and for error messages.
        id_generator: Shared allocator. Every id loaded is reported to it so a restart cannot
            re-issue an id that is already in use.
    """

    def __init__(
        self,
        file_path: Path,
        entity_cls: type[T],
        id_generator: IdGenerator,
    ) -> None:
        self._file_path = Path(file_path)
        self._entity_cls = entity_cls
        self._id_generator = id_generator
        self._lock = threading.RLock()
        self._records: dict[str, T] = {}
        self._load()

    @property
    def entity_name(self) -> str:
        """Return the aggregate type's display name."""
        return self._entity_cls.__name__

    @property
    def file_path(self) -> Path:
        """Return the JSON file backing this repository."""
        return self._file_path

    def next_id(self) -> str:
        """Return a fresh identifier for this aggregate type, e.g. `ORD-0008`."""
        return self._id_generator.next_id(self._entity_cls.id_prefix)

    def add(self, entity: T) -> T:
        """Store a new aggregate.

        Raises:
            ConflictError: If the id is already in use.
        """
        with self._lock:
            if entity.id in self._records:
                raise ConflictError(f"{self.entity_name} {entity.id} already exists.")
            self._records[entity.id] = entity
            self._save()
        return entity

    def get(self, entity_id: str) -> T | None:
        """Return the aggregate with `entity_id`, or None."""
        with self._lock:
            return self._records.get(entity_id)

    def update(self, entity: T) -> T:
        """Persist changes to an existing aggregate.

        Raises:
            NotFoundError: If the aggregate is not stored.
        """
        with self._lock:
            if entity.id not in self._records:
                raise NotFoundError(f"No {self.entity_name} found with id {entity.id}.")
            self._records[entity.id] = entity
            self._save()
        return entity

    def save(self, entity: T) -> T:
        """Add the aggregate if it is new, otherwise update it.

        A convenience for controllers that do not care which it is. `add` and `update` remain
        separate because most callers *do* care, and silently creating something a caller expected
        to already exist hides bugs.
        """
        with self._lock:
            if entity.id in self._records:
                return self.update(entity)
            return self.add(entity)

    def delete(self, entity_id: str) -> None:
        """Remove the aggregate with `entity_id`.

        Raises:
            NotFoundError: If the aggregate is not stored.
        """
        with self._lock:
            if entity_id not in self._records:
                raise NotFoundError(f"No {self.entity_name} found with id {entity_id}.")
            del self._records[entity_id]
            self._save()

    def list_all(self) -> list[T]:
        """Return every stored aggregate, in insertion order."""
        with self._lock:
            return list(self._records.values())

    def reload(self) -> None:
        """Discard the in-memory copy and re-read the file. Used by tests and `reset-data`."""
        with self._lock:
            self._records.clear()
            self._load()

    def _load(self) -> None:
        """Read the backing file into memory, creating it if it does not exist."""
        if not self._file_path.exists():
            self._file_path.parent.mkdir(parents=True, exist_ok=True)
            self._write_json([])
            return

        raw = self._file_path.read_text(encoding="utf-8").strip()
        rows: list[dict[str, Any]] = json.loads(raw) if raw else []

        for row in rows:
            entity = self._entity_cls.from_dict(row)
            self._records[entity.id] = entity
            self._id_generator.observe(entity.id)

    def _save(self) -> None:
        """Write every in-memory record back to the file."""
        self._write_json([entity.to_dict() for entity in self._records.values()])

    def _write_json(self, rows: list[dict[str, Any]]) -> None:
        """Write `rows` atomically -- temporary file, then move over the target."""
        self._file_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self._file_path.with_suffix(".tmp")
        temp_path.write_text(
            json.dumps(rows, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        os.replace(temp_path, self._file_path)
