# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import re
from pathlib import Path

# Third party imports
import pytest

# Django imports
from django.conf import settings
from django.contrib.staticfiles import finders
from django.template.loader import render_to_string

EMAILS_DIR = Path(settings.BASE_DIR).parent / "templates" / "emails"
EMAILS = sorted(
    f"emails/{path.relative_to(EMAILS_DIR).as_posix()}"
    for path in EMAILS_DIR.rglob("*.html")
    if path.parent.name != "partials" and path.name != "test_email.html"
)


OWN_SERVER = "https://beehive.example.com"
LOGO = "emails/partials/logo.html"


@pytest.mark.unit
@pytest.mark.parametrize("template", EMAILS)
def test_email_loads_images_only_from_this_server(template, settings):
    settings.WEB_URL = f"{OWN_SERVER}/"
    html = render_to_string(template, {})

    assert f'src="{OWN_SERVER}/static/logos/beehive-logo' in html
    loaded = re.findall(r"""(?:src=["']|url\(["']?)(https?://[^"')]+)""", html)
    assert [url for url in loaded if not url.startswith(f"{OWN_SERVER}/")] == []


@pytest.mark.unit
@pytest.mark.parametrize("on_dark", [True, False])
def test_logo_reads_beehive_without_images(on_dark, settings):
    settings.WEB_URL = OWN_SERVER
    assert 'alt="Beehive"' in render_to_string(LOGO, {"on_dark": on_dark})
    settings.WEB_URL = None
    html = render_to_string(LOGO, {"on_dark": on_dark})
    assert ">Beehive</span>" in html
    assert "<img" not in html


@pytest.mark.unit
def test_logo_follows_the_background(settings):
    settings.WEB_URL = OWN_SERVER
    for on_dark, name, color in ((True, "beehive-logo-dark.png", "#ffffff"), (False, "beehive-logo.png", "#1d1f20")):
        html = render_to_string(LOGO, {"on_dark": on_dark})
        assert f"/static/logos/{name}" in html
        assert color in html
        assert finders.find(f"logos/{name}")
