"""Password hashing.

Kept out of the domain layer on purpose (docs/DECISIONS.md DD-11): `UserAccount` must be able to
verify a password without knowing that PBKDF2 exists. Flask bundles `werkzeug.security`, which
would do the same job, but importing it into an entity would put a web framework inside the domain
and break the layering rule the whole persistence design depends on. The standard library is
enough here.

Scope: this is a coursework authentication mechanism -- no rate limiting, rotation, or lockout.
The specification requires user activities to be carried out, not a hardened credential store.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

_ALGORITHM = "sha256"
_ITERATIONS = 120_000
_SALT_BYTES = 16


def hash_password(password: str) -> str:
    """Return a salted PBKDF2 hash of `password`, encoded as `pbkdf2$iterations$salt$hash`."""
    salt = secrets.token_hex(_SALT_BYTES)
    digest = _derive(password, salt, _ITERATIONS)
    return f"pbkdf2${_ITERATIONS}${salt}${digest}"


def verify_password(password: str, encoded: str) -> bool:
    """Return True if `password` matches the stored `encoded` hash.

    Returns False rather than raising on a malformed hash: a corrupt stored credential is an
    authentication failure, not a crash, and callers should not have to guard every check.
    """
    try:
        scheme, iterations, salt, expected = encoded.split("$")
    except (ValueError, AttributeError):
        return False
    if scheme != "pbkdf2":
        return False
    try:
        digest = _derive(password, salt, int(iterations))
    except ValueError:
        return False
    # Constant-time comparison, so verification time does not leak how much of the hash matched.
    return hmac.compare_digest(digest, expected)


def _derive(password: str, salt: str, iterations: int) -> str:
    """Return the PBKDF2 digest of `password` as a hex string."""
    raw = hashlib.pbkdf2_hmac(_ALGORITHM, password.encode(), salt.encode(), iterations)
    return raw.hex()
