# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""What people read calls the product Beehive, never Plane"""

# Python imports
import json
import re
from pathlib import Path

# Third party imports
import pytest

# Django imports
from django.conf import settings
from django.template.loader import render_to_string

# Module imports
from beehive.bgtasks.workspace_seed_task import workspace_seed
from beehive.db.models import Cycle, Issue, Page, Project, User
from beehive.settings.openapi import SPECTACULAR_SETTINGS

TEMPLATES_DIR = Path(settings.BASE_DIR).parent / "templates"
TEMPLATES = sorted(path.relative_to(TEMPLATES_DIR).as_posix() for path in TEMPLATES_DIR.rglob("*.html"))
SEEDS = sorted((Path(settings.SEED_DIR) / "data").glob("*.json"))


def names_of_plane(text):
    return re.findall(r".{0,40}\bplane(?!t).{0,40}", text, re.IGNORECASE)


@pytest.mark.unit
def test_there_are_files_to_check():
    assert "emails/auth/magic_signin.html" in TEMPLATES
    assert "issues.json" in [path.name for path in SEEDS]


@pytest.mark.unit
@pytest.mark.parametrize("template", TEMPLATES)
def test_template_does_not_call_the_product_plane(template):
    assert names_of_plane((TEMPLATES_DIR / template).read_text()) == []


@pytest.mark.unit
@pytest.mark.parametrize("template", [name for name in TEMPLATES if name.startswith("emails/")])
def test_email_links_to_no_other_server(template, settings):
    settings.WEB_URL = "https://beehive.example.com"
    links = re.findall(r"""href=["'](https?://[^"']*)""", render_to_string(template, {}))
    assert [link for link in links if not link.startswith(settings.WEB_URL)] == []


@pytest.mark.unit
@pytest.mark.parametrize("path", SEEDS, ids=lambda path: path.name)
def test_seed_does_not_call_the_product_plane(path):
    assert names_of_plane(json.dumps(json.loads(path.read_text()))) == []


@pytest.mark.unit
@pytest.mark.parametrize("key", ["TITLE", "DESCRIPTION", "CONTACT", "LICENSE", "SERVERS", "TAGS"])
def test_api_documentation_does_not_call_the_product_plane(key):
    assert names_of_plane(json.dumps(SPECTACULAR_SETTINGS[key])) == []


@pytest.mark.unit
@pytest.mark.django_db
def test_new_workspace_is_seeded_by_beehive(workspace):
    workspace_seed(workspace.id)
    bot = User.objects.get(username=f"bot_user_{workspace.id}")
    assert (bot.display_name, bot.first_name, bot.bot_type) == ("Beehive", "Beehive", "WORKSPACE_SEED")
    project = Project.objects.get(workspace=workspace)
    assert project.description.startswith("Welcome to the Beehive Demo Project!")
    assert Issue.objects.filter(project=project, name="Welcome to Beehive 👋").exists()
    assert Cycle.objects.filter(project=project, name="Cycle 1: Getting Started with Beehive").exists()
    assert Page.objects.filter(workspace=workspace).count() == 2
