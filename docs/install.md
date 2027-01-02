# Install Beehive on a server

English | [繁體中文](./zh-TW/install.md)

Beehive runs from [prebuilt images](#prebuilt-images), which Docker only has to download, or Docker builds it from the source code on your server. Both need the source code, as the Compose files are in it.

> [!TIP]
> Running Beehive alone on your own computer? Follow [Run Beehive on a personal computer](./personal-computer.md) instead — it walks through the whole setup without a domain, HTTPS, or `sudo`.

Next pages: [Back up and restore](./backup-and-restore.md) · [Upgrade](./upgrade.md) · [Operations](./operations.md)

## Before you start

| You need                                                                                                     | Notes                                            |
| ------------------------------------------------------------------------------------------------------------ | ------------------------------------------------ |
| A Linux server with [Docker Engine](https://docs.docker.com/engine/install/) and its Compose plugin, and Git | Node.js is not needed                            |
| 4–8 GB of memory for prebuilt images, 8–12 GB to build from source                                           | With 8 GB, a build may fail without swap         |
| Internet access during every installation and upgrade                                                        | For the images, or for the packages of the build |
| Two free ports, normally 80 and 443                                                                          | [Other ports](#ports) are possible               |
| Room for the images, the uploaded files and the [backups](./backup-and-restore.md)                           | `docker system df` shows what Docker uses        |

Decide these things first:

1. **The address** that people type, for example `https://beehive.example.com`. It must lead to the server.
2. **HTTPS**: Beehive gets a certificate by itself, or [your own proxy](#https-behind-your-own-proxy) in front does it.
3. **The folder**. This guide uses `/opt/beehive`.

> [!WARNING]
> Do not rename the folder later. Docker names the volumes with your data after it (`beehive_pgdata` for a folder `beehive`). Under another name, Beehive starts empty. The data is still in the old volumes, and is back when the folder has its old name.

Only one Beehive can run on a machine, as its containers have fixed names.

## Where your data is

| Place                                          | What is in it                                                                          | Back up?                            |
| ---------------------------------------------- | -------------------------------------------------------------------------------------- | ----------------------------------- |
| Volume `pgdata`                                | The database: everything except uploaded files                                         | **Yes**                             |
| Volume `uploads`                               | Uploaded files and pictures                                                            | **Yes**                             |
| `.env`, `apps/*/.env`                          | Settings and secrets, such as `SECRET_KEY`                                             | **Yes**                             |
| `docker-compose.override.yml`, if you made one | Your additions to the Compose file                                                     | **Yes**                             |
| Volume `redisdata`                             | Cache                                                                                  | No                                  |
| Volume `rabbitmq_data`                         | Jobs that wait, such as emails to be sent. They survive when the container is replaced | No                                  |
| Volumes `proxy_data`, `proxy_config`           | HTTPS certificates and state of the proxy                                              | No, the proxy gets new certificates |

> [!IMPORTANT]
> `apps/api/.env` holds `SECRET_KEY`. Without it, the mail password, the keys of sign-in providers, the GitLab tokens and other secrets in the database cannot be read any more. You would have to enter all of them again. The [backup](./backup-and-restore.md) includes this file.

## Install

The commands in these pages run as root. Start with `sudo -i`.

1. Get the source code:

   ```bash
   cd /opt
   git clone https://github.com/leoliu5550/beehive.git
   cd /opt/beehive
   ```

   **With prebuilt images**, go to the newest release. The first command lists the finished ones, the newest first. If there is none, build from source:

   ```bash
   git tag --sort=-version:refname | grep -Ex 'v[0-9]+(\.[0-9]+){2}'
   git checkout v1.0.0
   ```

   Git then speaks of a "detached HEAD". That is right here. To build from source, stay on `main`.

   In both cases, create the settings:

   ```bash
   ./setup.sh
   ```

   `setup.sh` creates the `.env` files, which only root can then read, and generates the secrets. You can run it again at any time: it keeps what exists and adds only what is missing.

   It worked if it says `Environment setup completed successfully!`.

2. Set the address in `/opt/beehive/.env`. For a server that is reached directly and gets its own certificate:

   ```bash
   WEB_URL="https://beehive.example.com"
   SITE_ADDRESS=beehive.example.com
   CERT_EMAIL="email admin@example.com"
   ```

   The word `email` in `CERT_EMAIL` has to be there. For other cases see [Address and HTTPS](#address-and-https).

3. Check the settings. The command prints nothing if the files can be read:

   ```bash
   docker compose config --quiet
   ```

4. Start Beehive.

   **With prebuilt images**, turn them on in `/opt/beehive/.env`, with the release from step 1:

   ```bash
   COMPOSE_FILE=docker-compose.yml:docker-compose.prebuilt.yml
   BEEHIVE_IMAGE_TAG=v1.0.0
   ```

   Then download and start:

   ```bash
   docker compose pull
   docker compose up -d
   ```

   **To build from source**, which takes a while the first time:

   ```bash
   docker compose up --build -d
   ```

   The first build is faster with the [published build cache](#build-from-source-with-the-published-cache).

5. See whether it worked:

   ```bash
   docker compose ps -a
   docker compose logs --tail 20 migrator
   docker compose logs --tail 20 api
   ```

   - `beehive-migrator` must be `Exited (0)`. It sets up the database and then ends.
   - All others must be `Up`.
   - The API is ready when its log says `Listening at`.

   Something else? See [Problems](./operations.md#problems-and-solutions).

## Create the first platform admin

> [!WARNING]
> Do this at once. Until it is done, whoever opens the page first becomes the platform admin of this server.

1. Open `https://beehive.example.com/god-mode/` and create the platform admin. This page is for settings of the whole server.
2. Open `https://beehive.example.com` and sign in with the same account.
3. Create the first workspace. Whoever creates it is a platform admin there too.
4. Can people from the internet reach the server? At `/god-mode/` under **Authentication**, turn off **Allow anyone to sign up even without an invite**.

Then let people in:

- **Without Active Directory:** invite them by mail address and choose their roles. See [Getting started](./getting-started.md) and [Roles and permissions](./roles-and-permissions.md). Set up [mail](#mail) first. Without mail, copy the link of each invitation from the list of pending invites and send it yourself.
- **With Active Directory:** see [Active Directory](./active-directory.md). First set up the sign-in, then choose the groups. Look at the preview before you turn the groups on: whoever is in none of the chosen groups loses access.

Now set up the [daily backup](./backup-and-restore.md#every-day-by-itself).

## Address and HTTPS

All of this is in `/opt/beehive/.env`. After a change, run:

```bash
cd /opt/beehive
docker compose up -d
```

`docker compose restart` is not enough: it does not read the changed settings.

### HTTPS with a certificate of its own

As in step 2 above. Beehive gets the certificate from Let's Encrypt and renews it. For this:

- the domain name must lead to the server,
- ports 80 and 443 must be reachable from the internet, and `LISTEN_HTTP_PORT` and `LISTEN_HTTPS_PORT` must stay 80 and 443.

A server that the internet cannot reach needs another way: use your own proxy with a certificate of your company.

### HTTPS behind your own proxy

Your proxy has the certificate, and passes requests on to Beehive over HTTP.

1. In `.env`, set the public address, and ports that only this machine can reach:

   ```bash
   WEB_URL="https://beehive.example.com"
   SITE_ADDRESS=:80
   LISTEN_HTTP_PORT=127.0.0.1:8080
   LISTEN_HTTPS_PORT=127.0.0.1:8443
   ```

   If the proxy is on another machine, use `8080` and `8443` without the address, and let only the proxy reach them.

2. Set up the proxy. It must pass on the host name and the protocol, allow WebSockets (for writing pages together), and accept uploads. For nginx:

   ```nginx
   server {
       listen 443 ssl;
       server_name beehive.example.com;

       ssl_certificate     /etc/ssl/beehive/fullchain.pem;
       ssl_certificate_key /etc/ssl/beehive/privkey.pem;

       # At least FILE_SIZE_LIMIT
       client_max_body_size 10m;

       location / {
           proxy_pass http://127.0.0.1:8080;
           proxy_http_version 1.1;
           proxy_set_header Host $host;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
           proxy_set_header X-Forwarded-Proto $scheme;
           proxy_set_header Upgrade $http_upgrade;
           proxy_set_header Connection "upgrade";
           proxy_read_timeout 3600s;
       }
   }
   ```

3. If your proxy cannot send `X-Forwarded-Proto`, also set `MINIO_ENDPOINT_SSL=1` in `.env`. Otherwise the links to uploaded files begin with `http://`.
4. So that limits for sign-in count each person and not the proxy, set `NUM_PROXIES=2` in `apps/api/.env`, and `TRUSTED_PROXIES` in `.env` to the address range your proxy comes from. For a proxy on the same machine this is the range of the Docker network:

   ```bash
   docker network inspect beehive_default -f '{{range .IPAM.Config}}{{.Subnet}} {{end}}'
   ```

### Only HTTP, for a test

Leave `SITE_ADDRESS=:80`, and set `WEB_URL` to what you type in the browser, for example `http://192.0.2.10`. Passwords then travel unencrypted.

### Ports

`LISTEN_HTTP_PORT` and `LISTEN_HTTPS_PORT` are the ports on the server. If the one people use is not 80 or 443, it belongs into the address too: `WEB_URL="http://192.0.2.10:8080"`.

## Mail

Set it up in the app: `/god-mode/`, **Email**. Use **Send test email** there, then **Save changes**. The same test on the server, with the saved settings:

```bash
docker compose exec api python manage.py test_email admin@example.com
```

It says `Email successfully sent`, or why not. If no sender is set, emails come from the user name of the mail server if that is an address, otherwise from `no-reply@` your domain.

## Prebuilt images

There are images for every release, called `ghcr.io/leoliu5550/beehive-*`. Whoever wants the newest state of `main` builds from source. Two settings in `/opt/beehive/.env` are for them:

| Setting             | What it does                                                                                                                                                      |
| ------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `COMPOSE_FILE`      | `docker-compose.yml:docker-compose.prebuilt.yml` turns prebuilt images on, for every `docker compose` command. Without this setting, Beehive is built from source |
| `BEEHIVE_IMAGE_TAG` | The release, such as `v1.0.0`. The default, `latest`, is the newest finished one                                                                                  |

Then `docker compose pull` and `docker compose up -d` are enough, and `--build` is never needed. If a download fails, the command stops with an error and builds nothing.

> [!IMPORTANT]
> Once `COMPOSE_FILE` is set, Docker Compose no longer reads `docker-compose.override.yml` by itself. If you have this file, or create it later, add it at the end. Otherwise your additions have no effect:
>
> ```bash
> COMPOSE_FILE=docker-compose.yml:docker-compose.prebuilt.yml:docker-compose.override.yml
> ```
>
> List it only if it exists. Otherwise every `docker compose` command stops with an error.

### Match the images to the source code

The Compose files come from the source code, so it must have the same version as the images. On a server, do not use `latest`, which moves on with the next release. Whenever you go to another release, change both: `git checkout v1.0.0`, and in `.env`

```bash
BEEHIVE_IMAGE_TAG=v1.0.0
```

If `docker compose pull` does not find the tag, this version has no images: choose a release, or [build from source](#back-to-building-from-source).

### Switch from building to prebuilt images

Your data stays. Do an [upgrade](./upgrade.md#upgrade), with its backup, and follow what it says for prebuilt images. If there is no release yet that is new enough, keep building from source until there is. Before step 5, set `COMPOSE_FILE` as above.

> [!WARNING]
> A server built from `main` can be newer than the newest release. Older images do not fit its database. So do not simply turn on `latest`: step 3 of the upgrade checks this.

### Back to building from source

Your data stays here too. Make a [backup](./backup-and-restore.md#set-up-the-backup) first. Unless you restore an older backup, the source code must have the version of the images, or a newer one.

1. Delete the line `COMPOSE_FILE` in `.env`. Docker Compose then reads `docker-compose.override.yml` by itself again. `BEEHIVE_IMAGE_TAG` no longer has an effect.
2. Build and start:

   ```bash
   docker compose up --build -d
   ```

### Build from source with the published cache

This downloads finished parts of the build where it can. On ARM64, write `BEEHIVE_CACHE_ARCH=arm64` before the first command:

```bash
docker compose -f docker-compose.yml -f docker-compose.cache.yml build
docker compose up -d
```

`-f` also turns off `docker-compose.override.yml`. This does not matter here, as the second command reads it again. Only if your file changes the build itself, add `-f docker-compose.override.yml` to the first.

### If you change the code

Build from source. Or [publish a release](./README.md#publish-a-release) of your fork on GitHub, and set `BEEHIVE_IMAGE_REGISTRY=ghcr.io/your-name` in `.env`, in lower case.

## More settings

In `/opt/beehive/.env`. Run `docker compose up -d` after a change.

| Setting                                  | What it does                                                                                                                                                                                  |
| ---------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `FILE_SIZE_LIMIT`                        | The largest upload, in bytes. The default is 5242880 (5 MB)                                                                                                                                   |
| `POSTGRES_PASSWORD`, `RABBITMQ_PASSWORD` | Optional, and **only before the first start**: the services keep the first password, so a later change locks Beehive out. Only the other containers can reach these services                  |
| `DATABASE_URL`, `AMQP_URL`, `REDIS_URL`  | For a database, queue or cache of your own. The commands for backup and restore here are for the database that comes with Beehive                                                             |
| `WORKER_CONCURRENCY`                     | How many background jobs, such as emails and syncs, run at the same time. The default is 2. Each needs about 70 MB of memory. Raise it if emails wait while several projects sync with GitLab |
| `USE_MINIO=0` and the `AWS_*` values     | For S3 storage of your own instead of the volume `uploads`                                                                                                                                    |
| `CORS_ALLOWED_ORIGINS`                   | The browser origins the API accepts. It follows from `WEB_URL`; set it only if you need others                                                                                                |
| `VITE_SOURCE_CODE_URL`                   | Where the links "Source code" in the app lead. Set your repository if you changed the code, then build from source. No effect on prebuilt images                                              |

The addresses, database and storage settings in `apps/api/.env` are for development. `docker-compose.yml` replaces them with those of `.env`. What does count in that file: `SECRET_KEY`, and the settings for [Active Directory](./active-directory.md) and [GitLab](./gitlab-sync.md).

Put changes to the Compose file into a new file `docker-compose.override.yml` next to it. Docker Compose reads it by itself, unless `COMPOSE_FILE` is set: with [prebuilt images](#prebuilt-images), add it there. Git ignores it, so it does not get in the way of an [upgrade](./upgrade.md).

## Use less memory on a personal computer

For a complete walkthrough from scratch on Mac, Windows, or Linux (without server steps), see [Run Beehive on a personal computer](./personal-computer.md).

These settings are for one person. With several people Beehive gets slow, and background work such as imports waits in line.

| Beehive runs, and nobody uses it         | Memory, approximately |
| ---------------------------------------- | --------------------- |
| As installed                             | 1.5 GB                |
| With the settings below                  | 0.9 GB                |
| Also without `admin`, `space` and `live` | 0.6 GB                |

In use it needs more. Building needs the most by far: [prebuilt images](#prebuilt-images) avoid it.

1. Create `docker-compose.override.yml` next to `docker-compose.yml`. If you have this file already, merge these entries into it:

   ```yaml
   services:
     api:
       environment:
         GUNICORN_WORKERS: 1
     worker:
       command: sh -c "python manage.py wait_for_db && python manage.py wait_for_migrations && exec celery -A $$(dirname */celery.py) worker -B --concurrency=1 -l info"
     beat-worker:
       profiles: [separate]
     beehive-db:
       command: postgres -c max_connections=100 -c shared_buffers=64MB
   ```

   This gives you one API process, one background process that also runs the schedule, and a smaller database. With prebuilt images, the file must also be in [`COMPOSE_FILE`](#prebuilt-images).

2. Remove the container of the schedule, then apply the settings:

   ```bash
   docker compose rm -sf beat-worker
   docker compose up -d
   ```

   Do not leave out the first command. Otherwise the old container keeps running next to the new schedule, and jobs run twice.

To undo it, remove the entries and run `docker compose up -d`. If nothing else is in the file, delete it, and take it out of `COMPOSE_FILE`.

### Stop what you do not need

This is optional:

```bash
docker compose stop admin space live
```

Without `admin`, `/god-mode/` is missing, without `space` the public boards, and without `live` several people cannot write on a page together. Every `docker compose up -d` starts all three again.

When you do not use Beehive, `docker compose stop` stops everything. It then needs no memory or CPU, and the data stays. `docker compose start` or `docker compose up -d` goes on. What you stopped also starts again together with Docker.
