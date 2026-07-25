"""Tests for the bootstrap chain, authentication, and the route guards.

These are the M1 acceptance tests: the milestone is defined as *the app boots, login works against
seeded accounts, the repositories read and write, and the seed data loads*. Each of those is
asserted below.
"""

from __future__ import annotations

import pytest

from smartfm.core.errors import AuthenticationError
from smartfm.persistence.seed_loader import SEED_FILENAMES
from smartfm.services.smartfm_system import SmartFMSystem


class TestBootstrap:
    def test_every_repository_is_wired(self, system):
        """The A2 Sec.6 creation chain, realised: the root owns one repository per aggregate."""
        for name in (
            "branches",
            "users",
            "vehicles",
            "drivers",
            "customers",
            "quotations",
            "orders",
            "invoices",
            "payments",
            "assignments",
            "shipments",
        ):
            assert getattr(system, name) is not None

    def test_all_four_controllers_are_wired(self, system):
        """A2's control layer, preserved: one controller per use-case group, no god controller."""
        assert system.order_controller is not None
        assert system.assignment_controller is not None
        assert system.payment_controller is not None
        assert system.reporting_controller is not None

    def test_controllers_share_the_one_composition_root(self, system):
        """Constructor injection, not a global lookup -- so tests can isolate the whole system."""
        assert system.order_controller._system is system
        assert system.payment_controller._system is system

    def test_the_seed_dataset_is_loaded(self, system):
        assert system.branches.count() >= 3
        assert system.users.count() >= 5
        assert system.vehicles.count() >= 5
        assert system.customers.count() >= 3

    def test_transactional_seed_data_lets_ba3_and_ba4_run_standalone(self, system):
        """The specification requires each area to work despite depending on others."""
        assert system.invoices.count() >= 3
        assert system.payments.count() >= 1
        assert system.shipments.count() >= 1

    def test_every_expected_store_file_is_created(self, system):
        for filename in SEED_FILENAMES:
            assert (system.store_dir / filename).exists(), filename

    def test_ids_continue_past_the_seed(self, system):
        """The generator observed the seeded ids, so the next order cannot collide with ORD-0003."""
        assert system.orders.next_id() > "ORD-0003"

    def test_seed_passwords_are_hashed_on_load(self, system):
        """The seed file is readable plaintext; the runtime store must never be."""
        account = system.users.find_one(lambda user: user.username == "admin")
        assert account.password_hash.startswith("pbkdf2$")
        assert "admin123" not in account.password_hash

    def test_reset_restores_the_seed(self, system):
        system.customers.delete("CUS-0001")
        assert system.customers.get("CUS-0001") is None
        system.reset_data()
        assert system.customers.get("CUS-0001") is not None

    def test_a_restart_does_not_discard_existing_data(self, tmp_path):
        """`ensure_store` must not overwrite -- otherwise every reboot wipes the day's work."""
        store = tmp_path / "data"
        first = SmartFMSystem.initialise(store_dir=store)
        first.customers.delete("CUS-0001")

        SmartFMSystem.reset()
        second = SmartFMSystem.initialise(store_dir=store)
        assert second.customers.get("CUS-0001") is None


class TestSingleton:
    def test_instance_returns_the_initialised_system(self, system):
        assert SmartFMSystem.instance() is system

    def test_accessing_before_initialisation_fails_loudly(self):
        """Silently constructing a default would let a misconfigured deploy write anywhere."""
        SmartFMSystem.reset()
        with pytest.raises(RuntimeError, match="not been initialised"):
            SmartFMSystem.instance()


class TestAuthentication:
    def test_correct_credentials_return_the_account(self, system):
        assert system.authenticate("hcm.staff", "staff123").full_name == "Nguyen Thi Lan"

    def test_username_matching_is_case_insensitive(self, system):
        assert system.authenticate("HCM.STAFF", "staff123") is not None

    def test_wrong_password_is_rejected(self, system):
        with pytest.raises(AuthenticationError):
            system.authenticate("hcm.staff", "wrong")

    def test_unknown_user_is_rejected(self, system):
        with pytest.raises(AuthenticationError):
            system.authenticate("nobody", "staff123")

    def test_the_message_does_not_reveal_which_usernames_exist(self, system):
        """Distinct messages for the two cases would enumerate valid accounts."""
        with pytest.raises(AuthenticationError) as unknown:
            system.authenticate("nobody", "x")
        with pytest.raises(AuthenticationError) as wrong:
            system.authenticate("hcm.staff", "x")
        assert str(unknown.value) == str(wrong.value)

    @pytest.mark.parametrize("username,password", [("", ""), (None, None), ("hcm.staff", "")])
    def test_empty_credentials_are_rejected(self, system, username, password):
        with pytest.raises(AuthenticationError):
            system.authenticate(username, password)


class TestLoginRoutes:
    def test_the_login_page_renders(self, client):
        response = client.get("/login")
        assert response.status_code == 200
        assert b"Sign in to SmartFM" in response.data

    def test_valid_credentials_sign_the_user_in(self, client):
        response = client.post(
            "/login", data={"username": "hcm.staff", "password": "staff123"}, follow_redirects=True
        )
        assert response.status_code == 200
        assert b"Nguyen Thi Lan" in response.data

    def test_invalid_credentials_are_rejected_with_a_message(self, client):
        response = client.post("/login", data={"username": "hcm.staff", "password": "wrong"})
        assert response.status_code == 401
        assert b"Incorrect username or password" in response.data

    def test_the_username_survives_a_failed_attempt(self, client):
        """Clearing the form on failure makes the user retype what was already correct."""
        response = client.post("/login", data={"username": "hcm.staff", "password": "wrong"})
        assert b'value="hcm.staff"' in response.data

    def test_a_blank_submission_is_rejected(self, client):
        assert client.post("/login", data={"username": "", "password": ""}).status_code == 401


class TestRouteGuards:
    def test_the_dashboard_redirects_an_anonymous_visitor_to_login(self, client):
        response = client.get("/")
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]

    def test_the_original_destination_is_preserved(self, client):
        """So the user lands where they were going, not on a generic dashboard."""
        assert "next=/" in client.get("/").headers["Location"]

    def test_a_signed_in_user_reaches_the_dashboard(self, signed_in_client):
        response = signed_in_client.get("/")
        assert response.status_code == 200
        assert b"Welcome" in response.data

    def test_the_dashboard_shows_the_user_branch(self, signed_in_client):
        assert b"Ho Chi Minh City Head Office" in signed_in_client.get("/").data

    def test_sign_out_ends_the_session(self, signed_in_client):
        signed_in_client.post("/logout", follow_redirects=True)
        assert signed_in_client.get("/").status_code == 302

    def test_sign_out_rejects_a_get(self, signed_in_client):
        """A GET logout can be triggered by any page embedding the URL as an image."""
        assert signed_in_client.get("/logout").status_code == 405

    def test_an_open_redirect_is_not_followed(self, client):
        """`next` must stay inside this app -- a login page is where this gets exploited."""
        response = client.post(
            "/login?next=https://evil.example.com",
            data={"username": "hcm.staff", "password": "staff123"},
        )
        assert "evil.example.com" not in response.headers.get("Location", "")

    def test_an_unknown_page_returns_404(self, signed_in_client):
        assert signed_in_client.get("/no-such-page").status_code == 404
