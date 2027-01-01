# Upgrade Beehive

English | [繁體中文](./zh-TW/upgrade.md)

Commands run as root (`sudo -i`), with Beehive in `/opt/beehive`. You need the [backup script](./backup-and-restore.md#set-up-the-backup).

## What to expect

- During the download or the build, the old version keeps running. After it, you remove the old containers and start the new ones, which update the database. People cannot work from then until the API is ready. The data is in volumes and stays.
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

   With [prebuilt images](./install.md#prebuilt-images), also note `BEEHIVE_IMAGE_TAG` from `.env`. Is it `latest`, or not set? Then the source code can have another version. Note down instead what this shows:

   ```bash
   docker inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' api
   ```

2. Make a backup, **before** step 3, as it also notes the version. Go on only if it says `Backup finished:`.

   ```bash
   beehive-backup
   ```

3. Get the new version.

   **If you build from source.** `git switch main` matters only if you were on another version before:

   ```bash
   git switch main
   git pull
   ```

   **If you use prebuilt images**, choose a release. The second command lists the finished ones, the newest first:

   ```bash
   git fetch --tags
   git tag --sort=-version:refname | grep -Ex 'v[0-9]+(\.[0-9]+){2}'
   ```

   Check that it is not older than the version you noted. This must print nothing:

   ```bash
   git log --oneline v1.0.0..0123456789abcdef0123456789abcdef01234567
   ```

   If it lists commits, the release lacks something that you already run: wait for a newer one. If it shows nothing, go to it:

   ```bash
   git checkout v1.0.0
   ```

   Then set the same version in `.env`, here `BEEHIVE_IMAGE_TAG=v1.0.0`.

   Git stops with `Your local changes ... would be overwritten`? See [If you changed files](#if-you-changed-files).

4. Add new settings. What you have set stays:

   ```bash
   ./setup.sh
   ```

   If it says that every user of this machine can read the `.env` files, run the `chmod` command that it shows.

   Is your version from before 2026-12-26? Then read [From a version before 2026-12-26](#from-a-version-before-2026-12-26) now.

5. Download or build the new images. Beehive keeps running meanwhile.

   **If you use prebuilt images:**

   ```bash
   docker compose pull
   ```

   **If you build from source**, also possible with the [published cache](./install.md#build-from-source-with-the-published-cache):

   ```bash
   docker compose build
   ```

   Go on only if it worked. Otherwise see [If the download or the build fails](#if-the-download-or-the-build-fails).

6. Remove the old containers, then start the new ones. The data stays:

   ```bash
   docker compose down --remove-orphans &&
     docker compose up -d
   ```

   > [!WARNING]
   > Do not leave out `docker compose down --remove-orphans`, and never add `-v`. Without it, an old database container can keep running next to the new one, on the same files, and destroy the database. `-v` deletes all data.

7. Watch the database being updated. The command ends by itself when the migrator is done:

   ```bash
   docker compose logs -f migrator
   ```

8. Check:

   ```bash
   docker compose ps -a
   docker compose logs --tail 20 api
   ```

   - `beehive-migrator` must be `Exited (0)`, all others `Up`.
   - The log of the API ends with `Listening at` and `Booting worker`.
   - Sign in, open a work item and an attachment.

9. When all is well, remove what the old version left behind. See [Disk space](./operations.md#disk-space).

## From a version before 2026-12-26

Since 2026-12-26, the names in Docker begin with `beehive-` instead of `plane-`: `plane-db` is now `beehive-db`, and so on. The volumes with your data keep their names. This matters once, when you upgrade from an older version. Versions of 2026-12-26 itself can have either names: if `docker ps -a` shows a container `plane-db` before step 6, this section is for you.

- **Settings:** `./setup.sh` changes the host names in the `.env` files. The user names, passwords and names of the database and the queue stay as they are, also if they are `plane`. Only if you removed `POSTGRES_DB` or another of these settings from `.env`, add it with the value `plane`, as the default is now `beehive`.
- **Your own files:** before step 5, change the old names in `docker-compose.override.yml`, if you have one, and in scripts and monitoring of your own.
- **Step 6** is what removes the old containers with the old names. Do not start the new version in any other way.
- **Waiting jobs are lost:** the queue starts empty. Emails and other jobs that still wait at that moment are not done.
- **Backup:** the installed script looks for the old names and fails from now on. After step 8, install the new one with step 1 of [Set up the backup](./backup-and-restore.md#set-up-the-backup), change `APP_DIR`, `BACKUP_DIR` and `KEEP_DAYS` again if you had, and make a backup.

### Back to a version before 2026-12-26

This is for [going back](#go-back-to-the-version-before), for [restoring](./backup-and-restore.md#restore-on-the-same-server) a backup of such a version, and for leaving Beehive at the old version after a failed build. These versions have no prebuilt images: [build them from source](./install.md#back-to-building-from-source). It applies if `grep plane-db docker-compose.yml` finds something after `git checkout`.

1. Right after `git checkout`, and before you start anything, give the settings the old names again. Change `docker-compose.override.yml` back, too:

   ```bash
   cd /opt/beehive
   sed -i.old -E \
     -e '/^(POSTGRES_HOST|REDIS_HOST|RABBITMQ_HOST|AWS_S3_ENDPOINT_URL|DATABASE_URL|REDIS_URL|AMQP_URL)=/ s~([=/@].?)beehive-(db|redis|mq|minio)([^a-z0-9.-]|$)~\1plane-\2\3~' \
     -e '/^AWS_S3_ENDPOINT_URL=/ s~([=/@].?)beehive-object-storage([^a-z0-9.-]|$)~\1plane-minio\2~' \
     .env apps/api/.env apps/live/.env
   rm .env.old apps/api/.env.old apps/live/.env.old
   ```

   On a [new server](./backup-and-restore.md#move-to-another-server-or-restore-on-a-new-one), leave this out: the settings from the backup have the old names already.

2. In the commands for restoring, write `plane-db` instead of `beehive-db`, and `plane-minio` instead of `beehive-object-storage`.

The new backup script works with the old names, too. When you go to a newer version again, or have put `.env` files of an old backup into a newer version, run `./setup.sh` before you start it: it changes the names.

## If you changed files

`git pull` and `git checkout` treat changes of your own to files of Beehive like this:

| Did the upgrade change the same file? | What happens                                      |
| ------------------------------------- | ------------------------------------------------- |
| No                                    | Your change stays                                 |
| Yes                                   | Git stops with `Aborting`, and nothing is updated |

The `.env` files and `docker-compose.override.yml` are not affected, as Git ignores them.

1. See what you changed, and save it outside of the folder:

   ```bash
   git status --short
   git diff > /root/my-changes.patch
   ```

2. Put your changes aside, then repeat step 3 of the upgrade:

   ```bash
   git stash
   ```

3. Move what you still need to `.env` or `docker-compose.override.yml`, so that this does not happen again. `/root/my-changes.patch` shows what it was.

## If an upgrade fails

First save the messages. They help you and whoever helps you:

```bash
docker compose ps -a > /root/upgrade-status.txt
docker compose logs --no-color --tail 200 migrator api > /root/upgrade-logs.txt
```

### If the download or the build fails

Nothing has happened to the data, and the old version keeps running. Often it is the internet access, the image tag, or the memory for a build: see [Problems](./operations.md#problems-and-solutions), then repeat step 5.

To leave it at the old version for now, go back in the source code too, with the version you noted. Otherwise the next `docker compose up` uses the new Compose file. If that version is from before 2026-12-26, the [names in the settings](#back-to-a-version-before-2026-12-26) must go back, too:

```bash
git checkout 0123456789abcdef0123456789abcdef01234567
```

With prebuilt images, also set `BEEHIVE_IMAGE_TAG` in `.env` back to the value you noted. If you were just switching to them, delete `COMPOSE_FILE` in `.env` instead.

### If the migrator fails

`beehive-migrator` is `Exited (1)`, and the API waits with `Waiting for database migrations to complete...`.

If it is `Up` instead and its log repeats `Database unavailable`, it has not failed: it waits for the database. See [Problems](./operations.md#the-migrator-waits-or-failed).

1. Read the end of `docker compose logs migrator`.
2. Do not try around in the database. [Go back](#go-back-to-the-version-before), and [report it](https://github.com/leoliu5550/beehive/issues/new/choose) without secrets.

## Go back to the version before

> [!WARNING]
> Going back in the source code or the image tag alone is not enough: the old version does not fit the updated database. You need the backup from step 2. What was entered since then is lost.

1. Choose the backup from before the upgrade: `cat /var/backups/beehive/*/commit.txt` shows the versions.
2. Do the steps of [Restore on the same server](./backup-and-restore.md#restore-on-the-same-server). They remove the containers of the new version, and go back in the source code, the images and the database. Uploaded files stay as they are, so skip step 7. Is that version from before 2026-12-26? Then see [these two changes](#back-to-a-version-before-2026-12-26) first.

You can upgrade again later in the same way as above. If the failed version was never repaired, wait for a newer one.
