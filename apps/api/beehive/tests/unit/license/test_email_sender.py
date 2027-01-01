# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Unit tests for the sender of emails when EMAIL_FROM is not set."""

# Third party imports
import pytest

# Module imports
from beehive.license.utils import instance_value

EMAIL_KEYS = ("EMAIL_HOST", "EMAIL_HOST_USER", "EMAIL_HOST_PASSWORD", "EMAIL_PORT", "EMAIL_FROM")


@pytest.fixture
def sender(monkeypatch, settings):
    """Return the sender for the given stored settings, WEB_URL and environment."""

    def _sender(stored, web_url="https://beehive.example.com", env=None):
        for key in EMAIL_KEYS:
            monkeypatch.delenv(key, raising=False)
        for key, value in (env or {}).items():
            monkeypatch.setenv(key, value)
        settings.WEB_URL = web_url
        settings.SKIP_ENV_VAR = True
        rows = [{"key": key, "value": value, "is_encrypted": False} for key, value in stored.items()]
        monkeypatch.setattr(instance_value.InstanceConfiguration.objects, "values", lambda *_: rows)
        configuration = instance_value.get_email_configuration()
        assert len(configuration) == 7
        return configuration[-1]

    return _sender


@pytest.mark.unit
def test_stored_sender_is_kept(sender):
    assert sender({"EMAIL_FROM": "Team <team@example.org>"}) == "Team <team@example.org>"


@pytest.mark.unit
def test_sender_from_the_environment_is_kept(sender):
    assert sender({}, env={"EMAIL_FROM": "team@example.org"}) == "team@example.org"


@pytest.mark.unit
@pytest.mark.parametrize("stored", [{}, {"EMAIL_FROM": ""}, {"EMAIL_FROM": None}, {"EMAIL_FROM": "  "}])
def test_unset_sender_uses_the_host_of_web_url(sender, stored):
    assert sender(stored) == "Beehive <no-reply@beehive.example.com>"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("user", "expected"),
    [
        ("mailer@example.org", "Beehive <mailer@example.org>"),
        ("apikey", "Beehive <no-reply@beehive.example.com>"),
        ("mailer@example.org\nBcc: x@example.org", "Beehive <no-reply@beehive.example.com>"),
    ],
)
def test_account_of_the_mail_server_is_used_when_it_is_an_address(sender, user, expected):
    assert sender({"EMAIL_FROM": "", "EMAIL_HOST_USER": user}) == expected


@pytest.mark.unit
@pytest.mark.parametrize(
    ("web_url", "address"),
    [
        ("http://localhost:8080", "no-reply@localhost"),
        ("http://192.0.2.7:8080", "no-reply@[192.0.2.7]"),
        ("http://[2001:db8::1]", "no-reply@[IPv6:2001:db8::1]"),
        (None, "no-reply@localhost"),
        ("", "no-reply@localhost"),
    ],
)
def test_address_without_a_domain(sender, web_url, address):
    assert sender({}, web_url=web_url) == f"Beehive <{address}>"
