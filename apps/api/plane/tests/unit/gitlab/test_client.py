# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json

import pytest
import requests

from plane.utils import url_security
from plane.utils.gitlab.client import GitlabClient, GitlabError, GitlabUnavailable

pytestmark = pytest.mark.unit


class FakeResponse:
    def __init__(self, status_code=200, body=b"{}"):
        self.status_code = status_code
        self.body = body
        self.headers = {}

    def iter_content(self, chunk_size):
        yield self.body

    def close(self):
        pass


@pytest.fixture
def fetch(mocker):
    return mocker.patch("plane.utils.gitlab.client.pinned_fetch", return_value=FakeResponse())


@pytest.fixture
def client():
    return GitlabClient("https://gitlab.example.com/", "glpat-secret")


def test_request(fetch, client, settings):
    settings.GITLAB_ALLOWED_HOSTS = ["gitlab.example.com"]
    settings.GITLAB_CA_CERT_FILE = "/ca.pem"
    fetch.return_value = FakeResponse(body=b'{"id": 1}')
    assert client.me() == {"id": 1}
    assert fetch.call_args.args == ("GET", "https://gitlab.example.com/api/v4/user")
    kwargs = fetch.call_args.kwargs
    assert kwargs["headers"] == {"PRIVATE-TOKEN": "glpat-secret"}
    assert (kwargs["allowed_hosts"], kwargs["ca_file"]) == (["gitlab.example.com"], "/ca.pem")


@pytest.mark.parametrize("status, error", [(404, GitlabError), (401, GitlabUnavailable), (429, GitlabUnavailable)])
def test_refusals(fetch, client, status, error):
    fetch.return_value = FakeResponse(status, b'{"message": "because"}')
    with pytest.raises(GitlabError, match="because") as raised:
        client.me()
    assert type(raised.value) is error and raised.value.status_code == status


def test_a_redirect_is_not_followed(fetch, client):
    fetch.return_value = FakeResponse(302)
    with pytest.raises(GitlabError):
        client.me()
    assert fetch.call_count == 1


def test_errors_do_not_hold_the_token(fetch, client):
    # requests puts the header's value in this one, which is a ValueError as well
    fetch.side_effect = requests.exceptions.InvalidHeader("bad value 'glpat-secret'")
    with pytest.raises(GitlabUnavailable) as raised:
        client.me()
    assert "glpat-secret" not in str(raised.value)


def test_an_unreadable_token_is_not_an_anonymous_request(fetch):
    with pytest.raises(GitlabUnavailable, match="Enter it again"):
        GitlabClient("https://gitlab.example.com", "").me()
    fetch.assert_not_called()


def test_private_addresses_are_refused_unless_listed(settings, mocker):
    client = GitlabClient("http://127.0.0.1", "t")
    with pytest.raises(GitlabUnavailable, match="GITLAB_ALLOWED_HOSTS"):
        client.me()
    settings.GITLAB_ALLOWED_HOSTS = ["127.0.0.1"]
    send = mocker.patch.object(url_security, "_request_to_ip", return_value=FakeResponse())
    assert client.me() == {}
    assert send.call_count == 1


def test_issues_continue_from_the_last_date(mocker, client, monkeypatch):
    monkeypatch.setattr("plane.utils.gitlab.client.PAGE_SIZE", 2)
    issues = [{"id": number, "updated_at": date} for number, date in enumerate(["a", "b", "b", "b", "c"])]

    def answer(method, path, params):
        found = [issue for issue in issues if issue["updated_at"] >= params.get("updated_after", "")]
        start = (params["page"] - 1) * 2
        return found[start : start + 2]

    mocker.patch.object(client, "request", side_effect=answer)
    assert [issue["id"] for issue in client.issues("group", 1)] == [0, 1, 2, 3, 4]


@pytest.mark.parametrize("ca_file, verify", [(None, True), ("", True), ("/ca.pem", "/ca.pem")])
def test_certificates_are_always_verified(mocker, ca_file, verify):
    request = mocker.patch("requests.Session.request", return_value=FakeResponse(body=json.dumps({}).encode()))
    url_security._request_to_ip(
        "GET", "https", "gitlab.example.com", "192.0.2.1", 443, "/", headers={}, timeout=1, ca_file=ca_file
    )
    assert request.call_args.kwargs["verify"] == verify
