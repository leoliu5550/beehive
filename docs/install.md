# Install Beehive on a server

English | [繁體中文](./zh-TW/install.md)

Beehive can run using prebuilt multi-arch images from GHCR (`ghcr.io/leoliu5550/beehive-*`, no local build required), or be built directly from source with Docker.

Next pages: [Back up and restore](./backup-and-restore.md) · [Upgrade](./upgrade.md) · [Operations](./operations.md)

## Before you start

| You need                                                                                                     | Notes                                                                                                      |
| ------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------- |
| A Linux server with [Docker Engine](https://docs.docker.com/engine/install/) and its Compose plugin, and Git | Node.js is not needed                                                                                      |
| 4–8 GB of memory (prebuilt) or 8–12 GB (local build)                                                         | Prebuilt images run comfortably on 2–4 vCPU / 4–8 GB RAM; building locally needs more memory (+ 4 GB swap) |
| Internet access during install and updates                                                                   | To pull prebuilt images from GHCR, or download packages when building from source                          |
| Two free ports, normally 80 and 443                                                                          | [Other ports](#ports) are possible                                                                         |
| Room for the images, the uploaded files and the [backups](./backup-and-restore.md)                           | `docker system df` shows what Docker uses                                                                  |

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

1. Get the source code and create the settings:

   ```bash
   cd /opt
   git clone https://github.com/leoliu5550/beehive.git
   cd /opt/beehive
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

4. Start Beehive. Choose **either** prebuilt images from GHCR (fastest, lowest memory) **or** building from source:

   **With prebuilt images (recommended for servers):**

   ```bash
   docker compose -f docker-compose.yml -f docker-compose.prebuilt.yml pull
   docker compose -f docker-compose.yml -f docker-compose.prebuilt.yml up -d
   ```

   To pin a specific release instead of `latest`, set `BEEHIVE_IMAGE_TAG=v1.5.2` (or a commit tag such as `sha-abc1234`) in `.env` or before the command.

   **Or build from source:**

   ```bash
   docker compose up --build -d
   ```

   To speed up a first local build by reusing GHCR's BuildKit cache, add `-f docker-compose.cache.yml` (set `BEEHIVE_CACHE_ARCH=arm64` on ARM64 machines):

   ```bash
   docker compose -f docker-compose.yml -f docker-compose.cache.yml up --build -d
   ```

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

## More settings

In `/opt/beehive/.env`. Run `docker compose up -d` after a change.

| Setting                                  | What it does                                                                                                                                                                 |
| ---------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `FILE_SIZE_LIMIT`                        | The largest upload, in bytes. The default is 5242880 (5 MB)                                                                                                                  |
| `POSTGRES_PASSWORD`, `RABBITMQ_PASSWORD` | Optional, and **only before the first start**: the services keep the first password, so a later change locks Beehive out. Only the other containers can reach these services |
| `DATABASE_URL`, `AMQP_URL`, `REDIS_URL`  | For a database, queue or cache of your own. The commands for backup and restore here are for the database that comes with Beehive                                            |
| `USE_MINIO=0` and the `AWS_*` values     | For S3 storage of your own instead of the volume `uploads`                                                                                                                   |
| `CORS_ALLOWED_ORIGINS`                   | The browser origins the API accepts. It follows from `WEB_URL`; set it only if you need others                                                                               |
| `VITE_SOURCE_CODE_URL`                   | Where the links "Source code" in the app lead. Set your repository if you changed the code, then build again                                                                 |

The addresses, database and storage settings in `apps/api/.env` are for development. `docker-compose.yml` replaces them with those of `.env`. What does count in that file: `SECRET_KEY`, and the settings for [Active Directory](./active-directory.md) and [GitLab](./gitlab-sync.md).

Put changes to the Compose file into a new file `docker-compose.override.yml` next to it. Docker Compose reads it by itself, and Git ignores it, so it does not get in the way of an [upgrade](./upgrade.md).
