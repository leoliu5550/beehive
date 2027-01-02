# Operations

English | [繁體中文](./zh-TW/operations.md)

Commands run as root (`sudo -i`) in the folder of Beehive:

```bash
cd /opt/beehive
```

> [!WARNING]
> **These commands can delete all your data. Never run them:**
>
> | Command                                                   | Why                                                                                                                 |
> | --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
> | `docker compose down -v`                                  | `-v` deletes the volumes: the database and all uploaded files                                                       |
> | `docker volume prune -a`, `docker system prune --volumes` | They delete volumes that no container uses. After a `docker compose down` or a failed start, those can be Beehive's |
> | `docker volume rm beehive_...`                            | Deletes this volume at once                                                                                         |
>
> There is no undo. Only a [backup](./backup-and-restore.md) helps.

## Status and logs

```bash
docker compose ps -a
```

| Service                                                               | Container                | What it does                                             | Normal state |
| --------------------------------------------------------------------- | ------------------------ | -------------------------------------------------------- | ------------ |
| `proxy`                                                               | `proxy`                  | Receives all requests, HTTPS                             | `Up`         |
| `web`, `admin`, `space`                                               | same name                | The app, `/god-mode/`, public boards                     | `Up`         |
| `api`                                                                 | `api`                    | The server behind them                                   | `Up`         |
| `live`                                                                | `beehive-live`           | Writing pages together                                   | `Up`         |
| `worker`, `beat-worker`                                               | `bgworker`, `beatworker` | Emails, syncs and other jobs; the clock that starts them | `Up`         |
| `migrator`                                                            | `beehive-migrator`       | Updates the database at each start, then ends            | `Exited (0)` |
| `beehive-db`, `beehive-redis`, `beehive-mq`, `beehive-object-storage` | same name                | Database, cache, queue, uploaded files                   | `Up`         |

The commands use the names in the first column. The messages of a service, here the last 100 and then new ones (Ctrl+C ends it):

```bash
docker compose logs --tail 100 -f api
```

## Start, stop, restart

| What                                 | Command                      |
| ------------------------------------ | ---------------------------- |
| Restart one service                  | `docker compose restart api` |
| Stop everything. The data stays      | `docker compose stop`        |
| Start again, or use changed settings | `docker compose up -d`       |

When the server restarts, Beehive starts by itself with Docker, even if you had stopped it.

## Disk space

See what uses it:

```bash
df -h
docker system df
du -sh /var/backups/beehive
```

Every upgrade leaves old images and build cache behind. This removes them and touches no data:

```bash
docker image prune -f
docker builder prune -f --filter until=168h
```

The first deletes images without a name, the second build cache that was not used for 7 days. Both are for all of Docker on this machine, not only for Beehive. The next build may take longer.

Prebuilt images have names, so the first command keeps those of older versions. This removes the ones of Beehive that no container uses. Run it while Beehive runs:

```bash
docker image prune -a -f --filter label=org.opencontainers.image.source=https://github.com/leoliu5550/beehive
```

Also look at:

- **Old databases** from a restore. `beehive_old` can be deleted when you no longer need it, see [step 10 of the restore](./backup-and-restore.md#restore-on-the-same-server). This lists all databases and their size:

  ```bash
  docker compose exec -T beehive-db sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "SELECT datname, pg_size_pretty(pg_database_size(datname)) FROM pg_database"'
  ```

- **Logs** of the containers. `docker-compose.yml` limits them to 30 MB for each container, in 3 files of 10 MB; older messages are deleted. The limit only applies to containers created with it: those from a version before 2027-01-02 get it with the next [upgrade](./upgrade.md#upgrade), which replaces them. To keep more, set `logging` for a service in `docker-compose.override.yml`: see [Configure logging drivers](https://docs.docker.com/engine/logging/configure/) in the documentation of Docker.

## Certificates

If Beehive gets its own certificate, it renews it by itself. This shows until when it is valid:

```bash
echo | openssl s_client -connect beehive.example.com:443 -servername beehive.example.com 2>/dev/null | openssl x509 -noout -dates
```

If it does not get one, the reason is in `docker compose logs proxy`. Usually the domain name does not lead to the server, or port 80 or 443 cannot be reached from the internet. If your own proxy has the certificate, you renew it there.

## Problems and solutions

### "port is already allocated" or "address already in use"

Another program uses port 80 or 443. This shows which:

```bash
ss -ltnp 'sport = :80 or sport = :443'
```

Stop it, or give Beehive [other ports](./install.md#ports).

### The build stops with "Killed", exit code 137 or "heap out of memory"

There is too little memory. Building one part after the other needs less at a time:

```bash
for part in api web admin space live proxy; do docker compose build "$part" || break; done
docker compose build
```

Then go on where you were. For an [upgrade](./upgrade.md#upgrade) that is step 6, which first removes the old containers. Otherwise run `docker compose up -d`.

If this does not help, give the machine more memory or swap, or [switch to prebuilt images](./install.md#switch-from-building-to-prebuilt-images), which need no build.

### The prebuilt images cannot be downloaded

Nothing is built instead, and what runs keeps running.

- `not found` or `manifest unknown`: there are no images with the tag `BEEHIVE_IMAGE_TAG`. Only releases have images, `main` does not. Those of a new release are ready about an hour after it. See [Match the images to the source code](./install.md#match-the-images-to-the-source-code).
- `no such file or directory` with the name of a Compose file: `COMPOSE_FILE` in `.env` lists a file that does not exist. Without `docker-compose.prebuilt.yml`, the source code is from before 2027-01-01, and you can only [build it](./install.md#back-to-building-from-source).
- Otherwise it is usually the internet access of the server. It must reach `ghcr.io`.

### Changes in `docker-compose.override.yml` have no effect

With prebuilt images, the file must be in `COMPOSE_FILE`: see [Prebuilt images](./install.md#prebuilt-images).

### The page cannot be reached

1. `docker compose ps -a`: is `proxy` `Up`? If not, see `docker compose logs proxy`.
2. Does it answer on the server itself? Use your own port instead of 80:

   ```bash
   curl -I http://127.0.0.1:80
   ```

   Any answer that begins with `HTTP/` means that Beehive is reached. Then look at the domain name, the firewall or your own proxy.

3. The page opens but says that Beehive did not start up correctly: the API is not ready. See `docker compose logs --tail 50 api`. If it says `Waiting for database migrations to complete...`, look at the migrator.

### The migrator waits, or failed

See `docker compose logs migrator`:

- It repeats `Database unavailable, trying again`: it waits for the database and goes on by itself. This is normal for a while at the first start or after a crash. If it does not end, the reason is in the same message, and more in `docker compose logs beehive-db`. `password authentication failed` means that `POSTGRES_PASSWORD` was changed after the first start: set the old one again and run `docker compose up -d`.
- `beehive-migrator` is `Exited (1)` after an upgrade: see [If the migrator fails](./upgrade.md#if-the-migrator-fails).

### After signing in, the browser goes to a wrong address

`WEB_URL` in `.env` is wrong. It must be exactly what people type: with `https://` or `http://`, with the port if it is not 80 or 443, without a slash at the end. Then run `docker compose up -d`. Links in emails use this address too.

### Uploads fail

| What you see                       | What to do                                                                                                                                                                              |
| ---------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Only large files fail (status 413) | Raise `FILE_SIZE_LIMIT` in `.env` and run `docker compose up -d`. A proxy of your own has its own limit                                                                                 |
| All fail, and the page has HTTPS   | Your proxy must send `X-Forwarded-Proto`, or set `MINIO_ENDPOINT_SSL=1`. See [behind your own proxy](./install.md#https-behind-your-own-proxy)                                          |
| All fail                           | Your proxy must pass on the host name. Look at `docker compose ps beehive-object-storage` and `docker compose logs beehive-object-storage`, and whether the [disk](#disk-space) is full |

### Emails do not arrive

Run the test under [Mail](./install.md#mail). If it works, look at `docker compose logs worker`.

### The password of the platform admin is forgotten

1. If you no longer know the address, list the platform admins who can sign in at `/god-mode/`:

   ```bash
   docker compose exec -T beehive-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT u.email FROM instance_admins a JOIN users u ON u.id = a.user_id"'
   ```

2. Set a new password. It asks for it twice and shows nothing while you type:

   ```bash
   docker compose exec api python manage.py reset_password admin@example.com
   ```

   It worked if it says `User password updated successfully`. It refuses passwords that are easy to guess.

With Active Directory sign-in, this password only counts at `/god-mode/`. All other passwords are changed in the directory.

### Get help

Report it with the [form for installation and upgrade problems](https://github.com/leoliu5550/beehive/issues/new/choose). Everyone can read it.

> [!IMPORTANT]
> Never post the `.env` files or the output of `docker compose config`: both contain secrets. Remove host names, names and mail addresses from logs.
