# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Reads groups and the people in them from Active Directory, with the service account of the LDAP sign-in.

An answer is complete or a DirectoryError: whoever is missing in it loses their roles.
"""

# Python imports
import logging
import time
import uuid
from dataclasses import dataclass

# Third party imports
from ldap3 import BASE
from ldap3.core.exceptions import LDAPBindError, LDAPException
from ldap3.core.results import RESULT_SIZE_LIMIT_EXCEEDED, RESULT_SUCCESS
from ldap3.utils.conv import escape_filter_chars

# Module imports
from .ldap import (
    LDAP_TIMEOUT_SECONDS,
    NAME_ATTRIBUTES,
    LDAPConfigurationError,
    Names,
    attribute_of,
    connect_service_account,
    get_server,
    guid_of,
    is_ldap_enabled,
    names_of,
    search_base,
)

logger = logging.getLogger("beehive.authentication")

ACTIVE_DIRECTORY = b"1.2.840.113556.1.4.800"
PAGED_RESULTS = "1.2.840.113556.1.4.319"
# LDAP_MATCHING_RULE_IN_CHAIN: through any number of nested groups
IN_CHAIN = "1.2.840.113556.1.4.1941"
# Of the SIDs of a domain, whose groups can be somebody's primary group. Others are built into every server.
DOMAIN_SID = b"\x01\x05\x00\x00\x00\x00\x00\x05\x15\x00\x00\x00"
DISABLED = 0x2
PAGE_SIZE = 500
# In one filter
BATCH = 100
# Nested groups take a server longer than finding one person
READ_TIMEOUT_SECONDS = 60
PERSON = "(objectCategory=person)(objectClass=user)"
PERSON_ATTRIBUTES = [
    "objectGUID",
    "mail",
    "userPrincipalName",
    *NAME_ATTRIBUTES,
    "cn",
    "userAccountControl",
]


class DirectoryError(Exception):
    """code and message are shown to people; the cause is only in the log"""

    def __init__(self, code, message, groups=()):
        super().__init__(message)
        self.code = code
        self.groups = list(groups)


def unreachable():
    return DirectoryError("DIRECTORY_UNREACHABLE", "Active Directory could not be reached")


def incomplete(cause):
    logger.error(f"Active Directory did not answer in full: {cause}")
    return DirectoryError("DIRECTORY_UNREACHABLE", "Active Directory did not answer in full")


@dataclass(frozen=True)
class Group:
    guid: uuid.UUID
    name: str
    dn: str
    # The last part of its SID, which people have it as their primary group by
    rid: int | None


@dataclass(frozen=True)
class Person:
    guid: uuid.UUID
    # What to call them, also if they have none of the names
    name: str
    # Lower case, and empty if there is none
    email: str
    names: Names
    is_enabled: bool


def _bytes(value):
    return "".join(f"\\{byte:02x}" for byte in value)


def _any(conditions):
    return f"(|{''.join(conditions)})"


def _batches(values):
    values = list(values)
    return [values[start : start + BATCH] for start in range(0, len(values), BATCH)]


def _rid(entry):
    [sid] = entry["raw_attributes"].get("objectSid") or [b""]
    return int.from_bytes(sid[-4:], "little") if sid.startswith(DOMAIN_SID) else None


def _group(entry):
    guid = guid_of(entry)
    if guid is None:
        raise incomplete("a group without objectGUID")
    return Group(guid, attribute_of(entry, "cn"), entry["dn"], _rid(entry))


def _person(entry):
    guid, flags = guid_of(entry), attribute_of(entry, "userAccountControl")
    if guid is None or not flags:
        # Somebody who was disabled would keep their roles
        raise incomplete("a person whose objectGUID or userAccountControl the service account may not read")
    names = names_of(entry)
    # The one people sign in with
    email = (attribute_of(entry, "mail") or attribute_of(entry, "userPrincipalName")).strip().lower()
    return Person(
        guid=guid,
        name=names.full or email.split("@")[0] or attribute_of(entry, "cn"),
        email=email,
        names=names,
        is_enabled=not int(flags) & DISABLED,
    )


class Directory:
    """with Directory() as directory: ...

    deadline, by time.monotonic(), is for a sign-in: nothing is asked whose answer could come later.
    """

    def __init__(self, deadline=None):
        self.deadline = deadline
        self.timeout = LDAP_TIMEOUT_SECONDS if deadline else READ_TIMEOUT_SECONDS

    def _refuse_if_late(self):
        if self.deadline and time.monotonic() + self.timeout > self.deadline:
            logger.warning("Active Directory is too slow for a sign-in")
            raise unreachable()

    def __enter__(self):
        if not is_ldap_enabled():
            raise DirectoryError("DIRECTORY_UNREACHABLE", "The sign-in with Active Directory is off")
        self._refuse_if_late()
        try:
            self.connection = connect_service_account(get_server(), timeout=self.timeout)
        except LDAPBindError as e:
            logger.exception("The service account was refused")
            raise DirectoryError("DIRECTORY_REFUSED", "Active Directory refused the service account") from e
        except (LDAPException, LDAPConfigurationError, OSError) as e:
            logger.exception("Active Directory could not be reached")
            raise unreachable() from e
        try:
            self._check_server()
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *args):
        try:
            self.connection.unbind()
        except (LDAPException, OSError):
            logger.info("The connection to Active Directory was already closed")

    def _ask(self, base, search_filter, attributes, **options):
        self._refuse_if_late()
        try:
            self.connection.search(base, search_filter, attributes=attributes, **options)
        except (LDAPException, OSError) as e:
            logger.exception("Active Directory stopped answering")
            raise unreachable() from e
        # It also returns referrals to its other partitions
        return self.connection.result, [
            entry for entry in self.connection.response or [] if entry["type"] == "searchResEntry"
        ]

    def _check_server(self):
        # Another one finds nobody in a group, as it does not know IN_CHAIN
        result, entries = self._ask("", "(objectClass=*)", ["supportedCapabilities"], search_scope=BASE)
        capabilities = entries[0]["raw_attributes"].get("supportedCapabilities", []) if entries else []
        if result["result"] != RESULT_SUCCESS or ACTIVE_DIRECTORY not in capabilities:
            raise incomplete("the server is no Active Directory")

    def _search(self, search_filter, attributes):
        """All entries, or an error"""
        found, cookie = [], None
        while True:
            result, entries = self._ask(
                self._base(),
                search_filter,
                attributes,
                paged_size=PAGE_SIZE,
                paged_criticality=True,
                paged_cookie=cookie,
            )
            if result["result"] != RESULT_SUCCESS:
                raise incomplete(result["description"])
            found += entries
            try:
                cookie = result["controls"][PAGED_RESULTS]["value"]["cookie"]
            except (KeyError, TypeError) as e:
                raise incomplete("it did not say whether there is more") from e
            if not cookie:
                return found

    @staticmethod
    def _base():
        try:
            return search_base()
        except LDAPConfigurationError as e:
            raise unreachable() from e

    def search_groups(self, text, limit=50):
        """Groups whose name contains the text, by name. The only answer that may be cut."""
        name = f"*{escape_filter_chars(text)}*" if text else "*"
        result, entries = self._ask(
            self._base(),
            f"(&(objectClass=group)(|(cn={name})(sAMAccountName={name})))",
            ["objectGUID", "cn", "objectSid"],
            size_limit=limit,
        )
        if result["result"] not in (RESULT_SUCCESS, RESULT_SIZE_LIMIT_EXCEEDED):
            raise incomplete(result["description"])
        return sorted((_group(entry) for entry in entries), key=lambda group: (group.name.lower(), group.dn))

    def groups(self, guids):
        """{guid: Group} of those that exist"""
        entries = []
        for batch in _batches(guids):
            wanted = _any(f"(objectGUID={_bytes(guid.bytes_le)})" for guid in batch)
            entries += self._search(f"(&(objectClass=group){wanted})", ["objectGUID", "cn", "objectSid"])
        return {group.guid: group for group in map(_group, entries)}

    def people_in(self, group):
        """Everybody in the group or in one within it, also those who have one of these as primary group"""
        dn = escape_filter_chars(group.dn)
        nested = self._search(f"(&(objectClass=group)(memberOf:{IN_CHAIN}:={dn}))", ["objectSid"])
        rids = sorted({rid for rid in (group.rid, *map(_rid, nested)) if rid is not None})
        # The primary group is not in memberOf
        ways = _any([f"(memberOf:{IN_CHAIN}:={dn})", *(f"(primaryGroupID={rid})" for rid in rids)])
        people = map(_person, self._search(f"(&{PERSON}{ways})", PERSON_ATTRIBUTES))
        return {person.guid: person for person in people}

    def person(self, guid):
        """(Person, guids of all groups they are in), the same groups that people_in finds them in"""
        entries = self._search(
            f"(&{PERSON}(objectGUID={_bytes(guid.bytes_le)}))", [*PERSON_ATTRIBUTES, "objectSid", "primaryGroupID"]
        )
        if len(entries) != 1:
            raise incomplete("a person who just signed in was not found")
        [entry] = entries
        [sid] = entry["raw_attributes"].get("objectSid") or [b""]
        primary_rid = attribute_of(entry, "primaryGroupID")
        if not sid or not primary_rid:
            raise incomplete("a person whose primary group the service account may not read")
        primary_sid = sid[:-4] + int(primary_rid).to_bytes(4, "little")
        primary = self._search(f"(&(objectClass=group)(objectSid={_bytes(primary_sid)}))", ["objectGUID"])
        within = [entry["dn"], *(group["dn"] for group in primary)]
        found = self._search(
            f"(&(objectClass=group){_any(f'(member:{IN_CHAIN}:={escape_filter_chars(dn)})' for dn in within)})",
            ["objectGUID"],
        )
        return _person(entry), {guid_of(group) for group in [*primary, *found]}

    def people(self, guids):
        """{guid: Person} of those that exist, also who is disabled"""
        entries = []
        for batch in _batches(guids):
            wanted = _any(f"(objectGUID={_bytes(guid.bytes_le)})" for guid in batch)
            entries += self._search(f"(&{PERSON}{wanted})", PERSON_ATTRIBUTES)
        return {person.guid: person for person in map(_person, entries)}

    def holders(self, emails):
        """{email: guids of everybody who has it as mail or UPN}"""
        found = {email: set() for email in emails}
        for batch in _batches(found):
            wanted = _any(f"(mail={email})(userPrincipalName={email})" for email in map(escape_filter_chars, batch))
            for entry in self._search(f"(&{PERSON}{wanted})", ["objectGUID", "mail", "userPrincipalName"]):
                for name in ("mail", "userPrincipalName"):
                    email = attribute_of(entry, name).strip().lower()
                    if email in found:
                        found[email].add(guid_of(entry))
        return found
