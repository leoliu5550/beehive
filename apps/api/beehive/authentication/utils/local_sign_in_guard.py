# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from functools import wraps

# Django imports
from django.http import HttpResponseRedirect

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from beehive.authentication.adapter.error import AUTHENTICATION_ERROR_CODES, AuthenticationException
from beehive.authentication.provider.credentials.ldap import is_ldap_enabled
from beehive.authentication.utils.host import base_host
from beehive.utils.path_validator import get_safe_redirect_url


def closed_by_directory(*, is_app=False, is_space=False):
    """
    Refuse what the directory decides while people sign in through it: other ways to sign in or
    sign up, setting a password, and changing the email of an account.

    Otherwise somebody who is disabled there could still get in, e.g. with a mailed code, and
    whoever changed their email could get a second account at the next sign-in.
    Pass ``is_app`` or ``is_space`` for a form, which is answered with a redirect to that app;
    without them the answer is JSON. The instance admin at /god-mode/ is not affected.
    """

    def decorator(view_method):
        @wraps(view_method)
        def wrapper(self, request, *args, **kwargs):
            if not is_ldap_enabled():
                return view_method(self, request, *args, **kwargs)

            error = AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["DIRECTORY_SIGN_IN_ONLY"],
                error_message="DIRECTORY_SIGN_IN_ONLY",
            ).get_error_dict()
            if not (is_app or is_space):
                return Response(error, status=status.HTTP_400_BAD_REQUEST)
            return HttpResponseRedirect(
                get_safe_redirect_url(
                    base_url=base_host(request=request, is_app=is_app, is_space=is_space),
                    next_path=request.POST.get("next_path"),
                    params=error,
                )
            )

        return wrapper

    return decorator
