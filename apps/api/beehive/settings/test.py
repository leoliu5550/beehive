# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Test Settings"""

# Python imports
import os
from urllib.parse import urlsplit, urlunsplit

# With `pytest -n`, each process gets a Redis database of its own, as it does in Postgres. Otherwise their rate limits
# would add up, and one would empty the cache of the others. It has to be set before common reads it.
if (_worker := os.environ.get("PYTEST_XDIST_WORKER")) and os.environ.get("REDIS_URL"):
    _number = int(_worker.removeprefix("gw"))
    if _number > 15:
        raise RuntimeError("Redis has 16 databases, so tests can run in at most 16 processes")
    os.environ["REDIS_URL"] = urlunsplit(urlsplit(os.environ["REDIS_URL"])._replace(path=f"/{_number}"))

from .common import *  # noqa: E402, F403

DEBUG = True

# Send it in a dummy outbox
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

# The real one is slow on purpose, and almost every test creates users
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

INSTALLED_APPS.append(  # noqa
    "beehive.tests"
)
