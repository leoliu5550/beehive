# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import json
from urllib.parse import quote, urlencode, urlparse

# Django imports
from django.conf import settings

# Module imports
from plane.utils.url_security import pinned_fetch, read_capped_body

TIMEOUT_SECONDS = 20
PAGE_SIZE = 100
MAX_RESPONSE_BYTES = 20 * 1024 * 1024


class GitlabError(Exception):
    """GitLab could not be reached or refused the request"""

    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


class GitlabUnavailable(GitlabError):
    """No request would work at the moment, so there is no point in going on"""


UNAVAILABLE_STATUSES = (401, 429, 502, 503, 504)


class GitlabClient:
    """The part of the GitLab REST API the sync uses"""

    def __init__(self, url, token, before_request=None):
        self.base_url = url.rstrip("/")
        self.token = token
        self.before_request = before_request
        if urlparse(self.base_url).scheme not in ("http", "https"):
            raise GitlabError("The GitLab URL must start with https:// or http://")

    def _send(self, method, path, params=None, **kwargs):
        if not self.token:
            # Without one GitLab answers for the public, which could pass for issues being gone
            raise GitlabUnavailable("The stored GitLab token cannot be read. Enter it again.")
        url = f"{self.base_url}/api/v4/{path}"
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
            body, truncated = read_capped_body(response, MAX_RESPONSE_BYTES, TIMEOUT_SECONDS * 3)
        except OSError as e:
            # First, as some are a ValueError too. Their message can hold the token.
            raise GitlabUnavailable(f"GitLab could not be reached: {type(e).__name__}")
        except ValueError as e:
            raise GitlabUnavailable(
                f"The GitLab address cannot be used: {e}. "
                "The operator lists servers on a private network in GITLAB_ALLOWED_HOSTS."
            )
        if truncated:
            raise GitlabError("The GitLab response is too large")
        # A redirect is not followed: it would carry the token to another address
        if not 200 <= response.status_code < 300:
            error = GitlabUnavailable if response.status_code in UNAVAILABLE_STATUSES else GitlabError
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
        """Yield issues by last update, oldest first"""
        after, page, seen = updated_after.isoformat() if updated_after else None, 1, set()
        while True:
            params = {"scope": "all", "state": "all", "order_by": "updated_at", "sort": "asc"}
            params.update({"per_page": PAGE_SIZE, "page": page})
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

    # Milestones
    def milestones(self, project_id):
        return list(self.pages(f"projects/{project_id}/milestones", {"include_ancestors": "true"}))

    def create_milestone(self, project_id, data):
        return self.request("POST", f"projects/{project_id}/milestones", json=data)

    # Files
    def upload(self, project_id, filename, content, content_type):
        return self.request("POST", f"projects/{project_id}/uploads", files={"file": (filename, content, content_type)})

    def download_upload(self, project_id, secret, filename):
        _, body = self._send("GET", f"projects/{project_id}/uploads/{secret}/{quote(filename, safe='')}")
        return body
