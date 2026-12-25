# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import time

# Django imports
from django.core.management import BaseCommand
from django.db import DEFAULT_DB_ALIAS, connections
from django.db.utils import OperationalError

RETRY_SECONDS = 2


class Command(BaseCommand):
    """
    Pause execution until the database accepts connections.

    It waits without a limit: the first start or the recovery after a crash can take minutes, and
    nothing starts the migrator again if it gives up. The reason is printed on every try, so that a
    wrong host or password can be seen in the log.
    """

    help = "Wait until the database accepts connections"

    def handle(self, *args, **options):
        self.stdout.write("Waiting for database...")
        connection = connections[DEFAULT_DB_ALIAS]
        while True:
            try:
                # connections[...] alone does not connect yet
                connection.ensure_connection()
                break
            except OperationalError as e:
                self.stdout.write(f"Database unavailable, trying again in {RETRY_SECONDS} seconds: {e}")
                time.sleep(RETRY_SECONDS)

        self.stdout.write(self.style.SUCCESS("Database available!"))
