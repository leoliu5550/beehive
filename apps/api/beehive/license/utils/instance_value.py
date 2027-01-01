# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import ipaddress
import os
from email.utils import formataddr
from urllib.parse import urlsplit

# Django imports
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email

# Module imports
from beehive.license.models import InstanceConfiguration
from beehive.license.utils.encryption import decrypt_data


# Helper function to return value from the passed key
def get_configuration_value(keys):
    environment_list = []
    if settings.SKIP_ENV_VAR:
        # Get the configurations
        instance_configuration = InstanceConfiguration.objects.values("key", "value", "is_encrypted")

        for key in keys:
            for item in instance_configuration:
                if key.get("key") == item.get("key"):
                    if item.get("is_encrypted", False):
                        environment_list.append(decrypt_data(item.get("value")))
                    else:
                        environment_list.append(item.get("value"))

                    break
            else:
                environment_list.append(key.get("default"))
    else:
        # Get the configuration from os
        for key in keys:
            environment_list.append(os.environ.get(key.get("key"), key.get("default")))

    return tuple(environment_list)


def get_default_email_from(email_host_user):
    """
    Sender of emails while EMAIL_FROM is not set: the account of the mail server when that is an
    address, as most servers accept only that one, otherwise no-reply@ the host of WEB_URL.
    """
    try:
        validate_email(email_host_user)
        address = email_host_user
    except ValidationError:
        host = urlsplit(settings.WEB_URL or "").hostname or "localhost"
        try:
            ip = ipaddress.ip_address(host)
            # RFC 5321 writes an IP address in an email address as a literal
            host = f"[IPv6:{ip}]" if ip.version == 6 else f"[{ip}]"
        except ValueError:
            pass
        address = f"no-reply@{host}"
    return formataddr(("Beehive", address))


def get_email_configuration():
    *configuration, email_from = get_configuration_value(
        [
            {"key": "EMAIL_HOST", "default": os.environ.get("EMAIL_HOST")},
            {"key": "EMAIL_HOST_USER", "default": os.environ.get("EMAIL_HOST_USER")},
            {
                "key": "EMAIL_HOST_PASSWORD",
                "default": os.environ.get("EMAIL_HOST_PASSWORD"),
            },
            {"key": "EMAIL_PORT", "default": os.environ.get("EMAIL_PORT", 587)},
            {"key": "EMAIL_USE_TLS", "default": os.environ.get("EMAIL_USE_TLS", "1")},
            {"key": "EMAIL_USE_SSL", "default": os.environ.get("EMAIL_USE_SSL", "0")},
            {
                "key": "EMAIL_FROM",
                "default": os.environ.get("EMAIL_FROM"),
            },
        ]
    )
    # an installation without EMAIL_FROM has it stored as an empty string
    if not (email_from or "").strip():
        email_from = get_default_email_from(configuration[1])
    return (*configuration, email_from)
