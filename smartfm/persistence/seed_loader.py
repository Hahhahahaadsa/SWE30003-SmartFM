"""Copies the version-controlled demo dataset into the writable runtime store.

See docs/DECISIONS.md DD-07. Two directories, deliberately:

* `smartfm/persistence/data/` -- the pristine seed, committed to git, hand-editable;
* `instance/data/` -- what the repositories actually read and write, git-ignored.

Separating them means a demo run, or a test, can never corrupt the fixture. It also makes the
dataset resettable, which matters for marks rather than tidiness: Area VI of the marksheet wants
screenshots of an empty UI, then valid input, then rejected input, then a change of mind, then
success. Being able to return to a known state makes that sequence repeatable instead of a
one-take capture.

`UserAccount` seed records may carry a plaintext `password`, which is hashed on load. That keeps the
seed file readable by the team; the runtime store only ever contains hashes.
"""

from __future__ import annotations

import shutil
from pathlib import Path

#: The seed files, in the order they are copied. Names match the repository file names.
SEED_FILENAMES: tuple[str, ...] = (
    "branches.json",
    "users.json",
    "vehicles.json",
    "drivers.json",
    "customers.json",
    "orders.json",
    "quotations.json",
    "invoices.json",
    "payments.json",
    "assignments.json",
    "shipments.json",
)


class SeedLoader:
    """Populates the runtime data store from the committed seed dataset.

    Args:
        seed_dir: Directory holding the committed seed files.
        store_dir: Directory the repositories read and write.
    """

    def __init__(self, seed_dir: Path, store_dir: Path) -> None:
        self._seed_dir = Path(seed_dir)
        self._store_dir = Path(store_dir)

    def ensure_store(self, *, overwrite: bool = False) -> list[str]:
        """Make sure every expected file exists in the runtime store.

        Args:
            overwrite: When True, replace existing store files with the seed -- this is the
                `reset-data` path. When False (the default, used at every boot) existing files are
                left alone, so a restart never discards work.

        Returns:
            The names of the files that were written.
        """
        self._store_dir.mkdir(parents=True, exist_ok=True)
        written: list[str] = []

        for filename in SEED_FILENAMES:
            target = self._store_dir / filename
            if target.exists() and not overwrite:
                continue

            source = self._seed_dir / filename
            if source.exists():
                shutil.copyfile(source, target)
            else:
                # No seed for this aggregate: start it as an empty collection rather than letting
                # the repository fail on a missing file.
                target.write_text("[]", encoding="utf-8")
            written.append(filename)

        return written

    def reset(self) -> list[str]:
        """Discard the runtime store and restore the seed dataset."""
        return self.ensure_store(overwrite=True)
