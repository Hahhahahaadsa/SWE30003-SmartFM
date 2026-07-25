"""The `UserAccount` aggregate."""

from __future__ import annotations

from typing import Any

from smartfm.core.security import hash_password, verify_password
from smartfm.core.validation import Validator
from smartfm.domain.entity import Entity
from smartfm.domain.enums import Role


class UserAccount(Entity):
    """A staff account, carrying the role that determines what its holder may do.

    A2 simplification: the several staff categories (branch staff, fleet manager, branch manager,
    head-office manager, administrator) are modelled as a role held by one `UserAccount`, not a
    class per role. **Preserved unchanged** -- a justified non-change. Nothing in the detailed
    design created a reason to introduce inheritance: the roles differ only in permissions, which
    is data, and a subclass per role would multiply classes without adding behaviour.

    The password hash is stored, never the password. Hashing itself lives in `core.security` so
    this entity does not depend on a particular algorithm (DD-11).
    """

    id_prefix = "USR"

    def __init__(
        self,
        entity_id: str,
        username: str,
        full_name: str,
        role: Role,
        branch_id: str,
        password_hash: str,
    ) -> None:
        """Initialise an account from an *already hashed* password.

        Use `create` when starting from a plaintext password; this constructor is what
        `from_dict` calls, and it must not re-hash an existing hash.
        """
        super().__init__(entity_id)
        self.username = Validator.required_text(username, "Username", max_length=50).lower()
        self.full_name = Validator.required_text(full_name, "Full name")
        self.role = role
        self.branch_id = Validator.required_text(branch_id, "Branch")
        self.password_hash = password_hash

    @classmethod
    def create(
        cls,
        entity_id: str,
        username: str,
        full_name: str,
        role: Role,
        branch_id: str,
        password: str,
    ) -> "UserAccount":
        """Create an account, hashing `password` on the way in."""
        password = Validator.required_text(password, "Password", max_length=128)
        if len(password) < 6:
            from smartfm.core.errors import ValidationError

            raise ValidationError("Password must be at least 6 characters.", "password")
        return cls(entity_id, username, full_name, role, branch_id, hash_password(password))

    def verify_password(self, password: str) -> bool:
        """Return True if `password` matches this account's stored hash."""
        return verify_password(password, self.password_hash)

    @property
    def can_approve_assignments(self) -> bool:
        """Return True if this account may approve a vehicle assignment (A2 assumption A6)."""
        return self.role.can_approve_assignments

    @property
    def can_view_reports(self) -> bool:
        """Return True if this account may generate management reports."""
        return self.role.can_view_reports

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "username": self.username,
            "full_name": self.full_name,
            "role": self.role.value,
            "branch_id": self.branch_id,
            "password_hash": self.password_hash,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "UserAccount":
        """Rebuild an account from a dictionary.

        Supports a plaintext `password` key so the seed file stays human-readable and editable;
        it is hashed on load and never written back in plaintext.
        """
        if "password_hash" in data:
            password_hash = data["password_hash"]
        else:
            password_hash = hash_password(data["password"])
        return cls(
            entity_id=data["id"],
            username=data["username"],
            full_name=data["full_name"],
            role=Role.parse(data["role"], "Role"),
            branch_id=data["branch_id"],
            password_hash=password_hash,
        )
