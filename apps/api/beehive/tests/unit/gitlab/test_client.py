# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json

import pytest
import requests

from beehive.utils import url_security
from beehive.utils.gitlab.client import (
    GitlabClient,
    GitlabError,
    GitlabTooLarge,
    GitlabUnavailable,
    GitlabUnsupported,
)
from beehive.utils.gitlab.emoji import emoji_code, emoji_name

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
    return mocker.patch("beehive.utils.gitlab.client.pinned_fetch", return_value=FakeResponse())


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
    monkeypatch.setattr("beehive.utils.gitlab.client.PAGE_SIZE", 2)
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


def json_response(answer, status=200):
    return FakeResponse(status, json.dumps(answer).encode())


class TestGraphql:
    def test_request(self, fetch, client):
        fetch.return_value = json_response({"data": {"x": 1}})
        assert client.graphql("query { x }", path="a/b") == {"x": 1}
        assert fetch.call_args.args[:2] == ("POST", "https://gitlab.example.com/api/graphql")
        assert fetch.call_args.kwargs["json"] == {"query": "query { x }", "variables": {"path": "a/b"}}
        assert fetch.call_args.kwargs["headers"] == {"PRIVATE-TOKEN": "glpat-secret"}

    @pytest.mark.parametrize("code, error", [("undefinedField", GitlabUnsupported), (None, GitlabError)])
    def test_errors(self, fetch, client, code, error):
        fetch.return_value = json_response({"errors": [{"message": "because", "extensions": {"code": code}}]})
        with pytest.raises(GitlabError, match="because") as raised:
            client.graphql("query { x }")
        assert type(raised.value) is error

    def test_details_of_every_issue(self, client, mocker):
        def awards(*found):
            nodes = [{"name": name, "user": {"id": f"gid://gitlab/User/{user}"}} for user, name in found]
            return {"nodes": [*nodes, {"name": "gone", "user": None}]}

        def page(nodes, after=None):
            return {"pageInfo": {"hasNextPage": bool(after), "endCursor": after}, "nodes": nodes}

        def item(number, *widgets):
            return {"id": f"gid://gitlab/WorkItem/{number}", "widgets": [{}, *widgets]}

        def note(number, *found):
            return {"id": f"gid://gitlab/Note/{number}", "awardEmoji": awards(*found)}

        parent = {"parent": {"id": "gid://gitlab/WorkItem/1"}}
        answers = [
            {"group": {"workItems": page([item(1, {"awardEmoji": awards((5, "b"), (4, "a"))})], after="w")}},
            {"group": {"workItems": page([item(2, parent), item(3)])}},
            {"group": {"issues": page([{"id": "gid://gitlab/Issue/2", "notes": page([note(7)], after="n")}])}},
            {"issue": {"notes": page([note(8, (4, "a"))])}},
        ]
        graphql = mocker.patch.object(client, "graphql", side_effect=answers)
        assert client.all_issue_details("group", "a/b") == {
            1: {"awards": [[4, "a"], [5, "b"]]},
            2: {"parent": 1, "notes": {"8": [[4, "a"]]}},
            3: {},
        }
        assert [call.kwargs.get("after") for call in graphql.call_args_list] == [None, "w", None, None]

    def test_not_found_is_not_empty(self, client, mocker):
        mocker.patch.object(client, "graphql", return_value={"project": None})
        with pytest.raises(GitlabError):
            client.issue_details("a/b", 1)
        with pytest.raises(GitlabError):
            client.all_issue_details("project", "a/b")


@pytest.mark.parametrize("status, link_id", [(201, 9), (409, None), (422, None)])
def test_create_link(fetch, client, status, link_id):
    fetch.return_value = json_response({"id": 9, "message": "because"}, status)
    assert client.create_link(1, 2, 3, 4) == link_id


def test_delete_link_that_is_gone(fetch, client):
    fetch.return_value = FakeResponse(404)
    client.delete_link(1, 2, 3)


@pytest.mark.parametrize(
    "status, message, known",
    [
        (201, "", True),
        (404, "404 Award Emoji Name has already been taken Not Found", True),
        (404, "404 Award Emoji Name is not a valid emoji name Not Found", False),
    ],
)
def test_add_award(fetch, client, status, message, known):
    fetch.return_value = json_response({"message": message}, status)
    assert client.add_award(1, 2, None, "heart") is known
    assert fetch.call_args.args[1].endswith("/projects/1/issues/2/award_emoji")


def test_add_award_to_what_is_gone(fetch, client):
    fetch.return_value = json_response({"message": "404 Issue Not Found"}, 404)
    with pytest.raises(GitlabError):
        client.add_award(1, 2, 3, "heart")
    assert fetch.call_args.args[1].endswith("/projects/1/issues/2/notes/3/award_emoji")


def test_only_the_own_award_is_removed(client, mocker):
    awards = [
        {"id": 1, "name": "heart", "user": {"id": 8}},
        {"id": 2, "name": "heart", "user": {"id": 7}},
        {"id": 3, "name": "rocket", "user": {"id": 7}},
    ]
    request = mocker.patch.object(client, "request", return_value=awards)
    client.remove_award(1, 2, None, "heart", 7)
    deleted = [call.args[1] for call in request.call_args_list if call.args[0] == "DELETE"]
    assert deleted == ["projects/1/issues/2/award_emoji/2"]


def test_limits_of_a_download(fetch, client):
    fetch.return_value = FakeResponse(body=b"12345")
    assert client.download_upload(1, "s", "a b.txt", max_bytes=5) == b"12345"
    assert fetch.call_args.args[1].endswith("/projects/1/uploads/s/a%20b.txt")
    with pytest.raises(GitlabTooLarge):
        client.download_upload(1, "s", "a", max_bytes=4)
    fetch.return_value = FakeResponse(413, b"<html>")
    with pytest.raises(GitlabTooLarge):
        client.upload(1, "a", b"", "text/plain")


@pytest.mark.parametrize("name", [".", ".."])
def test_a_file_name_is_no_way_to_another_address(fetch, client, name):
    with pytest.raises(GitlabError):
        client.download_upload(1, "s", name)
    fetch.assert_not_called()


def test_emoji_names():
    assert emoji_name("128077-65039") == emoji_name("128077") == "thumbsup"
    assert emoji_name("not-a-number") == emoji_name("") == emoji_name("1114111") == ""
    assert emoji_code("thumbsup") == "128077-65039" and emoji_code("company-logo") is None
    for name in ("heart", "rocket", "thumbsup_tone3", "flag_tw"):
        assert emoji_name(emoji_code(name)) == name


class TestLabels:
    """GitLab takes a number for a name when no label has that id, and a project's path also reaches group labels"""

    @pytest.mark.parametrize("answer, status", [({"id": 9, "name": "8"}, 200), ({"message": "Not Found"}, 404)])
    def test_only_the_label_of_that_id(self, fetch, client, answer, status):
        fetch.return_value = json_response(answer, status)
        assert client.label("group", 1, 8) is None
        assert client.update_label("group", 1, 8, {"color": "#000000"}) is None
        client.delete_label("group", 1, 8)
        assert {call.args[0] for call in fetch.call_args_list} == {"GET"}

    @pytest.mark.parametrize("is_project_label", [True, False])
    def test_only_a_label_of_the_project_itself(self, fetch, client, is_project_label):
        fetch.return_value = json_response({"id": 8, "name": "bug", "is_project_label": is_project_label})
        client.delete_label("project", 1, 8)
        assert [call.args[0] for call in fetch.call_args_list] == (["GET", "DELETE"] if is_project_label else ["GET"])

    def test_an_error_is_not_a_missing_label(self, fetch, client):
        fetch.return_value = json_response({}, 500)
        with pytest.raises(GitlabError):
            client.label("group", 1, 8)

    def test_of_a_group(self, client, mocker, monkeypatch):
        monkeypatch.setattr("beehive.utils.gitlab.client.PAGE_SIZE", 2)
        own, below, more, above = ({"id": number, "name": str(number)} for number in range(1, 5))

        def answer(method, path, params):
            found = [own, below, more] if params.get("include_ancestor_groups") == "false" else [own, above]
            start = (params["page"] - 1) * 2
            return found[start : start + 2]

        mocker.patch.object(client, "request", side_effect=answer)
        ours, inherited = client.labels("group", 7)
        assert ours == [{**own, "owner": ("group", 7)}, below, more]
        assert inherited == [above]

    def test_of_a_project(self, client, mocker):
        own, above = {"id": 1, "is_project_label": True}, {"id": 2, "is_project_label": False}
        mocker.patch.object(client, "request", return_value=[own, above])
        assert client.labels("project", 5) == ([{**own, "owner": ("project", 5)}], [above])

    def test_owners(self, client, mocker):
        def node(kind, number, labels, has_more=False):
            nodes = [{"id": f"gid://gitlab/{label}"} for label in labels]
            page = {"pageInfo": {"hasNextPage": has_more}, "nodes": nodes}
            return {"id": f"gid://gitlab/{kind}/{number}", "labels": page}

        def page(items, nodes, after=None):
            info = {"hasNextPage": bool(after), "endCursor": after}
            return {"group": {items: {"pageInfo": info, "nodes": nodes}}}

        answers = [
            page("descendantGroups", [node("Group", 2, ["GroupLabel/20", "ProjectLabel/30"])]),
            page("projects", [node("Project", 3, ["ProjectLabel/30", "GroupLabel/20"])], "next"),
            page("projects", [node("Project", 4, ["ProjectLabel/40"], has_more=True)]),
        ]
        mocker.patch.object(client, "graphql", side_effect=answers)
        rest = [{"id": 40, "is_project_label": True}, {"id": 41, "is_project_label": True}]
        mocker.patch.object(client, "pages", return_value=[*rest, {"id": 20, "is_project_label": False}])
        owners = {20: ("group", 2), 30: ("project", 3), 40: ("project", 4), 41: ("project", 4)}
        assert client.label_owners("a/b") == owners

    def test_search(self, client, mocker):
        own, above = {"id": 1, "name": "a"}, {"id": 2, "name": "b"}
        request = mocker.patch.object(client, "request", side_effect=[[own, above], [own]])
        found = client.search_labels("group", 7, "x")
        assert [(label["name"], label["is_inherited"]) for label in found] == [("a", False), ("b", True)]
        assert request.call_args.args[2]["per_page"] == 100

    def test_an_issue_that_is_gone(self, client, mocker):
        error = GitlabError("GitLab answered 404", status_code=404)
        mocker.patch.object(client, "request", side_effect=[[], error])
        with pytest.raises(GitlabError) as raised:
            client.issue_with_labels(1, 2)
        assert raised.value.status_code == 404
