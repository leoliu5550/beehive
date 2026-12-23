# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from pathlib import Path

# Third party imports
import pytest

# Django imports
from django.conf import settings
from django.template.loader import render_to_string

EMAILS_DIR = Path(settings.BASE_DIR).parent / "templates" / "emails"
EMAILS = sorted(
    f"emails/{path.relative_to(EMAILS_DIR).as_posix()}"
    for path in EMAILS_DIR.rglob("*.html")
    if path.parent.name != "partials" and path.name != "test_email.html"
)


@pytest.mark.unit
@pytest.mark.parametrize("template", EMAILS)
def test_email_shows_the_text_mark(template):
    """Every email carries Beehive's text mark, and loads no logo from another server."""
    html = render_to_string(template, {})

    assert render_to_string("emails/partials/logo.html").split(";")[0] in html
    assert ">Beehive</span>" in html
    assert "media.docs.plane.so" not in html


@pytest.mark.unit
def test_text_mark_color_follows_the_background():
    assert "#ffffff" in render_to_string("emails/partials/logo.html", {"on_dark": True})
    assert "#ffffff" not in render_to_string("emails/partials/logo.html")
