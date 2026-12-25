from django.db import migrations
from django.utils import timezone


def give_to_projects(apps, schema_editor):
    """Each mapping gets its own copy of the connection of its workspace, and keeps its links to GitLab"""
    GitlabConnection = apps.get_model("db", "GitlabConnection")
    GitlabProjectSync = apps.get_model("db", "GitlabProjectSync")
    of_workspaces = GitlabConnection.objects.filter(project__isnull=True)

    # Deleted ones too: they would go with the connection, and so would their links
    for mapping in GitlabProjectSync.objects.filter(connection__in=of_workspaces).select_related("connection"):
        old = mapping.connection
        is_in_use = mapping.deleted_at is None and old.deleted_at is None
        copy = GitlabConnection.objects.create(
            project_id=mapping.project_id,
            workspace_id=mapping.workspace_id,
            url=old.url,
            token=old.token if is_in_use else "",
            gitlab_user_id=old.gitlab_user_id,
            gitlab_username=old.gitlab_username,
            actor_id=old.actor_id,
            created_by_id=old.created_by_id,
            updated_by_id=old.updated_by_id,
            deleted_at=mapping.deleted_at,
        )
        GitlabProjectSync.objects.filter(pk=mapping.pk).update(connection=copy)

    of_workspaces.delete()


def give_to_workspaces(apps, schema_editor):
    """
    A workspace can have one connection. It gets the newest that has a token. What is synced by the same user of
    the same server goes on with it, everything else is switched off and keeps its deleted connection.
    """
    GitlabConnection = apps.get_model("db", "GitlabConnection")
    GitlabProjectSync = apps.get_model("db", "GitlabProjectSync")
    connections = GitlabConnection.objects.filter(deleted_at__isnull=True)

    kept = {}
    for connection in sorted(connections, key=lambda c: (c.token != "", c.created_at), reverse=True):
        keeper = kept.setdefault(connection.workspace_id, connection)
        if keeper is connection:
            continue
        mappings = GitlabProjectSync.objects.filter(connection=connection)
        if (connection.url, connection.gitlab_user_id) == (keeper.url, keeper.gitlab_user_id):
            mappings.update(connection=keeper)
            connection.delete()
        else:
            mappings.update(is_active=False)
            GitlabConnection.objects.filter(pk=connection.pk).update(token="", deleted_at=timezone.now())

    GitlabConnection.objects.update(project=None)


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0135_prepared_workspace_roles"),
    ]

    operations = [
        migrations.RunPython(give_to_projects, give_to_workspaces),
    ]
