"""Manual smoke check: boots the app, exercises the auth flow, and prints the loaded data.

Not part of the pytest suite -- this is the "evidence of compilation and correct execution" script
(marksheet Area VI), giving a single command whose output shows the system starting and working.

    python smoke_check.py
"""

from __future__ import annotations

from smartfm.app import create_app
from smartfm.services.smartfm_system import SmartFMSystem


def main() -> None:
    """Boot the application and report on each step."""
    app = create_app("development")
    client = app.test_client()

    print("=== Route checks ===")
    print(f"GET  /         -> {client.get('/').status_code}  (302 = redirected to login)")
    print(f"GET  /login    -> {client.get('/login').status_code}")

    response = client.post(
        "/login",
        data={"username": "hcm.manager", "password": "manager123"},
        follow_redirects=True,
    )
    signed_in = b"Pham Minh Chau" in response.data
    print(f"POST /login    -> {response.status_code}  (name shown on page: {signed_in})")
    print(f"GET  /         -> {client.get('/').status_code}  (200 = signed in)")
    print(f"POST /logout   -> {client.post('/logout').status_code}  (302 = signed out)")

    # Must be signed out first: the login view redirects an already-authenticated visitor, so
    # posting bad credentials while signed in would report a 302 and prove nothing.
    bad = client.post("/login", data={"username": "hcm.manager", "password": "wrong"})
    print(f"POST /login    -> {bad.status_code}  (401 = bad credentials rejected)")
    blank = client.post("/login", data={"username": "", "password": ""})
    print(f"POST /login    -> {blank.status_code}  (401 = blank input rejected)")

    system = SmartFMSystem.instance()
    print("\n=== Data store ===")
    print(f"location   : {system.store_dir}")
    print(
        f"reference  : {system.branches.count()} branches, "
        f"{system.users.count()} users, "
        f"{system.vehicles.count()} vehicles, "
        f"{system.drivers.count()} drivers, "
        f"{system.customers.count()} customers"
    )
    print(
        f"operational: {system.orders.count()} orders, "
        f"{system.invoices.count()} invoices, "
        f"{system.payments.count()} payments, "
        f"{system.shipments.count()} shipments"
    )

    print("\n=== Partial payment (A2 assumption A8, decision DD-04) ===")
    invoice = system.invoices.get("INV-0002")
    print(
        f"{invoice.id}: billed {invoice.billed_amount_vnd:>12,.0f} VND | "
        f"paid {invoice.amount_paid_vnd:>12,.0f} VND | "
        f"balance {invoice.balance_vnd:>12,.0f} VND | {invoice.status.label}"
    )

    print("\n=== Next allocated ids (continue past the seed) ===")
    print(f"order {system.orders.next_id()} | invoice {system.invoices.next_id()}")


if __name__ == "__main__":
    main()
