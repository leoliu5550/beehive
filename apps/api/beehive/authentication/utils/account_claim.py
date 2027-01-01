# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import uuid

from beehive.db.models import APIToken, Session
from beehive.license.models import InstanceAdmin


def end_unverified_access(user):
    """End every session and API token of an account whose mailbox was just proven for the first time.

    Anyone can sign up with a password for an email they don't own, so whatever access existed while
    the account was unverified may belong to someone else. Call it after the new password is saved.
    """
    Session.objects.filter(user_id=str(user.id)).delete()
    APIToken.objects.filter(user=user, is_active=True).update(is_active=False)


def claim_account(user):
    """The mailbox of an existing account was just proven, by the directory or a message to it. Save the user after.

    A password sign-up never proved the mailbox, so its password may be someone else's.
    Instance admins are exempt: they set up the instance and sign in to it with that password.
    """
    if not user.is_email_verified and not InstanceAdmin.objects.filter(user=user).exists():
        # The new password is saved on its own first, so the old one can't open a session after the
        # sessions are ended. is_password_autoset flips only at the final save, so set-password keeps
        # refusing whoever is still signed in until then.
        user.set_password(uuid.uuid4().hex)
        user.save(update_fields=["password"])
        end_unverified_access(user)
        user.is_password_autoset = True
    user.is_email_verified = True
