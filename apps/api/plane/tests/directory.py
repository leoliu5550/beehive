# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A small Active Directory for tests. It stands in for ldap3.Connection and understands the filters we send."""

import re
import uuid

from ldap3.core.exceptions import LDAPBindError, LDAPSocketReceiveError

BASE = "DC=example,DC=test"
SERVICE = (f"CN=svc,{BASE}", "svc-password")
PASSWORD = "Directory-Passw0rd!"
CHAIN = "1.2.840.113556.1.4.1941"
PAGED = "1.2.840.113556.1.4.319"
DOMAIN = bytes.fromhex("010500000000000515000000" + "0a000000" + "0b000000" + "0c000000")
DOMAIN_USERS = 513


class FakeDirectory:
    def __init__(self):
        self.entries = {}
        self.members = {}
        self.next_rid = 1100
        self.page_size = 2
        self.searches = []
        self.capabilities = [b"1.2.840.113556.1.4.800"]
        self.timeouts = []
        # Raised by connecting
        self.error = None
        # What goes wrong at the search with this number (from 0): "size", "cut", "no_control"
        self.trouble = {}
        # Called before each search
        self.before_search = lambda number: None

    # ---- What is in it

    def _add(self, kind, name, **attributes):
        dn = f"CN={name},{BASE}"
        self.next_rid += 1
        guid = uuid.uuid4()
        rid = attributes.pop("rid", self.next_rid)
        self.entries[dn] = {
            "kind": kind,
            "objectGUID": guid.bytes_le,
            "objectSid": DOMAIN + rid.to_bytes(4, "little"),
            "cn": name,
            **{key: value for key, value in attributes.items() if value},
        }
        return guid

    def person(self, name, mail=None, primary=DOMAIN_USERS, **attributes):
        values = {
            "mail": mail,
            "displayName": name,
            "givenName": name,
            "userAccountControl": "512",
            "primaryGroupID": str(primary),
        }
        return self._add("person", name, **{**values, **attributes})

    def group(self, name, *members, **attributes):
        guid = self._add("group", name, **attributes)
        self.put(name, *members)
        return guid

    def dn(self, name):
        return next(dn for dn, entry in self.entries.items() if entry["cn"] == name)

    def put(self, group, *names):
        self.members.setdefault(self.dn(group), set()).update(self.dn(name) for name in names)

    def take(self, group, *names):
        self.members[self.dn(group)] -= {self.dn(name) for name in names}

    def set(self, name, **attributes):
        self.entries[self.dn(name)].update(attributes)

    def remove(self, name):
        dn = self.dn(name)
        del self.entries[dn]
        self.members.pop(dn, None)
        for members in self.members.values():
            members.discard(dn)

    def rename(self, name, new):
        old, dn = self.dn(name), f"CN={new},{BASE}"
        self.entries[dn] = {**self.entries.pop(old), "cn": new}
        if old in self.members:
            self.members[dn] = self.members.pop(old)
        for members in self.members.values():
            if old in members:
                members.remove(old)
                members.add(dn)

    # ---- ldap3.Connection

    def __call__(self, server, user, password, **kwargs):
        if self.error:
            raise self.error
        if (user, password) != SERVICE and not (user in self.entries and password == PASSWORD):
            raise LDAPBindError("invalidCredentials")
        self.timeouts.append(kwargs["receive_timeout"])
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def unbind(self):
        pass

    def search(self, search_base, search_filter, attributes, size_limit=0, paged_size=None, paged_cookie=None, **_):
        self.result, self.response = {"result": 0, "description": "success"}, []
        if search_base == "":
            self.response = [self._entry("", {"supportedCapabilities": self.capabilities}, attributes)]
            return
        number = len(self.searches)
        self.searches.append(search_filter)
        self.before_search(number)
        trouble = self.trouble.get(number)
        if trouble == "cut":
            raise LDAPSocketReceiveError("connection lost")
        found = [dn for dn in sorted(self.entries) if self._matches(dn, search_filter)]
        if paged_size:
            start = int(paged_cookie or 0)
            end = start + self.page_size
            cookie = str(end).encode() if end < len(found) else b""
            found = found[start:end]
            self.result["controls"] = {PAGED: {"value": {"size": 0, "cookie": cookie}}}
        elif size_limit and len(found) > size_limit:
            found = found[:size_limit]
            self.result.update(result=4, description="sizeLimitExceeded")
        if trouble == "size":
            self.result.update(result=4, description="sizeLimitExceeded")
        if trouble == "no_control":
            del self.result["controls"]
        self.response = [
            *(self._entry(dn, self.entries[dn], attributes) for dn in found),
            {"type": "searchResRef", "uri": ["ldaps://other"]},
        ]

    @staticmethod
    def _entry(dn, entry, attributes):
        def raw(value):
            values = value if isinstance(value, list) else [value]
            return [value.encode() if isinstance(value, str) else value for value in values]

        return {
            "type": "searchResEntry",
            "dn": dn,
            "raw_attributes": {name: raw(entry[name]) for name in attributes if name in entry},
        }

    def _groups_of(self, dn):
        """Through the chain, never by primary group"""
        found, new = set(), {dn}
        while new:
            new = {group for group, members in self.members.items() if members & new} - found
            found |= new
        return found

    def _matches(self, dn, text):
        assert text[0] == "(" and text[-1] == ")", text
        inner = text[1:-1]
        if inner[0] in "&|":
            parts, depth, start = [], 0, 1
            for at, letter in enumerate(inner[1:], 1):
                depth += {"(": 1, ")": -1}.get(letter, 0)
                if depth == 0:
                    parts.append(inner[start : at + 1])
                    start = at + 1
            assert parts and depth == 0, text
            return (all if inner[0] == "&" else any)(self._matches(dn, part) for part in parts)
        name, wanted = inner.split("=", 1)
        entry = self.entries[dn]
        if name in ("objectClass", "objectCategory"):
            return entry["kind"] == {"user": "person"}.get(wanted, wanted)
        raw = re.sub(rb"\\([0-9a-fA-F]{2})", lambda match: bytes([int(match[1], 16)]), wanted.strip("*").encode())
        if name == f"memberOf:{CHAIN}:":
            return raw.decode() in self._groups_of(dn)
        if name == f"member:{CHAIN}:":
            return dn in self._groups_of(raw.decode())
        value = entry.get(name)
        if value is None:
            return False
        if isinstance(value, bytes):
            return value == raw
        if "*" in wanted:
            return raw.decode().lower() in value.lower()
        return value.lower() == raw.decode().lower()
