# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import os
import ssl
import time
import uuid

# Third party imports
from ldap3 import NONE, Connection, Server, Tls
from ldap3.core.exceptions import LDAPBindError, LDAPException
from ldap3.core.results import RESULT_SIZE_LIMIT_EXCEEDED, RESULT_SUCCESS
from ldap3.utils.conv import escape_filter_chars

# Module imports
from plane.authentication.adapter.credential import CredentialAdapter
from plane.authentication.adapter.error import (
    AUTHENTICATION_ERROR_CODES,
    AuthenticationException,
)
from plane.db.models import User

LDAP_TIMEOUT_SECONDS = 5
# In which the groups of somebody who signs in must be read, or they keep the roles they have
SIGN_IN_SECONDS = 15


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


class LDAPProvider(CredentialAdapter):
    """Signs a user in with their Active Directory email (or UPN) and password"""

    provider = "ldap"

    def __init__(self, request, key, code, callback=None):
        super().__init__(request=request, provider=self.provider, callback=callback)
        self.key = key
        self.code = code
        # Of the person in the directory, once the password is accepted
        self.guid = None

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
                attributes=["mail", "userPrincipalName", "givenName", "sn", "objectGUID"],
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
        self.deadline = time.monotonic() + SIGN_IN_SECONDS
        super().set_user_data(
            {
                "email": self.__account_email(attribute_of(entry, "mail") or attribute_of(entry, "userPrincipalName")),
                "user": {
                    "avatar": "",
                    "first_name": attribute_of(entry, "givenName"),
                    "last_name": attribute_of(entry, "sn"),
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
        from plane.utils.directory_sync import is_mail_of_another

        email = email.strip().lower()
        if User.objects.filter(email=email, directory_guid__isnull=False).exists() or (
            self.guid and is_mail_of_another(email, self.guid, self.deadline)
        ):
            self.logger.warning("LDAP sign in refused - the account belongs to another person in the directory")
            raise self.__sign_in_failed()
        return email

    def authenticate(self):
        user = super().authenticate()
        if self.guid:
            from plane.utils.directory_sync import apply_at_sign_in

            apply_at_sign_in(user, self.guid, self.deadline)
        return user
