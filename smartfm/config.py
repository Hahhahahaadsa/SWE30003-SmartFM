"""Application configuration.

Three named configurations rather than scattered `os.environ` reads, so what changes between
development, testing and production is visible in one place.
"""

from __future__ import annotations

import os
from pathlib import Path

#: Repository root -- two levels up from this file (smartfm/config.py -> smartfm -> root).
BASE_DIR = Path(__file__).resolve().parent.parent


class Config:
    """Base configuration. Values here apply unless a subclass overrides them."""

    #: Signs the session cookie. Overridden from the environment in production -- see
    #: `ProductionConfig`, which refuses to start without it.
    SECRET_KEY = os.environ.get("SMARTFM_SECRET_KEY", "dev-only-not-for-production")

    #: Directory the repositories read and write. Git-ignored; populated from the seed on first
    #: boot (docs/DECISIONS.md DD-07).
    DATA_DIR = BASE_DIR / "instance" / "data"

    #: Committed seed dataset.
    SEED_DIR = BASE_DIR / "smartfm" / "persistence" / "data"

    TESTING = False

    #: Reject form submissions above this size. A crude but effective guard against a
    #: multi-megabyte field being parsed into memory.
    MAX_CONTENT_LENGTH = 1 * 1024 * 1024


class DevelopmentConfig(Config):
    """Local development: templates reload, errors show a traceback."""

    DEBUG = True


class TestingConfig(Config):
    """Automated tests.

    `DATA_DIR` is deliberately left as the default: every test overrides it with a `tmp_path`
    fixture, so a test run can never touch a real data store.
    """

    TESTING = True
    DEBUG = False
    SECRET_KEY = "testing-secret-key"
    WTF_CSRF_ENABLED = False


class ProductionConfig(Config):
    """Deployment.

    Refuses to start without a real `SMARTFM_SECRET_KEY`. Failing loudly is the point: a production
    app silently signing sessions with the development key would let anyone forge a session, and the
    failure would be invisible.
    """

    DEBUG = False

    def __init__(self) -> None:
        secret = os.environ.get("SMARTFM_SECRET_KEY")
        if not secret:
            raise RuntimeError(
                "SMARTFM_SECRET_KEY must be set in the environment for production. "
                "Refusing to start with the development key."
            )
        self.SECRET_KEY = secret


#: Lookup used by `create_app`.
CONFIGURATIONS: dict[str, type[Config]] = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
