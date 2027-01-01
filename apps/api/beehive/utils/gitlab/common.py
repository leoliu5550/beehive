# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import logging
import re
from contextlib import contextmanager
from urllib.parse import urlsplit

# Third party imports
from redis.exceptions import RedisError

# Module imports
from beehive.utils.gitlab.client import GitlabUnavailable

logger = logging.getLogger("beehive.worker")

EXTERNAL_SOURCE = "gitlab"

# Failures that are not about one issue. RedisError covers the loss of the lock.
FATAL = (GitlabUnavailable, RedisError)


DEFAULT_PORTS = {"http": 80, "https": 443}


def server_of(url):
    """What tells one GitLab server from another. Moving from http to https is not a new server."""
    parts = urlsplit(url)
    port = parts.port if parts.port != DEFAULT_PORTS[parts.scheme] else None
    return parts.hostname, port, parts.path.rstrip("/")


class SwitchedOff(Exception):
    """The sync of a work item was turned off while it was running"""

    def __init__(self, issue_id):
        super().__init__(f"The sync of work item {issue_id} was turned off")
        self.issue_id = issue_id


# The notes posted for people name the app they come from. Those from before it was named Beehive say Plane, and
# are to be recognised for as long as GitLab has them.
APP_NAME = "Beehive"
FORMER_APP_NAME = "Plane"
APP_NAMES = rf"(?:{APP_NAME}|{FORMER_APP_NAME})"

MARKUP = re.compile(r"[*\n\\\[\]<>`@]")


@contextmanager
def collect_errors(errors, subject):
    """Note the failure of one item and carry on with the next"""
    try:
        yield
    except (*FATAL, SwitchedOff):
        raise
    except Exception as e:
        logger.exception(f"GitLab sync: {subject} failed")
        errors.append((subject, e))


def plain_text(text):
    """A name to write within a line of Markdown, where it must not format, link or mention anything"""
    return MARKUP.sub(" ", text or "").strip()
