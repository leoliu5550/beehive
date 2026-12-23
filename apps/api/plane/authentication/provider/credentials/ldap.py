# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import os
import ssl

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

LDAP_TIMEOUT_SECONDS = 5


class LDAPConfigurationError(Exception):
    """The LDAP settings are missing or unusable"""


def is_ldap_enabled():
    return os.environ.get("IS_LDAP_ENABLED", "0") == "1"


def _required_setting(key):
    value = os.environ.get(key)
    if not value:
        raise LDAPConfigurationError(f"{key} is not set")
    return value


class LDAPProvider(CredentialAdapter):
    """Signs a user in with their Active Directory email (or UPN) and password"""

    provider = "ldap"

    def __init__(self, request, key, code, callback=None):
        super().__init__(request=request, provider=self.provider, callback=callback)
        self.key = key
        self.code = code

    def __sign_in_failed(self):
        return AuthenticationException(
            error_code=AUTHENTICATION_ERROR_CODES["AUTHENTICATION_FAILED_SIGN_IN"],
            error_message="AUTHENTICATION_FAILED_SIGN_IN",
            payload={"email": self.key},
        )

    def __get_server(self):
        url = _required_setting("LDAP_SERVER_URL")
        # A simple bind sends the password as is, so it must never leave over plain LDAP
        if not url.lower().startswith("ldaps://"):
            raise LDAPConfigurationError("LDAP_SERVER_URL must start with ldaps://")
        tls = Tls(validate=ssl.CERT_REQUIRED, ca_certs_file=os.environ.get("LDAP_CA_CERT_FILE") or None)
        return Server(url, tls=tls, get_info=NONE, connect_timeout=LDAP_TIMEOUT_SECONDS)

    def __connect(self, server, user, password):
        """Open a connection bound as the user; raises LDAPBindError if the credentials are refused"""
        return Connection(
            server,
            user=user,
            password=password,
            auto_bind=True,
            auto_referrals=False,
            receive_timeout=LDAP_TIMEOUT_SECONDS,
        )

    def __find_entry(self, server):
        """Look the user up with the service account. Returns None unless exactly one user matches."""
        login = escape_filter_chars(self.key)
        with self.__connect(
            server, _required_setting("LDAP_BIND_DN"), _required_setting("LDAP_BIND_PASSWORD")
        ) as connection:
            connection.search(
                search_base=_required_setting("LDAP_BASE_DN"),
                search_filter=(
                    f"(&(objectCategory=person)(objectClass=user)(|(mail={login})(userPrincipalName={login})))"
                ),
                attributes=["mail", "userPrincipalName", "givenName", "sn"],
                size_limit=2,
            )
            if connection.result["result"] not in (RESULT_SUCCESS, RESULT_SIZE_LIMIT_EXCEEDED):
                raise LDAPConfigurationError(f"LDAP search failed: {connection.result['description']}")
            # AD also returns referrals to its other partitions
            entries = [item for item in connection.response if item["type"] == "searchResEntry"]
        return entries[0] if len(entries) == 1 else None

    def __is_password_valid(self, server, dn):
        try:
            with self.__connect(server, dn, self.code):
                return True
        except LDAPBindError:
            return False

    def set_user_data(self):
        # A bind with an empty password is an anonymous bind, which a server may accept
        if not self.code:
            raise self.__sign_in_failed()

        try:
            server = self.__get_server()
            entry = self.__find_entry(server)
            is_valid = entry is not None and self.__is_password_valid(server, entry["dn"])
        except (LDAPException, LDAPConfigurationError):
            # The user sees a plain failed sign in; the cause is only in the log
            self.logger.exception("LDAP sign in could not be completed")
            raise self.__sign_in_failed()

        if not is_valid:
            self.logger.warning("LDAP authentication failed - invalid credentials")
            raise self.__sign_in_failed()

        def attribute(name):
            values = entry["raw_attributes"].get(name)
            return values[0].decode("utf-8") if values else ""

        email = attribute("mail") or attribute("userPrincipalName")
        super().set_user_data({
            "email": email,
            "user": {
                "avatar": "",
                "first_name": attribute("givenName"),
                "last_name": attribute("sn"),
                "provider_id": "",
                # The directory password is never stored
                "is_password_autoset": True,
            },
        })
