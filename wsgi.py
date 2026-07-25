"""WSGI entry point.

The first link in the bootstrap chain documented in `smartfm/app.py`. Kept to almost nothing on
purpose: everything interesting happens in `create_app`, which is what lets a test build the same
application against a temporary data directory.

Run in development:

    flask --app wsgi run --debug

Run under a production server:

    SMARTFM_SECRET_KEY=... SMARTFM_ENV=production waitress-serve --port=8000 wsgi:app
"""

from __future__ import annotations

import os

from smartfm.app import create_app

app = create_app(os.environ.get("SMARTFM_ENV", "development"))


if __name__ == "__main__":
    app.run(debug=True)
