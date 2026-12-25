# Upgrade Beehive

English | [繁體中文](./zh-TW/upgrade.md)

Commands run as root (`sudo -i`), with Beehive in `/opt/beehive`. You need the [backup script](./backup-and-restore.md#set-up-the-backup).

## What to expect

- During the build, the old version keeps running. When it is done, the containers are replaced and the database is updated. People cannot work from then until the API is ready.
- How long that takes depends on the size of the database and on what the upgrade changes. Choose a time when nobody works.
- What people enter between the backup and the upgrade is lost if you have to go back.

> [!WARNING]
> Never upgrade without a backup from right before. The database cannot be turned back to an older version without one.

## Upgrade

1. Read what is new in the [CHANGELOG](../CHANGELOG.md), from the date of your version on. This shows the version you run. Note it down:

   ```bash
   cd /opt/beehive
   git log -1 --format='%H %cd'
   ```

2. Make a backup, **before** `git pull`, as it also notes the version. Go on only if it says `Backup finished:`.

   ```bash
   beehive-backup
   ```

3. Get the new version. `git switch main` matters only if you went back to an older version before:

   ```bash
   git switch main
   git pull
   ```

   It stops with `Your local changes ... would be overwritten`? See [If you changed files](#if-you-changed-files).

4. Add new settings. What you have set stays:

   ```bash
   ./setup.sh
   ```

   If it says that every user of this machine can read the `.env` files, run the `chmod` command that it shows.

5. Build and start:

   ```bash
   docker compose up --build -d
   ```

   If the build fails, the old version keeps running. See [If the build fails](#if-the-build-fails).

6. Watch the database being updated. The command ends by itself when the migrator is done:

   ```bash
   docker compose logs -f migrator
   ```

7. Check:

   ```bash
   docker compose ps -a
   docker compose logs --tail 20 api
   ```

   - `plane-migrator` must be `Exited (0)`, all others `Up`.
   - The log of the API ends with `Listening at` and `Booting worker`.
   - Sign in, open a work item and an attachment.

8. When all is well, remove what the old version left behind. See [Disk space](./operations.md#disk-space).

## If you changed files

`git pull` treats changes of your own to files of Beehive like this:

| Did the upgrade change the same file? | What happens                                             |
| ------------------------------------- | -------------------------------------------------------- |
| No                                    | Your change stays                                        |
| Yes                                   | `git pull` stops with `Aborting`, and nothing is updated |

The `.env` files and `docker-compose.override.yml` are not affected, as Git ignores them.

1. See what you changed, and save it outside of the folder:

   ```bash
   git status --short
   git diff > /root/my-changes.patch
   ```

2. Put your changes aside, and update:

   ```bash
   git stash
   git pull
   ```

3. Move what you still need to `.env` or `docker-compose.override.yml`, so that this does not happen again. `/root/my-changes.patch` shows what it was.

## If an upgrade fails

First save the messages. They help you and whoever helps you:

```bash
docker compose ps -a > /root/upgrade-status.txt
docker compose logs --no-color --tail 200 migrator api > /root/upgrade-logs.txt
```

### If the build fails

Nothing has happened to the data, and the old version keeps running. Often it is the memory or the internet access: see [Problems](./operations.md#problems-and-solutions), then repeat step 5.

To leave it at the old version for now, go back in the source code too, with the version you noted. Otherwise the next `docker compose up` uses the new Compose file:

```bash
git checkout 0123456789abcdef0123456789abcdef01234567
```

### If the migrator fails

`plane-migrator` is `Exited (1)`, and the API waits with `Waiting for database migrations to complete...`.

If it is `Up` instead and its log repeats `Database unavailable`, it has not failed: it waits for the database. See [Problems](./operations.md#the-migrator-waits-or-failed).

1. Read the end of `docker compose logs migrator`.
2. Do not try around in the database. [Go back](#go-back-to-the-version-before), and [report it](https://github.com/leoliu5550/beehive/issues/new/choose) without secrets.

## Go back to the version before

> [!WARNING]
> Going back in the source code alone is not enough: the old version does not fit the updated database. You need the backup from step 2. What was entered since then is lost.

1. Choose the backup from before the upgrade: `cat /var/backups/beehive/*/commit.txt` shows the versions.
2. Do the steps of [Restore on the same server](./backup-and-restore.md#restore-on-the-same-server). They go back in the source code and in the database. Uploaded files stay as they are, so skip step 7.

You can upgrade again later in the same way as above. If the failed version was never repaired, wait for a newer one.
