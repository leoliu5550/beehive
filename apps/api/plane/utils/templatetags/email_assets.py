# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django import template
from django.conf import settings

register = template.Library()


@register.simple_tag
def email_logo_url(on_dark=False):
    """The logo as this server serves it, or "" when WEB_URL does not say where the server is.

    The proxy sends /static/ to the API, which collects the static files each time it starts.
    """
    web_url = (settings.WEB_URL or "").rstrip("/")
    name = "beehive-logo-dark.png" if on_dark else "beehive-logo.png"
    return f"{web_url}/static/logos/{name}" if web_url else ""
