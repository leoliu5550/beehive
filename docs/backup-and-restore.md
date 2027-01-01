# Back up and restore

English | [繁體中文](./zh-TW/backup-and-restore.md)

A backup has three parts, and you need all of them: the **database**, the **uploaded files** and the **settings** with `SECRET_KEY`. The script on this page saves them together.

Commands run as root (`sudo -i`), with Beehive in `/opt/beehive`. On a Mac, read [On a Mac](#on-a-mac) first. They are for the database and storage that come with Beehive, not for services of your own.

## Set up the backup

1. Create the script. Copy the whole block:

   ```bash
   cat > "${SCRIPT:-/usr/local/sbin/beehive-backup}" <<'EOF'
   #!/usr/bin/env bash
   # Backs up Beehive: the database, the uploaded files and the settings.
   set -euo pipefail
   umask 077

   APP_DIR=/opt/beehive
   BACKUP_DIR=/var/backups/beehive
   KEEP_DAYS=14
   if [ "$(uname)" = Darwin ]; then
     # On a Mac
     APP_DIR=$HOME/beehive
     BACKUP_DIR=$HOME/beehive-backups
     export COPYFILE_DISABLE=1
   fi

   cd "$APP_DIR"
   mkdir -p "$BACKUP_DIR"

   # One backup at a time. The lock names the process that holds it, so one left by a crash does not count
   lock="$BACKUP_DIR/.lock"
   if [ -L "$lock" ] && ! ps -p "$(readlink "$lock")" -o command= | grep -q beehive-backup; then rm -f "$lock"; fi
   ln -s "$$" "$lock" 2> /dev/null || { echo "Another backup is running." >&2; exit 1; }
   work=
   trap 'rm -rf "$work" "$lock"' EXIT

   # Left over if the machine went down during a backup
   rm -rf "$BACKUP_DIR"/.unfinished-*

   # The second keeps two backups in a row from getting the same name
   sleep 1
   name=$(date +%Y-%m-%d_%H%M%S)
   work="$BACKUP_DIR/.unfinished-$name"
   mkdir "$work"
   trap 'echo "BACKUP FAILED at line $LINENO. Older backups were kept." >&2' ERR

   # The version that belongs to this backup. Prebuilt images name theirs, also with the tag latest
   commit=$(docker container inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' api 2> /dev/null || true)
   [ -n "$commit" ] || commit=$(git -c safe.directory='*' rev-parse HEAD)
   echo "$commit" > "$work/commit.txt"

   # The settings, with SECRET_KEY and the passwords
   settings=(.env apps/*/.env)
   if [ -f docker-compose.override.yml ]; then settings+=(docker-compose.override.yml); fi
   tar czf "$work/settings.tar.gz" "${settings[@]}"

   # Older versions have other names
   db=beehive-db storage_service=beehive-object-storage
   if docker compose config --services | grep -x plane-db > /dev/null; then
     db=plane-db storage_service=plane-minio
   elif docker compose config --services | grep -x beehive-minio > /dev/null; then
     storage_service=beehive-minio
   fi

   # The database, then read the whole dump once to see that it is complete
   docker compose exec -T "$db" sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > "$work/database.dump"
   docker compose exec -T "$db" pg_restore -f /dev/null < "$work/database.dump"

   # The uploaded files, after the database, so that no file is missing that the database knows
   storage=$(docker compose ps -aq "$storage_service")
   [ -n "$storage" ] || { echo "The $storage_service container does not exist." >&2; false; }
   image=$(docker compose config --images "$db")
   docker run --rm --network none --volumes-from "$storage:ro" "$image" \
     tar czf - -C /export --exclude ./.minio.sys/tmp . > "$work/files.tar.gz"
   gzip -t "$work/files.tar.gz"

   checksum=sha256sum
   command -v sha256sum > /dev/null || checksum="shasum -a 256"
   (cd "$work" && $checksum commit.txt settings.tar.gz database.dump files.tar.gz > SHA256SUMS)
   mv "$work" "$BACKUP_DIR/$name"

   # Only reached when everything above worked
   find "$BACKUP_DIR" -mindepth 1 -maxdepth 1 -type d -name '20??-??-??_??????' \
     -mtime "+$KEEP_DAYS" -exec rm -rf {} +
   echo "Backup finished: $BACKUP_DIR/$name"
   EOF
   chmod 755 "${SCRIPT:-/usr/local/sbin/beehive-backup}"
   ```

   `APP_DIR` is the folder of Beehive, `BACKUP_DIR` where the backups go, and `KEEP_DAYS` how many days they are kept. Change them in the script if needed.

2. Make a backup:

   ```bash
   beehive-backup
   ```

   It worked if the last line is `Backup finished:` with a folder, for example `/var/backups/beehive/2026-12-25_023000`.

| File in the folder | Contents                                           |
| ------------------ | -------------------------------------------------- |
| `database.dump`    | The database                                       |
| `files.tar.gz`     | The uploaded files                                 |
| `settings.tar.gz`  | The `.env` files and `docker-compose.override.yml` |
| `commit.txt`       | The version of Beehive that the backup belongs to  |
| `SHA256SUMS`       | Checksums, to notice damage                        |

> [!WARNING]
> The backup contains passwords and all your data. Only root can read the folder. Keep it that way on every copy.

Certificates or other files outside of `/opt/beehive` that you mount with `docker-compose.override.yml` are not in it. Copy them yourself.

### While people work, or stopped?

| Beehive is       | What you get                                                                                                                                                                                                                                     |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Running (normal) | The database is saved as it was at one moment. The files follow after it, so there can be a few more than the database knows, which does no harm. If a file is deleted for good just then, the backup can fail; it says so, and you run it again |
| Closed to people | Database and files match exactly                                                                                                                                                                                                                 |

For the exact kind, close Beehive to people during the backup. The containers must exist, and the database must run:

```bash
cd /opt/beehive
docker compose stop proxy live api worker beat-worker
beehive-backup
docker compose up -d
```

## Every day, by itself

1. Create the job. It runs every night at 02:30:

   ```bash
   cat > /etc/cron.d/beehive-backup <<'EOF'
   PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
   30 2 * * * root /usr/local/sbin/beehive-backup >> /var/log/beehive-backup.log 2>&1
   EOF
   ```

2. Look at the result the next day, and from time to time:

   ```bash
   tail -n 5 /var/log/beehive-backup.log
   ls -l /var/backups/beehive
   ```

Backups older than `KEEP_DAYS` are deleted only after a new one has worked. If a backup fails, the log says `BACKUP FAILED`, the unfinished one is removed, and all older ones stay.

> [!IMPORTANT]
> Nobody is told when a backup fails. Put the log, or the age of the newest folder, into your monitoring.

## Copy it to another machine

A backup on the same disk does not help when the disk breaks. For example with `rsync` over SSH:

```bash
rsync -a --exclude '.*' /var/backups/beehive/ backup@backup.example.com:beehive/
```

There, this checks that the copy is complete. Every line must end with `OK`:

```bash
cd beehive/2026-12-25_023000
sha256sum -c SHA256SUMS
```

The script already reads the whole database dump once. The real proof is a restore: try it now and then on [another machine](#move-to-another-server-or-restore-on-a-new-one).

## Restore on the same server

Everything that was entered after the backup will be missing. Nobody can work in the meantime.

> [!WARNING]
> Do not restore with `pg_restore --clean` into the database in use, as older instructions said. If the backup is older than the last upgrade, tables of the newer version stay, some data is not put back, and the next upgrade fails with `already exists`. The steps below restore into a new database and keep the old one until you have checked the result.

1. Choose the backup and check it. Use the same terminal for all steps, as they need `BACKUP`:

   ```bash
   BACKUP=/var/backups/beehive/2026-12-25_023000
   (cd "$BACKUP" && sha256sum -c SHA256SUMS)
   ```

   With prebuilt images, also note down the version that runs now. You need it to [undo the restore](#undo-the-restore):

   ```bash
   docker inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' api
   ```

2. Remove all containers, so that nothing uses the database. The data stays, as long as you never add `-v`:

   ```bash
   cd /opt/beehive
   docker compose down --remove-orphans
   ```

   `docker compose stop` is not enough here: a database container of another version could start again and destroy the data.

3. Go to the version of the backup. Skip this if it is the one you run:

   ```bash
   git checkout "$(cat "$BACKUP/commit.txt")"
   ```

   Git then speaks of a "detached HEAD". That is right here. If it stops because of local changes, see [Upgrade](./upgrade.md#if-you-changed-files). If it does not know the version, run `git fetch` and repeat it.

   **With prebuilt images**, do not skip this step. After `git checkout`, set the image tag to the same version, and download the images now. The backup notes a commit and not the name of the release, but each release also has a tag for its commit:

   ```bash
   tag=sha-$(git rev-parse HEAD | cut -c 1-7)
   (umask 077; { grep -v '^BEEHIVE_IMAGE_TAG=' .env; echo "BEEHIVE_IMAGE_TAG=$tag"; } > .env.new) &&
     cat .env.new > .env && rm .env.new
   docker compose pull
   ```

   Is there no image, or no `docker-compose.prebuilt.yml` in that version? Then delete `COMPOSE_FILE` in `.env`, and go on as with a build from source.

   > [!IMPORTANT]
   > Is the backup of a version from before 2026-12-26? Then the names in the settings and in the commands below are different. Do what [Back to a version before 2026-12-26](./upgrade.md#back-to-a-version-before-2026-12-26) says before you go on.

4. Start only the database, and wait until it answers `accepting connections`:

   ```bash
   docker compose up -d beehive-db
   until docker compose exec -T beehive-db sh -c 'pg_isready -h 127.0.0.1 -U "$POSTGRES_USER" -d postgres'; do sleep 2; done
   ```

5. Restore into a new database, `beehive_new`:

   ```bash
   docker compose exec -T beehive-db sh -c 'dropdb -U "$POSTGRES_USER" --if-exists beehive_new'
   docker compose exec -T beehive-db sh -c 'createdb -U "$POSTGRES_USER" -T template0 beehive_new'
   docker compose exec -T beehive-db sh -c 'pg_restore -U "$POSTGRES_USER" -d beehive_new --exit-on-error' < "$BACKUP/database.dump" \
     && echo "Restore finished" \
     || { echo "RESTORE FAILED"; docker compose exec -T beehive-db sh -c 'dropdb -U "$POSTGRES_USER" beehive_new'; }
   ```

   > [!IMPORTANT]
   > Go on only if it says `Restore finished`. After `RESTORE FAILED`, nothing has changed yet: your database is as it was.

6. Swap the two. The database so far is kept as `beehive_old`:

   ```bash
   docker compose exec -T beehive-db sh -c 'psql -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 -1 -c "ALTER DATABASE \"$POSTGRES_DB\" RENAME TO beehive_old" -c "ALTER DATABASE beehive_new RENAME TO \"$POSTGRES_DB\""'
   ```

   It worked if it says `ALTER DATABASE` twice. If not, neither was renamed:
   - `"beehive_new" does not exist`: the restore failed. Repeat step 5.
   - `is being accessed by other users`: something still runs. Repeat step 2, then step 4.
   - `"beehive_old" already exists`: it is from an earlier restore. If you no longer need it, delete it as in step 10, and repeat this step.

7. Only if uploaded files are missing: put them back. Files that are newer than the backup stay.

   ```bash
   docker compose create beehive-object-storage
   docker run --rm -i --network none --volumes-from "$(docker compose ps -aq beehive-object-storage)" "$(docker compose config --images beehive-db)" tar xzf - -C /export < "$BACKUP/files.tar.gz" && echo "Files restored"
   ```

   It worked if it says `Files restored`.

8. Start everything. With prebuilt images:

   ```bash
   docker compose up -d
   ```

   If you build from source:

   ```bash
   docker compose up --build -d
   ```

9. Check: `docker compose ps -a` shows `beehive-migrator` as `Exited (0)` and the others as `Up`. Sign in, open a work item and an attachment. If a project syncs with GitLab, look at it too: the sync after going back to older data has not been tested.

10. When you are sure, and not before, delete the old database:

    ```bash
    docker compose exec -T beehive-db sh -c 'dropdb -U "$POSTGRES_USER" beehive_old'
    ```

### Undo the restore

As long as `beehive_old` exists, you can take it back. The restored database is then called `beehive_new`. If you went to another version for the restore, `git switch main` goes back to the newest one you had. With prebuilt images, write `git checkout` with the version you noted in step 1 instead, and then run the commands for prebuilt images from step 3 again before you go on with `./setup.sh`. If you deleted `COMPOSE_FILE` for the restore, add it again:

```bash
cd /opt/beehive
docker compose down --remove-orphans
git switch main
./setup.sh
docker compose up -d beehive-db
until docker compose exec -T beehive-db sh -c 'pg_isready -h 127.0.0.1 -U "$POSTGRES_USER" -d postgres'; do sleep 2; done
docker compose exec -T beehive-db sh -c 'psql -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 -1 -c "ALTER DATABASE \"$POSTGRES_DB\" RENAME TO beehive_new" -c "ALTER DATABASE beehive_old RENAME TO \"$POSTGRES_DB\""'
```

Then start everything: with `docker compose up -d` for prebuilt images, or with `docker compose up --build -d` if you build from source.

## On a Mac

A small installation can also run on a Mac with Docker Desktop. The script and the steps of this page work there too. These things differ:

| On Linux                         | On a Mac                                                                           |
| -------------------------------- | ---------------------------------------------------------------------------------- |
| `/opt/beehive`                   | `~/beehive`, in your home folder                                                   |
| `/var/backups/beehive`           | `~/beehive-backups`                                                                |
| `/usr/local/sbin/beehive-backup` | `~/bin/beehive-backup`                                                             |
| Commands run as root (`sudo -i`) | Commands run with your own account, the one that runs Docker Desktop. Never `sudo` |
| `cron`                           | `launchd`                                                                          |
| `sha256sum -c`                   | `shasum -a 256 -c`, as older versions of macOS do not have `sha256sum`             |

> [!IMPORTANT]
> Docker Desktop must be running, also for the daily backup. In its settings, let it start when you sign in. Do not put Beehive or the backups into Documents, Desktop or Downloads: macOS can refuse background jobs access to them.

### Set up the backup on a Mac

1. Before you copy the block that creates the script, say where it goes. Use the same terminal for both:

   ```bash
   mkdir -p ~/bin
   SCRIPT=~/bin/beehive-backup
   ```

2. Now do step 1 of [Set up the backup](#set-up-the-backup). The script chooses the folders for a Mac by itself.

3. Make a backup:

   ```bash
   ~/bin/beehive-backup
   ```

### Every day on a Mac

1. Create the job. It runs every day at 12:30. If the Mac sleeps then, it runs when it wakes up. If it is switched off, or nobody is signed in, that day is left out:

   ```bash
   mkdir -p ~/Library/LaunchAgents ~/Library/Logs
   cat > ~/Library/LaunchAgents/beehive-backup.plist <<EOF
   <?xml version="1.0" encoding="UTF-8"?>
   <!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
   <plist version="1.0">
   <dict>
     <key>Label</key><string>beehive-backup</string>
     <key>ProgramArguments</key><array><string>/bin/bash</string><string>$HOME/bin/beehive-backup</string></array>
     <key>EnvironmentVariables</key><dict><key>PATH</key><string>/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin</string></dict>
     <key>StartCalendarInterval</key><dict><key>Hour</key><integer>12</integer><key>Minute</key><integer>30</integer></dict>
     <key>StandardOutPath</key><string>$HOME/Library/Logs/beehive-backup.log</string>
     <key>StandardErrorPath</key><string>$HOME/Library/Logs/beehive-backup.log</string>
   </dict>
   </plist>
   EOF
   launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/beehive-backup.plist
   ```

2. Try it at once, and look at the log:

   ```bash
   launchctl kickstart gui/$(id -u)/beehive-backup
   sleep 30
   tail -n 5 ~/Library/Logs/beehive-backup.log
   ```

   It worked if the last line is `Backup finished:`. If it is not there yet, run the last command again.

This removes the job:

```bash
launchctl bootout gui/$(id -u)/beehive-backup
rm ~/Library/LaunchAgents/beehive-backup.plist
```

### Restore on a Mac

Begin like this, with your own backup. With prebuilt images, first note down the version, as in step 1 of [Restore on the same server](#restore-on-the-same-server). Then go on with step 3 there; all further commands are the same:

```bash
BACKUP=~/beehive-backups/2026-12-25_023000
(cd "$BACKUP" && shasum -a 256 -c SHA256SUMS)
cd ~/beehive
docker compose down --remove-orphans
```

## Move to another server, or restore on a new one

1. On the old server, if it still runs: close Beehive, make the last backup, and leave it stopped. Otherwise people work in the old one, and both send emails and sync with GitLab:

   ```bash
   cd /opt/beehive
   docker compose stop proxy live api worker beat-worker
   beehive-backup
   docker compose down
   ```

   `docker compose down` removes the containers and keeps the data. After a mere `stop`, Beehive would start again when the server restarts.

2. Prepare the new server as in [Before you start](./install.md#before-you-start), and copy the folder of the backup to it.

3. On the new server, get the source code in the version of the backup, and its settings:

   ```bash
   BACKUP=/var/backups/beehive/2026-12-25_023000
   (cd "$BACKUP" && sha256sum -c SHA256SUMS)
   cd /opt
   git clone https://github.com/leoliu5550/beehive.git
   cd /opt/beehive
   git checkout "$(cat "$BACKUP/commit.txt")"
   tar xzf "$BACKUP/settings.tar.gz"
   chmod 600 .env apps/*/.env
   ./setup.sh
   ```

   > [!WARNING]
   > Unpack the settings before you run `setup.sh` or start anything. Otherwise `setup.sh` generates a new `SECRET_KEY` and new passwords.

   **With prebuilt images**, the settings from the backup turn them on here too. Run the commands for them from step 3 of [Restore on the same server](#restore-on-the-same-server). If there is no image, delete `COMPOSE_FILE` in `.env` and build from source.

4. Does the address change? Then change `WEB_URL` and `SITE_ADDRESS` in `.env`. See [Address and HTTPS](./install.md#address-and-https).

5. Do steps 4 to 10 of [Restore on the same server](#restore-on-the-same-server), with step 7. `beehive_old` is empty here. For a backup of a version from before 2026-12-26, the commands need [the old names](./upgrade.md#back-to-a-version-before-2026-12-26).

6. Let the domain name lead to the new server. To update to the newest version later, see [Upgrade](./upgrade.md).

Keep the old server switched off, but do not delete it until you have worked with the new one for some days.
