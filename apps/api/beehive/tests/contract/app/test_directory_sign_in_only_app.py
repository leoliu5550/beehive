# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
With LDAP enabled, the directory decides who gets in. Every other way to sign in, sign up or set a
password is refused by the server, so that somebody who is disabled in the directory stays out. So
is changing the email of an account, which belongs to the directory.
"""

import json
import uuid
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client
from django.utils import timezone

from beehive.authentication.adapter.error import AUTHENTICATION_ERROR_CODES
from beehive.authentication.views.app.password_management import generate_password_token
from beehive.db.models import User
from beehive.license.models import Instance, InstanceAdmin
from beehive.settings.redis import redis_instance

EMAIL = "alice@example.test"
NEW_EMAIL = "new@example.test"
PASSWORD = "a-Much-Stronger-Pass-2024!"
NEW_PASSWORD = "another-Strong-Pass-2025!"
CODE = "12345678"

ERROR_CODE = AUTHENTICATION_ERROR_CODES["DIRECTORY_SIGN_IN_ONLY"]
ERROR = {"error_code": ERROR_CODE, "error_message": "DIRECTORY_SIGN_IN_ONLY"}
APPS = ["/auth/", "/auth/spaces/"]


@pytest.fixture(autouse=True)
def instance(db):
    def clear():
        cache.delete_pattern("throttle_authentication_*")
        cache.delete_pattern("forgot_password_issued:*")
        cache.delete("/api/instances/")
        for email in (EMAIL, NEW_EMAIL):
            for key in redis_instance().scan_iter(f"magic_{email}*"):
                redis_instance().delete(key)

    clear()
    yield Instance.objects.create(
        instance_name="Test Instance",
        instance_id=str(uuid.uuid4()),
        current_version="1.0.0",
        domain="http://localhost:8000",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )
    clear()


@pytest.fixture
def ldap_on(monkeypatch):
    monkeypatch.setenv("IS_LDAP_ENABLED", "1")


@pytest.fixture
def ldap_off(monkeypatch):
    monkeypatch.setenv("IS_LDAP_ENABLED", "0")


@pytest.fixture
def alice(db):
    user = User.objects.create(email=EMAIL, username="alice", is_email_verified=True)
    user.set_password(PASSWORD)
    user.save()
    return user


@pytest.fixture
def client():
    return Client(HTTP_USER_AGENT="Mozilla/5.0")


@pytest.fixture
def mails():
    """The names of the mail tasks that were queued"""
    sent = []
    tasks = {
        "code": "beehive.authentication.views.{}.magic.magic_link.delay",
        "reset": "beehive.authentication.views.{}.password_management.forgot_password.delay",
    }
    patches = [
        patch(path.format(app), side_effect=lambda *args, name=name: sent.append(name))
        for name, path in tasks.items()
        for app in ("app", "space")
    ]
    for item in patches:
        item.start()
    yield sent
    for item in patches:
        item.stop()


def store_code(email):
    """A code that was mailed, e.g. just before LDAP was enabled"""
    redis_instance().set(f"magic_{email}", json.dumps({"email": email, "token": CODE}), ex=600)


def post_json(client, path, data):
    return client.post(path, data, content_type="application/json")


def redirect_params(response):
    assert response.status_code == 302
    return {key: values[0] for key, values in parse_qs(urlparse(response.url).query).items()}


def assert_redirected_with_error(response, app):
    params = redirect_params(response)
    assert params["error_code"] == str(ERROR_CODE)
    assert params["error_message"] == "DIRECTORY_SIGN_IN_ONLY"
    assert urlparse(response.url).path.startswith("/spaces") == (app == "/auth/spaces/")


def assert_signed_out(client):
    assert "_auth_user_id" not in client.session


@pytest.mark.contract
@pytest.mark.parametrize("app", APPS)
class TestClosedWithLDAP:
    @pytest.mark.parametrize("email", [EMAIL, NEW_EMAIL])
    def test_no_code_is_mailed(self, client, ldap_on, alice, mails, app, email):
        response = post_json(client, f"{app}magic-generate/", {"email": email})

        assert (response.status_code, response.json()) == (400, ERROR)
        assert mails == []
        assert not redis_instance().exists(f"magic_{email}")

    def test_valid_code_does_not_sign_in(self, client, ldap_on, alice, app):
        store_code(EMAIL)

        response = client.post(f"{app}magic-sign-in/", {"email": EMAIL, "code": CODE})

        assert_redirected_with_error(response, app)
        assert_signed_out(client)

    def test_valid_code_does_not_sign_up(self, client, ldap_on, app):
        store_code(NEW_EMAIL)

        response = client.post(f"{app}magic-sign-up/", {"email": NEW_EMAIL, "code": CODE})

        assert_redirected_with_error(response, app)
        assert_signed_out(client)
        assert not User.objects.filter(email=NEW_EMAIL).exists()

    # The answer must not tell whether the account exists
    @pytest.mark.parametrize("email", [EMAIL, NEW_EMAIL])
    def test_sign_up(self, client, ldap_on, alice, app, email):
        response = client.post(f"{app}sign-up/", {"email": email, "password": PASSWORD, "next_path": "/invitations"})

        assert_redirected_with_error(response, app)
        assert redirect_params(response)["next_path"] == "/invitations"
        assert_signed_out(client)
        assert User.objects.count() == 1

    @pytest.mark.parametrize("email", [EMAIL, NEW_EMAIL])
    def test_forgot_password_sends_no_mail(self, client, ldap_on, alice, mails, app, email):
        response = post_json(client, f"{app}forgot-password/", {"email": email})

        assert (response.status_code, response.json()) == (400, ERROR)
        assert mails == []

    def test_reset_link_does_not_set_a_password(self, client, ldap_on, alice, app):
        uidb64, token = generate_password_token(alice)

        response = client.post(f"{app}reset-password/{uidb64}/{token}/", {"password": NEW_PASSWORD})

        assert_redirected_with_error(response, app)
        alice.refresh_from_db()
        assert alice.check_password(PASSWORD)


@pytest.mark.contract
class TestPasswordOfSignedInUser:
    def test_change_password_with_ldap(self, client, ldap_on, alice):
        client.force_login(alice)

        response = post_json(
            client, "/auth/change-password/", {"old_password": PASSWORD, "new_password": NEW_PASSWORD}
        )

        assert (response.status_code, response.json()) == (400, ERROR)
        alice.refresh_from_db()
        assert alice.check_password(PASSWORD)

    def test_set_password_with_ldap(self, client, ldap_on, alice):
        User.objects.filter(pk=alice.pk).update(is_password_autoset=True)
        client.force_login(alice)

        response = post_json(client, "/auth/set-password/", {"password": NEW_PASSWORD})

        assert (response.status_code, response.json()) == (400, ERROR)
        alice.refresh_from_db()
        assert alice.check_password(PASSWORD)
        assert alice.is_password_autoset

    @pytest.mark.parametrize("path", ["/auth/change-password/", "/auth/set-password/"])
    def test_signed_out_is_still_unauthorized(self, client, ldap_on, path):
        assert post_json(client, path, {}).status_code == 401

    def test_change_password_without_ldap(self, client, ldap_off, alice):
        client.force_login(alice)

        response = post_json(
            client, "/auth/change-password/", {"old_password": PASSWORD, "new_password": NEW_PASSWORD}
        )

        assert response.status_code == 200
        alice.refresh_from_db()
        assert alice.check_password(NEW_PASSWORD)

    def test_set_password_without_ldap(self, client, ldap_off, alice):
        User.objects.filter(pk=alice.pk).update(is_password_autoset=True)
        client.force_login(alice)

        assert post_json(client, "/auth/set-password/", {"password": NEW_PASSWORD}).status_code == 200
        alice.refresh_from_db()
        assert alice.check_password(NEW_PASSWORD)


@pytest.mark.contract
class TestEmailOfSignedInUser:
    CODE_PATH = "/api/users/me/email/generate-code/"
    CHANGE_PATH = "/api/users/me/email/"

    @pytest.fixture
    def email_tasks(self):
        with (
            patch("beehive.app.views.user.base.send_email_update_magic_code.delay") as code,
            patch("beehive.app.views.user.base.send_email_update_confirmation.delay") as confirmation,
        ):
            yield code, confirmation

    @pytest.fixture(autouse=True)
    def signed_in(self, client, alice):
        def clear():
            for pattern in ("throttle_email_verification_*", "email_update_*", "magic_email_update_*"):
                cache.delete_pattern(pattern)

        clear()
        client.force_login(alice)
        yield
        clear()

    def test_no_code_is_mailed_with_ldap(self, client, ldap_on, email_tasks):
        response = post_json(client, self.CODE_PATH, {"email": NEW_EMAIL})

        assert (response.status_code, response.json()) == (400, ERROR)
        assert not email_tasks[0].called

    def test_valid_code_does_not_change_it_with_ldap(self, client, ldap_on, alice, email_tasks):
        cache.set(f"magic_email_update_{alice.id}_{NEW_EMAIL}", json.dumps({"token": CODE}), timeout=600)

        response = client.patch(
            self.CHANGE_PATH, {"email": NEW_EMAIL, "code": CODE}, content_type="application/json"
        )

        assert (response.status_code, response.json()) == (400, ERROR)
        alice.refresh_from_db()
        assert alice.email == EMAIL
        assert not email_tasks[1].called

    @pytest.mark.parametrize("enabled", ["0", "1"])
    def test_profile_does_not_change_it(self, client, monkeypatch, alice, enabled):
        monkeypatch.setenv("IS_LDAP_ENABLED", enabled)

        response = client.patch(
            "/api/users/me/", {"email": NEW_EMAIL, "first_name": "Alice"}, content_type="application/json"
        )

        assert response.status_code == 200
        alice.refresh_from_db()
        assert (alice.email, alice.first_name) == (EMAIL, "Alice")

    def test_changes_without_ldap(self, client, ldap_off, alice, email_tasks):
        assert post_json(client, self.CODE_PATH, {"email": NEW_EMAIL}).status_code == 200
        code = email_tasks[0].call_args.args[1]

        response = client.patch(
            self.CHANGE_PATH, {"email": NEW_EMAIL, "code": code}, content_type="application/json"
        )

        assert response.status_code == 200
        alice.refresh_from_db()
        assert alice.email == NEW_EMAIL


@pytest.mark.contract
@pytest.mark.parametrize("app", APPS)
class TestRateLimit:
    @pytest.fixture(autouse=True)
    def used_up(self):
        with patch("beehive.authentication.rate_limit.authentication_throttle_allows", return_value=False):
            yield

    def test_redirect_keeps_the_email(self, client, ldap_on, app):
        response = client.post(f"{app}sign-in/", {"email": EMAIL, "password": PASSWORD, "next_path": "/hive"})

        params = redirect_params(response)
        assert params["error_message"] == "RATE_LIMIT_EXCEEDED"
        assert (params["email"], params["next_path"]) == (EMAIL, "/hive")
        assert PASSWORD not in response.url

    def test_redirect_without_an_email(self, client, ldap_on, app):
        assert "email" not in redirect_params(client.post(f"{app}sign-in/", {}))


@pytest.mark.contract
@pytest.mark.parametrize("app", APPS)
class TestOpenWithoutLDAP:
    def test_code_is_mailed(self, client, ldap_off, mails, app):
        assert post_json(client, f"{app}magic-generate/", {"email": NEW_EMAIL}).status_code == 200
        assert mails == ["code"]

    def test_code_signs_in(self, client, ldap_off, alice, app):
        store_code(EMAIL)

        response = client.post(f"{app}magic-sign-in/", {"email": EMAIL, "code": CODE})

        assert "error_code" not in redirect_params(response)
        assert client.session["_auth_user_id"] == str(alice.id)

    def test_code_signs_up(self, client, ldap_off, app):
        store_code(NEW_EMAIL)

        client.post(f"{app}magic-sign-up/", {"email": NEW_EMAIL, "code": CODE})

        assert client.session["_auth_user_id"] == str(User.objects.get(email=NEW_EMAIL).id)

    def test_sign_up(self, client, ldap_off, app):
        client.post(f"{app}sign-up/", {"email": NEW_EMAIL, "password": PASSWORD})

        assert client.session["_auth_user_id"] == str(User.objects.get(email=NEW_EMAIL).id)

    def test_forgotten_password_is_reset(self, client, ldap_off, alice, mails, app):
        assert post_json(client, f"{app}forgot-password/", {"email": EMAIL}).status_code == 200
        assert mails == ["reset"]

        uidb64, token = generate_password_token(alice)
        client.post(f"{app}reset-password/{uidb64}/{token}/", {"password": NEW_PASSWORD})

        alice.refresh_from_db()
        assert alice.check_password(NEW_PASSWORD)


@pytest.mark.contract
class TestGodModeWithLDAP:
    def test_admin_signs_in_with_the_local_password(self, client, ldap_on, alice, instance):
        InstanceAdmin.objects.create(user=alice, instance=instance, role=20)

        response = client.post("/api/instances/admins/sign-in/", {"email": EMAIL, "password": PASSWORD})

        assert "error_code" not in redirect_params(response)
        assert client.get("/api/instances/admins/me/").status_code == 200

    def test_first_setup_creates_the_admin(self, client, ldap_on, instance):
        Instance.objects.filter(pk=instance.pk).update(is_setup_done=False)

        response = client.post(
            "/api/instances/admins/sign-up/",
            {"email": NEW_EMAIL, "password": PASSWORD, "first_name": "New", "company_name": "Example"},
        )

        assert "error_code" not in redirect_params(response)
        assert InstanceAdmin.objects.filter(user__email=NEW_EMAIL).exists()
        assert client.get("/api/instances/admins/me/").status_code == 200


@pytest.mark.contract
class TestInstanceConfig:
    @pytest.mark.parametrize("value, enabled", [("1", True), ("0", False)])
    def test_tells_whether_ldap_is_enabled(self, client, monkeypatch, value, enabled):
        monkeypatch.setenv("IS_LDAP_ENABLED", value)

        assert client.get("/api/instances/").json()["config"]["is_ldap_enabled"] is enabled

    def test_start_of_the_api_drops_the_old_answer(self, client, monkeypatch):
        """The answer is cached, and the setting only changes with a restart, which runs clear_cache"""
        monkeypatch.setenv("IS_LDAP_ENABLED", "0")
        client.get("/api/instances/")
        assert cache.get("/api/instances/") is not None

        monkeypatch.setenv("IS_LDAP_ENABLED", "1")
        call_command("clear_cache")

        assert client.get("/api/instances/").json()["config"]["is_ldap_enabled"] is True
