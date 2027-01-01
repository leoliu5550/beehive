# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import os
import re
import ssl
import time
import uuid
from dataclasses import dataclass

# Third party imports
from ldap3 import NONE, Connection, Server, Tls
from ldap3.core.exceptions import LDAPBindError, LDAPException
from ldap3.core.results import RESULT_SIZE_LIMIT_EXCEEDED, RESULT_SUCCESS
from ldap3.utils.conv import escape_filter_chars

# Module imports
from beehive.authentication.adapter.credential import CredentialAdapter
from beehive.authentication.adapter.error import (
    AUTHENTICATION_ERROR_CODES,
    AuthenticationException,
)
from beehive.db.models import User

LDAP_TIMEOUT_SECONDS = 5
# In which the groups of somebody who signs in must be read, or they keep the roles they have
SIGN_IN_SECONDS = 15
NAME_ATTRIBUTES = ["displayName", "givenName", "sn"]
# The fields of an account that hold them
NAME_FIELDS = ["display_name", "first_name", "last_name"]
# Chinese characters, Kana and Hangul. getFullName of the web app has the same rule.
CJK = re.compile(
    "[\u1100-\u11ff\u2e80-\u2fdf\u3005\u3007\u3040-\u30ff\u3130-\u318f\u31f0-\u31ff\u3400-\u4dbf\u4e00-\u9fff"
    "\uac00-\ud7af\uf900-\ufaff\uff66-\uff9f\U00020000-\U0003ffff]"
)


class LDAPConfigurationError(Exception):
    """The LDAP settings are missing or unusable"""


def is_ldap_enabled():
    return os.environ.get("IS_LDAP_ENABLED", "0") == "1"


def _required_setting(key):
    value = os.environ.get(key)
    if not value:
        raise LDAPConfigurationError(f"{key} is not set")
    return value


def get_server():
    url = _required_setting("LDAP_SERVER_URL")
    # A simple bind sends the password as is, so it must never leave over plain LDAP
    if not url.lower().startswith("ldaps://"):
        raise LDAPConfigurationError("LDAP_SERVER_URL must start with ldaps://")
    tls = Tls(validate=ssl.CERT_REQUIRED, ca_certs_file=os.environ.get("LDAP_CA_CERT_FILE") or None)
    return Server(url, tls=tls, get_info=NONE, connect_timeout=LDAP_TIMEOUT_SECONDS)


def connect(server, user, password, timeout=LDAP_TIMEOUT_SECONDS):
    """Open a connection bound as the user; raises LDAPBindError if the credentials are refused"""
    return Connection(
        server,
        user=user,
        password=password,
        auto_bind=True,
        auto_referrals=False,
        receive_timeout=timeout,
    )


def connect_service_account(server, **kwargs):
    return connect(server, _required_setting("LDAP_BIND_DN"), _required_setting("LDAP_BIND_PASSWORD"), **kwargs)


def search_base():
    return _required_setting("LDAP_BASE_DN")


def attribute_of(entry, name):
    values = entry["raw_attributes"].get(name)
    return values[0].decode("utf-8") if values else ""


def guid_of(entry):
    values = entry["raw_attributes"].get("objectGUID")
    return uuid.UUID(bytes_le=values[0]) if values else None


@dataclass(frozen=True)
class Names:
    """Of a person in the directory, each empty if there is none"""

    full: str
    first: str
    last: str


def names_of(entry):
    full, first, last = (attribute_of(entry, name).strip()[:255] for name in NAME_ATTRIBUTES)
    if not full:
        full = f"{last}{first}" if CJK.search(last + first) else f"{first} {last}".strip()
    return Names(full[:255], first, last)


def take_names(user, names):
    """Give the account the names of the directory, without saving it. Returns whether something changed."""
    changed = False
    for field, name in zip(NAME_FIELDS, (names.full, names.first, names.last)):
        if name and getattr(user, field) != name:
            setattr(user, field, name)
            changed = True
    return changed


class LDAPProvider(CredentialAdapter):
    """Signs a user in with their Active Directory email (or UPN) and password"""

    provider = "ldap"

    def __init__(self, request, key, code, callback=None):
        super().__init__(request=request, provider=self.provider, callback=callback)
        self.key = key
        self.code = code
        # Of the person in the directory, once the password is accepted
        self.guid = None
        self.names = None

    def __sign_in_failed(self):
        return AuthenticationException(
            error_code=AUTHENTICATION_ERROR_CODES["AUTHENTICATION_FAILED_SIGN_IN"],
            error_message="AUTHENTICATION_FAILED_SIGN_IN",
            payload={"email": self.key},
        )

    def __find_entry(self, server):
        """Look the user up with the service account. Returns None unless exactly one user matches."""
        login = escape_filter_chars(self.key)
        with connect_service_account(server) as connection:
            connection.search(
                search_base=search_base(),
                search_filter=(
                    f"(&(objectCategory=person)(objectClass=user)(|(mail={login})(userPrincipalName={login})))"
                ),
                attributes=["mail", "userPrincipalName", "objectGUID", *NAME_ATTRIBUTES],
                size_limit=2,
            )
            if connection.result["result"] not in (RESULT_SUCCESS, RESULT_SIZE_LIMIT_EXCEEDED):
                raise LDAPConfigurationError(f"LDAP search failed: {connection.result['description']}")
            # AD also returns referrals to its other partitions
            entries = [item for item in connection.response if item["type"] == "searchResEntry"]
        return entries[0] if len(entries) == 1 else None

    def __is_password_valid(self, server, dn):
        try:
            with connect(server, dn, self.code):
                return True
        except LDAPBindError:
            return False

    def set_user_data(self):
        # A bind with an empty password is an anonymous bind, which a server may accept
        if not self.code:
            raise self.__sign_in_failed()

        try:
            server = get_server()
            entry = self.__find_entry(server)
            is_valid = entry is not None and self.__is_password_valid(server, entry["dn"])
        except (LDAPException, LDAPConfigurationError):
            # The user sees a plain failed sign in; the cause is only in the log
            self.logger.exception("LDAP sign in could not be completed")
            raise self.__sign_in_failed()

        if not is_valid:
            self.logger.warning("LDAP authentication failed - invalid credentials")
            raise self.__sign_in_failed()

        self.guid = guid_of(entry)
        self.names = names_of(entry)
        self.deadline = time.monotonic() + SIGN_IN_SECONDS
        super().set_user_data(
            {
                "email": self.__account_email(attribute_of(entry, "mail") or attribute_of(entry, "userPrincipalName")),
                "user": {
                    "avatar": "",
                    "first_name": self.names.first,
                    "last_name": self.names.last,
                    "display_name": self.names.full,
                    "provider_id": "",
                    # The directory password is never stored
                    "is_password_autoset": True,
                },
            }
        )

    def __account_email(self, email):
        """The email of the account that belongs to this person, who may have another address by now"""
        own = User.objects.filter(directory_guid=self.guid).first() if self.guid else None
        if own:
            return own.email
        # Imported here, as it imports the permissions, which import much
        from beehive.utils.directory_sync import is_mail_of_another

        email = email.strip().lower()
        if User.objects.filter(email=email, directory_guid__isnull=False).exists() or (
            self.guid and is_mail_of_another(email, self.guid, self.deadline)
        ):
            self.logger.warning("LDAP sign in refused - the account belongs to another person in the directory")
            raise self.__sign_in_failed()
        return email

    def __save_names(self, user):
        # Read again: it may be tied to the directory only now, or what was done with it undone
        account = User.objects.filter(pk=user.pk, directory_guid=self.guid).first()
        if account:
            take_names(user, self.names)
            if take_names(account, self.names):
                account.save(update_fields=[*NAME_FIELDS, "updated_at"])

    def authenticate(self):
        user = super().authenticate()
        if self.guid:
            from beehive.utils.directory_sync import apply_at_sign_in

            apply_at_sign_in(user, self.guid, self.deadline)
            self.__save_names(user)
        return user
