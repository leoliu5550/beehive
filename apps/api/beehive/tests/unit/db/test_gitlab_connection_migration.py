# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The connection of a workspace is given to its projects, on a database with the real migrations"""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone

from beehive.license.utils.encryption import decrypt_data, encrypt_data

BEFORE, AFTER = "0133_gitlab_issue_switch", "0137_gitlab_connection_per_project"
A, B = "https://a.example.com", "https://b.example.com"


def migrate(name):
    """Returns the models of then"""
    executor = MigrationExecutor(connection)
    executor.migrate([("db", name)])
    executor.loader.build_graph()
    return executor.loader.project_state([("db", name)]).apps


@pytest.fixture
def fresh_database(django_db_setup, django_db_blocker, settings):
    # The others run without migrations
    settings.MIGRATION_MODULES = {}
    name, own = connection.settings_dict["NAME"], f"{connection.settings_dict['NAME']}_migrations"
    quoted = connection.ops.quote_name(own)
    with django_db_blocker.unblock():
        with connection._nodb_cursor() as cursor:
            cursor.execute(f"DROP DATABASE IF EXISTS {quoted}")
            cursor.execute(f"CREATE DATABASE {quoted}")
        connection.close()
        connection.settings_dict["NAME"] = own
        try:
            yield
        finally:
            connection.close()
            connection.settings_dict["NAME"] = name
            with connection._nodb_cursor() as cursor:
                cursor.execute(f"DROP DATABASE {quoted}")


class Rows:
    def __init__(self, apps):
        self.model = lambda name: apps.get_model("db", name)
        self.user = self.model("User").objects.create(username="u", email="u@example.com")
        self.count = 0

    def workspace(self, slug):
        return self.model("Workspace").objects.create(name=slug, slug=slug, owner=self.user)

    def connection(self, workspace, url, token, **values):
        return self.model("GitlabConnection").objects.create(
            workspace=workspace,
            url=url,
            token=token and encrypt_data(token),
            gitlab_user_id=5,
            gitlab_username="sync",
            actor=self.user,
            created_by=self.user,
            **values,
        )

    def project(self, workspace, name):
        return self.model("Project").objects.create(name=name, identifier=name, workspace=workspace)

    def mapping(self, connection, project, **values):
        """With a link to an issue"""
        self.count += 1
        mapping = self.model("GitlabProjectSync").objects.create(
            connection=connection,
            project=project,
            workspace_id=project.workspace_id,
            source_type="group",
            source_id=7,
            source_path="group",
            default_gitlab_project_id=100,
            **values,
        )
        self.model("GitlabIssueSync").objects.create(
            project_sync=mapping,
            project=project,
            workspace_id=project.workspace_id,
            gitlab_issue_id=self.count,
            gitlab_project_id=100,
            gitlab_iid=1,
            deleted_at=mapping.deleted_at,
        )
        return mapping


@pytest.mark.unit
@pytest.mark.slow
def test_forth_and_back(fresh_database):
    rows, now = Rows(migrate(BEFORE)), timezone.now()
    one, gone, idle = rows.workspace("one"), rows.workspace("gone"), rows.workspace("idle")
    active, paused, twice, bare = (rows.project(one, name) for name in ("ACTIVE", "PAUSED", "TWICE", "BARE"))
    left = rows.project(gone, "LEFT")
    earlier = rows.connection(one, B, "glpat-b", deleted_at=now)
    connected = rows.connection(one, A, "glpat-a")
    rows.connection(idle, A, "glpat-idle")
    mappings = {
        "active": rows.mapping(connected, active, cursor=now),
        "paused": rows.mapping(connected, paused, is_active=False),
        "deleted": rows.mapping(connected, twice, deleted_at=now),
        "earlier": rows.mapping(earlier, twice, deleted_at=now),
        "again": rows.mapping(connected, twice),
        "disconnected": rows.mapping(rows.connection(gone, A, ""), left, is_active=False),
    }

    def found(apps):
        by_id = {m.id: m for m in apps.get_model("db", "GitlabProjectSync").objects.select_related("connection")}
        # None is lost, and neither is a link
        assert set(by_id) == {mapping.id for mapping in mappings.values()}
        links = apps.get_model("db", "GitlabIssueSync").objects.values_list("project_sync_id", flat=True)
        assert set(links) == set(by_id) and len(links) == len(by_id)
        return {name: by_id[mapping.id] for name, mapping in mappings.items()}

    after = migrate(AFTER)
    synced = found(after)
    assert {name: (m.is_active, m.connection.url, decrypt_data(m.connection.token)) for name, m in synced.items()} == {
        "active": (True, A, "glpat-a"),
        "paused": (False, A, "glpat-a"),
        # A token nobody can use or delete is not kept
        "deleted": (True, A, ""),
        "earlier": (True, B, ""),
        "again": (True, A, "glpat-a"),
        "disconnected": (False, A, ""),
    }
    assert synced["active"].cursor == now
    GitlabConnection = after.get_model("db", "GitlabConnection")
    # One each, and none of the workspaces is left: neither the unused nor those without a project
    assert GitlabConnection.objects.count() == len({m.connection_id for m in synced.values()}) == len(mappings)
    for name, mapping in synced.items():
        copy = mapping.connection
        assert (copy.project_id, copy.workspace_id) == (mapping.project_id, mapping.workspace_id), name
        assert (copy.gitlab_user_id, copy.gitlab_username) == (5, "sync")
        assert copy.actor_id == copy.created_by_id == rows.user.id
        assert (copy.deleted_at is None) == (name not in ("deleted", "earlier"))
    assert not GitlabConnection.objects.filter(project_id=bare.id).exists()
    prepared = after.get_model("db", "WorkspaceRole").objects.values_list("key", flat=True)
    assert set(prepared) == {"director"}

    # One of them goes to another server meanwhile
    GitlabConnection.objects.filter(project_id=paused.id).update(url=B, created_at=now - timezone.timedelta(days=1))
    after.get_model("db", "GitlabProjectSync").objects.filter(project_id=paused.id).update(is_active=True)
    before = migrate(BEFORE)
    synced = found(before)
    live = before.get_model("db", "GitlabConnection").objects.filter(deleted_at__isnull=True)
    assert sorted(live.values_list("workspace__slug", "url")) == [("gone", A), ("one", A)]
    assert synced["active"].connection_id == synced["again"].connection_id == live.get(workspace__slug="one").id
    assert synced["active"].is_active and not synced["paused"].is_active

    synced = found(migrate(AFTER))
    assert decrypt_data(synced["active"].connection.token) == "glpat-a"
    assert synced["active"].connection_id != synced["again"].connection_id
    assert (synced["paused"].connection.url, synced["paused"].connection.token) == (B, "")
    assert synced["paused"].connection.deleted_at is None
