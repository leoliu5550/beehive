# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Beehive stores a reaction as the decimal code points of its emoji ("10084-65039"), GitLab as a name ("heart").

emoji.json holds {name: code points} of every emoji GitLab 19.7 has, taken from its own index, with the
code points in the form Beehive's emoji picker produces.
"""

# Python imports
import json
from functools import lru_cache
from pathlib import Path

VARIATION_SELECTOR = "65039"


def _key(code):
    # With or without the selector it is the same emoji
    return "-".join(point for point in code.split("-") if point != VARIATION_SELECTOR)


@lru_cache(maxsize=1)
def _tables():
    codes = json.loads((Path(__file__).parent / "emoji.json").read_text())
    return codes, {_key(code): name for name, code in codes.items()}


def emoji_name(code):
    """GitLab's name of a Beehive reaction, or "" when GitLab does not have the emoji"""
    return _tables()[1].get(_key(code), "")


def emoji_code(name):
    """The Beehive reaction for an emoji of GitLab, or None"""
    return _tables()[0].get(name)
