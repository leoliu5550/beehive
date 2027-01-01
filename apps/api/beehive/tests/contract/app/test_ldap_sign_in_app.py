# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
With LDAP enabled, the directory is the only thing that can vouch for a
password: sign-in binds as the user, first-time users are created, and the
local password paths are closed. The directory itself is faked here.
"""

import uuid
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
from django.core.cache import cache
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from ldap3.core.exceptions import LDAPBindError, LDAPSocketOpenError

from beehive.authentication.adapter.error import AUTHENTICATION_ERROR_CODES
from beehive.db.models import Profile, User
from beehive.license.models import Instance

SERVICE_DN = "CN=svc,DC=example,DC=test"
ALICE_DN = "CN=Alice Chen,DC=example,DC=test"
ALICE = "alice@example.test"
PASSWORD = "Directory-Passw0rd!"
LOCAL_PASSWORD = "a-Much-Stronger-Pass-2024!"


def _entry(dn=ALICE_DN, **attributes):
    return {"type": "searchResEntry", "dn": dn, "raw_attributes": attributes}


ALICE_ENTRY = _entry(
    mail=[b"Alice@Example.test"],
    userPrincipalName=[b"alice@corp.example.test"],
    givenName=["愛麗絲".encode()],
    sn=[b"Chen"],
)


class FakeDirectory:
    """Stands in for ldap3.Connection"""

    def __init__(self):
        self.passwords = {SERVICE_DN: "svc-password", ALICE_DN: PASSWORD}
        self.entries = [ALICE_ENTRY]
        self.search_result = {"result": 0, "description": "success"}
        self.error = None
        self.binds = []
        self.filters = []

    def __call__(self, server, user, password, **kwargs):
        if self.error:
            raise self.error
        self.binds.append(user)
        if self.passwords.get(user) != password:
            raise LDAPBindError("invalidCredentials")
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def search(self, search_filter, **kwargs):
        self.filters.append(search_filter)
        self.result = self.search_result
        self.response = [*self.entries, {"type": "searchResRef", "uri": ["ldaps://other"]}]


@pytest.fixture(autouse=True)
def _instance(db):
    cache.delete_pattern("throttle_authentication_*")
    Instance.objects.create(
        instance_name="Test Instance",
        instance_id=str(uuid.uuid4()),
        current_version="1.0.0",
        domain="http://localhost:8000",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )
    yield
    cache.delete_pattern("throttle_authentication_*")


@pytest.fixture
def directory(monkeypatch):
    monkeypatch.setenv("IS_LDAP_ENABLED", "1")
    monkeypatch.setenv("LDAP_SERVER_URL", "ldaps://dc01.example.test:636")
    monkeypatch.setenv("LDAP_BIND_DN", SERVICE_DN)
    monkeypatch.setenv("LDAP_BIND_PASSWORD", "svc-password")
    monkeypatch.setenv("LDAP_BASE_DN", "DC=example,DC=test")
    monkeypatch.setenv("LDAP_CA_CERT_FILE", "")
    fake = FakeDirectory()
    with patch("beehive.authentication.provider.credentials.ldap.Connection", fake):
        yield fake


@pytest.fixture
def client():
    return Client(HTTP_USER_AGENT="Mozilla/5.0")


def _post(client, name, email=ALICE, password=PASSWORD):
    return client.post(reverse(name), {"email": email, "password": password})


def _error(response):
    code = parse_qs(urlparse(response.url).query).get("error_code", [None])[0]
    return next((name for name, value in AUTHENTICATION_ERROR_CODES.items() if str(value) == code), code)


@pytest.mark.contract
@pytest.mark.parametrize("sign_in", ["sign-in", "space-sign-in"])
class TestLDAPSignIn:
    def test_first_sign_in_creates_the_user(self, client, directory, sign_in):
        response = _post(client, sign_in)

        assert _error(response) is None
        user = User.objects.get(email=ALICE)
        assert client.session["_auth_user_id"] == str(user.id)
        assert (user.first_name, user.last_name, user.display_name) == ("愛麗絲", "Chen", "Chen愛麗絲")
        assert user.last_login_medium == "ldap"
        assert user.is_password_autoset
        assert not user.check_password(PASSWORD)
        assert Profile.objects.filter(user=user).exists()

    def test_existing_user_is_reused(self, client, directory, sign_in):
        existing = User.objects.create(email=ALICE, username="alice")

        assert _error(_post(client, sign_in)) is None
        assert client.session["_auth_user_id"] == str(existing.id)
        assert User.objects.filter(email=ALICE).count() == 1

    def test_wrong_password_is_rejected(self, client, directory, sign_in):
        response = _post(client, sign_in, password="wrong")

        assert _error(response) == "AUTHENTICATION_FAILED_SIGN_IN"
        assert "_auth_user_id" not in client.session
        assert not User.objects.filter(email=ALICE).exists()

    def test_local_password_is_not_accepted(self, client, directory, sign_in):
        user = User.objects.create(email=ALICE, username="alice")
        user.set_password(LOCAL_PASSWORD)
        user.save()

        assert _error(_post(client, sign_in, password=LOCAL_PASSWORD)) == "AUTHENTICATION_FAILED_SIGN_IN"
        assert "_auth_user_id" not in client.session

    def test_deactivated_user_is_rejected(self, client, directory, sign_in):
        User.objects.create(email=ALICE, username="alice", is_active=False, last_logout_time=timezone.now())

        assert _error(_post(client, sign_in)) == "USER_ACCOUNT_DEACTIVATED"
        assert "_auth_user_id" not in client.session


@pytest.mark.contract
class TestLDAPLookup:
    @pytest.mark.parametrize("entries", [[], [ALICE_ENTRY, _entry(dn="CN=Other", mail=[b"alice@example.test"])]])
    def test_anything_but_one_match_is_rejected(self, client, directory, entries):
        directory.entries = entries

        assert _error(_post(client, "sign-in")) == "AUTHENTICATION_FAILED_SIGN_IN"
        # Never tried the password against any of them
        assert directory.binds == [SERVICE_DN]

    def test_upn_is_the_email_when_mail_is_not_set(self, client, directory):
        directory.entries = [_entry(userPrincipalName=[b"alice@corp.example.test"])]

        assert _error(_post(client, "sign-in", email="alice@corp.example.test")) is None
        assert User.objects.filter(email="alice@corp.example.test").exists()

    def test_the_name_to_show(self, client, directory):
        named = dict(ALICE_ENTRY["raw_attributes"], displayName=["陳愛麗絲".encode()])
        directory.entries = [_entry(**named)]
        assert _error(_post(client, "sign-in")) is None
        user = User.objects.get(email=ALICE)
        assert user.display_name == "陳愛麗絲"
        # Not tied to the directory, so what they call themselves is theirs
        assert user.directory_guid is None
        User.objects.filter(id=user.id).update(display_name="Ali", first_name="A")
        assert _error(_post(client, "sign-in")) is None
        user.refresh_from_db()
        assert (user.display_name, user.first_name) == ("Ali", "A")

    def test_without_any_name_it_is_the_mail(self, client, directory):
        directory.entries = [_entry(mail=[b"alice@example.test"])]
        assert _error(_post(client, "sign-in")) is None
        assert User.objects.get(email=ALICE).display_name == "alice"

    def test_filter_characters_are_escaped(self, client, directory):
        _post(client, "sign-in", email="a*@example.test")

        assert "(mail=a\\2a@example.test)" in directory.filters[0]
        assert "*" not in directory.filters[0]


@pytest.mark.contract
class TestLDAPFailures:
    def test_unreachable_server(self, client, directory):
        directory.error = LDAPSocketOpenError("unreachable")
        assert _error(_post(client, "sign-in")) == "AUTHENTICATION_FAILED_SIGN_IN"

    def test_service_account_refused(self, client, directory):
        directory.passwords[SERVICE_DN] = "changed"
        assert _error(_post(client, "sign-in")) == "AUTHENTICATION_FAILED_SIGN_IN"

    def test_failed_search(self, client, directory):
        directory.search_result = {"result": 32, "description": "noSuchObject"}
        assert _error(_post(client, "sign-in")) == "AUTHENTICATION_FAILED_SIGN_IN"

    @pytest.mark.parametrize(
        "key, value",
        [("LDAP_SERVER_URL", ""), ("LDAP_SERVER_URL", "ldap://dc01.example.test"), ("LDAP_BIND_PASSWORD", "")],
    )
    def test_bad_configuration_never_binds(self, client, directory, monkeypatch, key, value):
        monkeypatch.setenv(key, value)
        assert _error(_post(client, "sign-in")) == "AUTHENTICATION_FAILED_SIGN_IN"
        assert directory.binds == []


@pytest.mark.contract
class TestLocalPasswords:
    @pytest.mark.parametrize("sign_up", ["sign-up", "space-sign-up"])
    def test_sign_up_is_closed_with_ldap(self, client, directory, sign_up):
        response = _post(client, sign_up, email="new@example.test", password=LOCAL_PASSWORD)

        assert _error(response) == "DIRECTORY_SIGN_IN_ONLY"
        assert not User.objects.filter(email="new@example.test").exists()

    # Both routes share the name "email-check", so they are told apart by path
    @pytest.mark.parametrize("check", ["/auth/email-check/", "/auth/spaces/email-check/"])
    def test_email_check_sends_everyone_to_the_password_form(self, client, directory, check):
        response = client.post(check, {"email": "new@example.test"}, content_type="application/json")

        assert response.json() == {"existing": True, "status": "CREDENTIAL"}

    @pytest.mark.parametrize("sign_in", ["sign-in", "space-sign-in"])
    def test_local_sign_in_is_unchanged_without_ldap(self, client, directory, monkeypatch, sign_in):
        monkeypatch.setenv("IS_LDAP_ENABLED", "0")
        user = User.objects.create(email=ALICE, username="alice")
        user.set_password(LOCAL_PASSWORD)
        user.save()

        assert _error(_post(client, sign_in, password=LOCAL_PASSWORD)) is None
        assert client.session["_auth_user_id"] == str(user.id)
        assert directory.binds == []
