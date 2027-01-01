# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import json
from urllib.parse import quote, urlencode, urlparse

# Django imports
from django.conf import settings

# Module imports
from beehive.utils.url_security import pinned_fetch, read_capped_body

TIMEOUT_SECONDS = 20
PAGE_SIZE = 100
MAX_RESPONSE_BYTES = 20 * 1024 * 1024
# Labels of a group: also those of its subgroups and of all their projects
BELOW = {"include_descendant_groups": "true", "only_group_labels": "false"}

# Awards are the one thing of an issue that REST only gives for each issue and each note
AWARDS = "awardEmoji { nodes { name user { id } } }"
WORK_ITEM_FIELDS = f"""
    id
    widgets(onlyTypes: [AWARD_EMOJI, HIERARCHY]) {{
      ... on WorkItemWidgetAwardEmoji {{ {AWARDS} }}
      ... on WorkItemWidgetHierarchy {{ parent {{ id }} }}
    }}
"""
NOTE_FIELDS = f"""
    id
    notes(first: 100, after: $notesAfter, filter: ONLY_COMMENTS) {{
      pageInfo {{ hasNextPage endCursor }}
      nodes {{ id {AWARDS} }}
    }}
"""
# What an undefined field, argument or type is called in the errors of a query
UNSUPPORTED_CODES = {"undefinedField", "undefinedType", "argumentNotAccepted", "undefinedArgument"}


class GitlabError(Exception):
    """GitLab could not be reached or refused the request"""

    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


class GitlabUnavailable(GitlabError):
    """No request would work at the moment, so there is no point in going on"""


class GitlabTooLarge(GitlabError):
    """The answer, or the file sent, is larger than allowed"""


class GitlabUnsupported(GitlabError):
    """This version of GitLab does not have what was asked for"""


UNAVAILABLE_STATUSES = (401, 429, 502, 503, 504)


class GitlabClient:
    """The part of the GitLab REST API the sync uses"""

    def __init__(self, url, token, before_request=None):
        self.base_url = url.rstrip("/")
        self.token = token
        self.before_request = before_request
        if urlparse(self.base_url).scheme not in ("http", "https"):
            raise GitlabError("The GitLab URL must start with https:// or http://")

    def _send(self, method, path, params=None, root="api/v4", max_bytes=None, **kwargs):
        if not self.token:
            # Without one GitLab answers for the public, which could pass for issues being gone
            raise GitlabUnavailable("The stored GitLab token cannot be read. Enter it again.")
        max_bytes = max_bytes or MAX_RESPONSE_BYTES
        url = f"{self.base_url}/{root}/{path}"
        if params:
            url += "?" + urlencode(params, doseq=True)
        if self.before_request:
            self.before_request()
        try:
            # The URL comes from a workspace admin, so internal addresses are only reachable
            # when the instance operator lists the host in GITLAB_ALLOWED_HOSTS
            response = pinned_fetch(
                method,
                url,
                allowed_hosts=settings.GITLAB_ALLOWED_HOSTS,
                headers={"PRIVATE-TOKEN": self.token},
                timeout=TIMEOUT_SECONDS,
                stream=True,
                ca_file=settings.GITLAB_CA_CERT_FILE,
                **kwargs,
            )
            body, truncated = read_capped_body(response, max_bytes, TIMEOUT_SECONDS * 3)
        except OSError as e:
            # First, as some are a ValueError too. Their message can hold the token.
            raise GitlabUnavailable(f"GitLab could not be reached: {type(e).__name__}")
        except ValueError as e:
            raise GitlabUnavailable(
                f"The GitLab address cannot be used: {e}. "
                "The operator lists servers on a private network in GITLAB_ALLOWED_HOSTS."
            )
        if truncated:
            if len(body) < max_bytes:
                raise GitlabError("The GitLab response took too long")
            raise GitlabTooLarge("The GitLab response is too large")
        # A redirect is not followed: it would carry the token to another address
        if not 200 <= response.status_code < 300:
            error = GitlabUnavailable if response.status_code in UNAVAILABLE_STATUSES else GitlabError
            if response.status_code == 413:
                error = GitlabTooLarge
            raise error(
                f"GitLab answered {response.status_code} to {method} {path}{self._reason(body)}",
                status_code=response.status_code,
            )
        return response, body

    @staticmethod
    def _reason(body):
        try:
            answer = json.loads(body)
        except ValueError:
            return ""
        reason = (answer.get("message") or answer.get("error")) if isinstance(answer, dict) else None
        return f": {str(reason)[:200]}" if reason else ""

    def request(self, method, path, params=None, **kwargs):
        response, body = self._send(method, path, params, **kwargs)
        if not body:
            return None
        try:
            return json.loads(body)
        except ValueError:
            raise GitlabError(f"GitLab did not answer {method} {path} with JSON")

    def pages(self, path, params=None):
        """Yield every item of a paginated list"""
        page = 1
        while True:
            items = self.request("GET", path, {**(params or {}), "per_page": PAGE_SIZE, "page": page})
            yield from items
            if len(items) < PAGE_SIZE:
                return
            page += 1

    def graphql(self, query, **variables):
        answer = self.request("POST", "graphql", root="api", json={"query": query, "variables": variables})
        errors = answer.get("errors")
        if errors:
            codes = {(error.get("extensions") or {}).get("code") for error in errors}
            error = GitlabUnsupported if codes & UNSUPPORTED_CODES else GitlabError
            raise error(f"GitLab refused a query: {str(errors[0].get('message'))[:200]}")
        return answer["data"]

    # Connection and sources
    def me(self):
        return self.request("GET", "user")

    def token_scopes(self):
        """What the token may do, or None when GitLab does not say (before 15.5)"""
        try:
            return self.request("GET", "personal_access_tokens/self").get("scopes")
        except GitlabUnavailable:
            raise
        except GitlabError:
            return None

    def source(self, source_type, source_id):
        return self.request("GET", f"{source_type}s/{source_id}")

    def search_sources(self, source_type, search):
        params = {"per_page": 50, "order_by": "name", "sort": "asc"}
        if source_type == "project":
            params.update({"membership": "true", "simple": "true", "search_namespaces": "true"})
        else:
            params["min_access_level"] = 20
        if search:
            params["search"] = search
        return self.request("GET", f"{source_type}s", params)

    def projects(self, source_type, source_id):
        """The projects issues are synced with"""
        if source_type == "project":
            return [self.source("project", source_id)]
        params = {"include_subgroups": "true", "with_shared": "false", "archived": "false"}
        return list(self.pages(f"groups/{source_id}/projects", {**params, "with_issues_enabled": "true"}))

    def members(self, project_id):
        """Everyone who can be assigned an issue of the project, inherited members included"""
        return list(self.pages(f"projects/{project_id}/members/all"))

    # Issues
    def issues(self, source_type, source_id, updated_after=None):
        """Yield issues by last update, oldest first, with the id of each of their labels"""
        after, page, seen = updated_after.isoformat() if updated_after else None, 1, set()
        while True:
            params = {"scope": "all", "state": "all", "order_by": "updated_at", "sort": "asc"}
            params.update({"per_page": PAGE_SIZE, "page": page, "with_labels_details": "true"})
            if after:
                params["updated_after"] = after
            items = self.request("GET", f"{source_type}s/{source_id}/issues", params)
            for item in items:
                if (item["id"], item["updated_at"]) not in seen:
                    seen.add((item["id"], item["updated_at"]))
                    yield item
            if len(items) < PAGE_SIZE:
                return
            # Continue from the last timestamp rather than the next page: an issue edited
            # meanwhile moves to the end, which would shift another one past the page boundary
            last = items[-1]["updated_at"]
            page = page + 1 if last == after else 1
            after = last

    def issue(self, project_id, iid):
        return self.request("GET", f"projects/{project_id}/issues/{iid}")

    def issue_with_labels(self, project_id, iid):
        """The issue as issues() gives it. Asked for alone, GitLab only names its labels."""
        params = {"iids[]": iid, "scope": "all", "state": "all", "with_labels_details": "true"}
        found = self.request("GET", f"projects/{project_id}/issues", params)
        if found:
            return found[0]
        # Tells whether it is gone, or raises why it cannot be read
        self.issue(project_id, iid)
        raise GitlabError("GitLab did not list the issue")

    def own_issues(self, project_id, created_after):
        """Issues the token's user created"""
        params = {"scope": "created_by_me", "state": "all", "created_after": created_after.isoformat()}
        return self.pages(f"projects/{project_id}/issues", params)

    def create_issue(self, project_id, data):
        return self.request("POST", f"projects/{project_id}/issues", json=data)

    def update_issue(self, project_id, iid, data):
        return self.request("PUT", f"projects/{project_id}/issues/{iid}", json=data)

    # Notes
    def notes(self, project_id, iid):
        return self.pages(f"projects/{project_id}/issues/{iid}/notes", {"sort": "asc", "order_by": "created_at"})

    def create_note(self, project_id, iid, body):
        return self.request("POST", f"projects/{project_id}/issues/{iid}/notes", json={"body": body})

    def update_note(self, project_id, iid, note_id, body):
        return self.request("PUT", f"projects/{project_id}/issues/{iid}/notes/{note_id}", json={"body": body})

    def delete_note(self, project_id, iid, note_id):
        return self.request("DELETE", f"projects/{project_id}/issues/{iid}/notes/{note_id}")

    # Labels
    def labels(self, source_type, source_id):
        """
        (labels of the source, inherited labels). The first are those of a project, or those of a group, its subgroups
        and their projects. Those that belong to the source itself have an "owner" key.
        """
        if source_type == "project":
            found = {label["id"]: label for label in self.pages(f"projects/{source_id}/labels")}
            ours = [{**label, "owner": ("project", source_id)} for label in found.values() if label["is_project_label"]]
            return ours, [label for label in found.values() if not label["is_project_label"]]
        # First, so that one made meanwhile is not taken for inherited
        groups = {label["id"]: label for label in self.pages(f"groups/{source_id}/labels")}
        ours = {}
        for label in self.pages(f"groups/{source_id}/labels", {**BELOW, "include_ancestor_groups": "false"}):
            ours[label["id"]] = {**label, "owner": ("group", source_id)} if label["id"] in groups else label
        return list(ours.values()), [label for label_id, label in groups.items() if label_id not in ours]

    def search_labels(self, source_type, source_id, search):
        """The first labels of the source by name, each with is_inherited"""
        params = {"per_page": PAGE_SIZE, **({"search": search} if search else {})}
        if source_type == "project":
            found = self.request("GET", f"projects/{source_id}/labels", params)
            return [{**label, "is_inherited": not label["is_project_label"]} for label in found]
        found = self.request("GET", f"groups/{source_id}/labels", {**params, **BELOW})
        # Both are sorted by name, so what is of the source among the first is also among the first here
        ours = self.request(
            "GET", f"groups/{source_id}/labels", {**params, **BELOW, "include_ancestor_groups": "false"}
        )
        ours = {label["id"] for label in ours}
        return [{**label, "is_inherited": label["id"] not in ours} for label in found]

    def find_label(self, source_type, source_id, name):
        """A label by its exact name, inherited ones included, or None"""
        params = BELOW if source_type == "group" else {}
        found = self.pages(f"{source_type}s/{source_id}/labels", {**params, "search": name})
        return next((label for label in found if label["name"] == name), None)

    def label(self, owner_type, owner_id, label_id):
        """A label by its id, or None when the project or group has none, not even an inherited one"""
        try:
            label = self.request("GET", f"{owner_type}s/{owner_id}/labels/{label_id}")
        except GitlabError as e:
            if e.status_code != 404:
                raise
            return None
        # Without a label of that id, GitLab looks for one that has the number for a name
        return label if label["id"] == label_id else None

    def create_label(self, owner_type, owner_id, data):
        return self.request("POST", f"{owner_type}s/{owner_id}/labels", json=data)

    def _is_own_label(self, owner_type, owner_id, label_id):
        """Whether to go on with a change of a label: GitLab would also apply it to a label that is not the owner's"""
        label = self.label(owner_type, owner_id, label_id)
        return label is not None and (owner_type == "group" or label["is_project_label"])

    def update_label(self, owner_type, owner_id, label_id, data):
        """The changed label, or None when it is gone"""
        if not self._is_own_label(owner_type, owner_id, label_id):
            return None
        return self.request("PUT", f"{owner_type}s/{owner_id}/labels/{label_id}", json=data)

    def delete_label(self, owner_type, owner_id, label_id):
        if self._is_own_label(owner_type, owner_id, label_id):
            self.request("DELETE", f"{owner_type}s/{owner_id}/labels/{label_id}")

    def own_group_labels(self, group_id):
        return list(self.pages(f"groups/{group_id}/labels", {"include_ancestor_groups": "false"}))

    def label_owners(self, group_path):
        """{label id: ("project" or "group", id)} of everything below a group. REST does not tell in one go."""
        owners = {}
        for items, below, owner_type, label_type in (
            ("descendantGroups", "", "group", "GroupLabel"),
            ("projects", "includeSubgroups: true, ", "project", "ProjectLabel"),
        ):
            query = f"""query($path: ID!, $after: String) {{
              group(fullPath: $path) {{
                {items}({below}first: 50, after: $after) {{
                  pageInfo {{ hasNextPage endCursor }}
                  nodes {{
                    id
                    labels(first: 100, includeAncestorGroups: false) {{ pageInfo {{ hasNextPage }} nodes {{ id }} }}
                  }}
                }}
              }}
            }}"""
            after = None
            while True:
                group = self.graphql(query, path=group_path, after=after)["group"]
                if group is None:
                    raise GitlabError(f"GitLab did not find {group_path}")
                for node in group[items]["nodes"]:
                    owner_id = self._number(node["id"])
                    if node["labels"]["pageInfo"]["hasNextPage"]:
                        if owner_type == "group":
                            found = self.own_group_labels(owner_id)
                        else:
                            found = self.pages(f"projects/{owner_id}/labels")
                            found = [label for label in found if label["is_project_label"]]
                        label_ids = [label["id"] for label in found]
                    else:
                        # A project also names the labels of its group
                        label_ids = [
                            self._number(label["id"])
                            for label in node["labels"]["nodes"]
                            if f"/{label_type}/" in label["id"]
                        ]
                    owners.update({label_id: (owner_type, owner_id) for label_id in label_ids})
                if not group[items]["pageInfo"]["hasNextPage"]:
                    break
                after = group[items]["pageInfo"]["endCursor"]
        return owners

    # Who changed what, oldest first
    def label_events(self, project_id, iid):
        return list(self.pages(f"projects/{project_id}/issues/{iid}/resource_label_events"))

    def state_events(self, project_id, iid):
        return list(self.pages(f"projects/{project_id}/issues/{iid}/resource_state_events"))

    # Milestones
    def milestones(self, project_id):
        return list(self.pages(f"projects/{project_id}/milestones", {"include_ancestors": "true"}))

    def create_milestone(self, project_id, data):
        return self.request("POST", f"projects/{project_id}/milestones", json=data)

    # Time tracking. Both answer with the values GitLab now has.
    def set_time_estimate(self, project_id, iid, seconds):
        return self.request("POST", f"projects/{project_id}/issues/{iid}/time_estimate", {"duration": f"{seconds}s"})

    def add_time_spent(self, project_id, iid, seconds):
        return self.request("POST", f"projects/{project_id}/issues/{iid}/add_spent_time", {"duration": f"{seconds}s"})

    # Links between issues
    def links(self, project_id, iid):
        return self.request("GET", f"projects/{project_id}/issues/{iid}/links")

    def create_link(self, project_id, iid, target_project_id, target_iid):
        """The id of the new link, or None when GitLab does not allow one between the two"""
        target = {"target_project_id": target_project_id, "target_issue_iid": target_iid, "link_type": "relates_to"}
        try:
            return self.request("POST", f"projects/{project_id}/issues/{iid}/links", json=target).get("id")
        except GitlabError as e:
            # Linked in another way, or a task and its parent
            if e.status_code in (409, 422):
                return None
            raise

    def delete_link(self, project_id, iid, link_id):
        try:
            self.request("DELETE", f"projects/{project_id}/issues/{iid}/links/{link_id}")
        except GitlabError as e:
            if e.status_code != 404:
                raise

    # Awards
    @staticmethod
    def _awards_path(project_id, iid, note_id):
        note = f"/notes/{note_id}" if note_id else ""
        return f"projects/{project_id}/issues/{iid}{note}/award_emoji"

    def add_award(self, project_id, iid, note_id, name):
        """Award an emoji as the token's user. Returns whether GitLab knows it."""
        try:
            self.request("POST", self._awards_path(project_id, iid, note_id), json={"name": name})
        except GitlabError as e:
            if "not a valid emoji" in str(e):
                return False
            if "already been taken" not in str(e):
                raise
        return True

    def remove_award(self, project_id, iid, note_id, name, user_id):
        path = self._awards_path(project_id, iid, note_id)
        for award in list(self.pages(path)):
            if award["name"] == name and (award.get("user") or {}).get("id") == user_id:
                self.request("DELETE", f"{path}/{award['id']}")

    @staticmethod
    def _number(global_id):
        """The id REST uses, from "gid://gitlab/Issue/12" """
        return int(global_id.rsplit("/", 1)[1])

    def _award_list(self, awardable):
        awards = ((awardable or {}).get("awardEmoji") or {}).get("nodes") or []
        # Without a user once the account is gone
        return sorted([self._number(award["user"]["id"]), award["name"]] for award in awards if award.get("user"))

    def _add_work_items(self, found, nodes):
        for node in nodes:
            details = found.setdefault(self._number(node["id"]), {})
            for widget in node["widgets"]:
                if awards := self._award_list(widget):
                    details["awards"] = awards
                if parent := widget.get("parent"):
                    details["parent"] = self._number(parent["id"])

    def _add_notes(self, found, nodes):
        for node in nodes:
            issue_id, notes = self._number(node["id"]), {}
            page, issue = node["notes"], node["id"]
            while True:
                for note in page["nodes"]:
                    if awards := self._award_list(note):
                        notes[str(self._number(note["id"]))] = awards
                if not page["pageInfo"]["hasNextPage"]:
                    break
                query = f"query($id: IssueID!, $notesAfter: String) {{ issue(id: $id) {{ {NOTE_FIELDS} }} }}"
                answer = self.graphql(query, id=issue, notesAfter=page["pageInfo"]["endCursor"])["issue"]
                if answer is None:
                    raise GitlabError("The issue is gone")
                page = answer["notes"]
            if notes:
                found.setdefault(issue_id, {})["notes"] = notes

    def issue_details(self, project_path, iid):
        """
        What only GraphQL tells of an issue, without what is empty:
        {"awards": [[user id, name]], "notes": {note id: awards}, "parent": issue id}
        """
        query = f"""query($path: ID!, $iids: [String!], $notesAfter: String) {{
          project(fullPath: $path) {{
            workItems(iids: $iids) {{ nodes {{ {WORK_ITEM_FIELDS} }} }}
            issues(iids: $iids) {{ nodes {{ {NOTE_FIELDS} }} }}
          }}
        }}"""
        project = self.graphql(query, path=project_path, iids=[str(iid)])["project"]
        if not project or not project["workItems"]["nodes"] or not project["issues"]["nodes"]:
            # Not to be taken for an issue without any
            raise GitlabError("GitLab did not find the issue")
        found = {}
        self._add_work_items(found, project["workItems"]["nodes"])
        self._add_notes(found, project["issues"]["nodes"])
        (details,) = found.values()
        return details

    def all_issue_details(self, source_type, path):
        """{issue id: details} of every issue, some at a time"""
        found = {}
        below = {"workItems": "includeDescendants: true, ", "issues": "includeSubgroups: true, "}
        # Fewer issues with notes at once, which take GitLab longest
        for items, size, fields, add in (
            ("workItems", 100, WORK_ITEM_FIELDS, self._add_work_items),
            ("issues", 20, NOTE_FIELDS, self._add_notes),
        ):
            scope = below[items] if source_type == "group" else ""
            notes_after = ", $notesAfter: String" if items == "issues" else ""
            query = f"""query($path: ID!, $after: String{notes_after}) {{
              {source_type}(fullPath: $path) {{
                {items}({scope}first: {size}, after: $after) {{
                  pageInfo {{ hasNextPage endCursor }}
                  nodes {{ {fields} }}
                }}
              }}
            }}"""
            after = None
            while True:
                source = self.graphql(query, path=path, after=after)[source_type]
                if source is None:
                    raise GitlabError(f"GitLab did not find {path}")
                add(found, source[items]["nodes"])
                if not source[items]["pageInfo"]["hasNextPage"]:
                    break
                after = source[items]["pageInfo"]["endCursor"]
        return found

    # Files
    def upload(self, project_id, filename, content, content_type):
        return self.request("POST", f"projects/{project_id}/uploads", files={"file": (filename, content, content_type)})

    def download_upload(self, project_id, secret, filename, max_bytes=None):
        if filename in (".", ".."):
            # Not a file, but another address
            raise GitlabError("There is no such file", status_code=404)
        path = f"projects/{project_id}/uploads/{secret}/{quote(filename, safe='')}"
        _, body = self._send("GET", path, max_bytes=max_bytes)
        return body
