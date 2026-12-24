# Beehive

Beehive is a project management tool that you run on your own server. Teams use it to track work items, plan them in cycles and modules, look at them in saved views, and write pages next to them.

> **Beehive is a modified version of [Plane](https://github.com/makeplane/plane) Community Edition.** It is based on version 1.5.2 (upstream commit `eb31f147f`) and has been modified since 23 December 2026. [CHANGELOG.md](./CHANGELOG.md) lists the changes, and the Git history after that commit is the complete record.

The pages about paid plans still describe Plane's plans.

## What is in it

- **Work items** with states, labels, priorities, estimates, relations, comments and attachments
- **Cycles** and **modules** to group work items by time or by topic
- **Views**: saved filters, shown as a list, board, calendar, table or timeline
- **Pages**: a rich text editor in which several people can write at once
- **Intake**: requests that a project accepts or declines before they become work items
- **Analytics** for workspaces and projects
- **GitLab issue sync**: keep a project's work items and GitLab issues the same, in both directions
- **LDAP / Active Directory** sign-in
- **Public boards**: publish a project's work items for people without an account
- A REST **API** with keys, and **webhooks**

## Install

Beehive is run from its source code: you clone this repository and Docker builds everything. There are no ready-made Docker images. Images named `makeplane/...` contain Plane, not Beehive.

### Requirements

- [Docker Engine](https://docs.docker.com/engine/install/) with the Compose plugin (`docker compose`), and Git
- 12 GB of memory is recommended for the build; with 8 GB it may fail
- Ports 80 and 443 free, or other ports of your choice
- Internet access during the build

Node.js is not needed.

### Start it

```bash
git clone https://github.com/leoliu5550/beehive.git
cd beehive
./setup.sh
docker compose up --build -d
```

`setup.sh` creates the `.env` files and generates the secrets. You can run it again at any time: it keeps the files and secrets that exist and adds only what is missing.

The first build takes a while. When it is done, and the database is set up:

1. Open <http://localhost/god-mode/> and create the first admin.
2. Open <http://localhost> and sign in with the same account.

`docker compose ps` shows what is running, and `docker compose logs -f api migrator` what the server is doing.

### On a server

Edit the `.env` file in the root folder before the first start. After a later change, run `docker compose up -d` again.

| Setting                                  | What to set                                                                                                                                        |
| ---------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| `WEB_URL`                                | The address people type in their browser, without a slash at the end, e.g. `https://beehive.example.com`. Include the port if it is not 80 or 443. |
| `SITE_ADDRESS`                           | For HTTPS: your domain, e.g. `beehive.example.com`. The proxy then gets a certificate by itself. The default `:80` serves plain HTTP.              |
| `CERT_EMAIL`                             | For HTTPS: the word `email` and an address for the certificate account, e.g. `"email <EMAIL_ADDRESS>"`.                                            |
| `LISTEN_HTTP_PORT`, `LISTEN_HTTPS_PORT`  | The ports to use on this machine. Automatic certificates need 80 and 443.                                                                          |
| `POSTGRES_PASSWORD`, `RABBITMQ_PASSWORD` | Optional, and only before the first start. Both services can be reached only by the other containers.                                              |
| `FILE_SIZE_LIMIT`                        | The largest upload, in bytes. The default is 5 MB.                                                                                                 |

The browser origins that the API accepts (CORS) follow from `WEB_URL`; set `CORS_ALLOWED_ORIGINS` only if you need others.

- **Your own HTTPS proxy in front:** set `WEB_URL` to the `https://` address and leave `SITE_ADDRESS` at `:80`. Set `MINIO_ENDPOINT_SSL=1` if that proxy does not send `X-Forwarded-Proto`. For rate limits to see the right client address, set `TRUSTED_PROXIES` in `.env` to the address range of your proxy, and `NUM_PROXIES=2` in `apps/api/.env`.
- **Your own database, queue or storage:** set `DATABASE_URL`, `AMQP_URL` or `REDIS_URL` in `.env`, or `USE_MINIO=0` with the `AWS_*` values.
- **Mail:** set it up in the app, at `/god-mode/` under Email. While no sender is set, emails come from the user name of the mail server if that is an address, otherwise from `no-reply@` your domain.
- **LDAP / Active Directory sign-in, and GitLab issue sync:** see [docs/ldap-and-gitlab.md](./docs/ldap-and-gitlab.md), also for a CA certificate of your own.
- `apps/api/.env` holds `SECRET_KEY`. Keep a copy: without it, secrets stored in the database cannot be read. The addresses, database and storage settings in that file are for development only; `docker-compose.yml` replaces them with those of the root `.env`.

### Update

Make a backup of the database first. It is stored in the `pgdata` volume, and uploaded files in the `uploads` volume.

```bash
docker compose exec -T plane-db sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > beehive-backup.dump
```

Then get the new version and build it again:

```bash
git pull
./setup.sh
docker compose up --build -d
```

The `migrator` container updates the database, and the other services wait for it. Look at `docker compose logs migrator` if something does not start.

To go back to a backup, check out the version it was made with, stop the services that use the database (`docker compose stop api worker beat-worker`), and run:

```bash
docker compose exec -T plane-db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' < beehive-backup.dump
```

### Data that leaves your server

Beehive reports nothing to its authors, to Plane or to anyone else: it contacts other servers only for features that you set up, such as email, single sign-on, storage, webhooks, AI or Unsplash, and to fetch the titles and icons of links that people add to work items.

## Develop

In development, Docker runs the API and its services, and the web apps run on your machine. This needs Node.js 22.22.0 or newer and pnpm.

```bash
./setup.sh
docker compose -f docker-compose-local.yml up -d
pnpm dev
```

Then open <http://localhost:3001/god-mode/> to create an admin, and <http://localhost:3000> to sign in.

- [CONTRIBUTING.md](./CONTRIBUTING.md): setup in detail, coding guidelines, translations and pull requests
- [AGENTS.md](./AGENTS.md): commands, code style, migrations and tests

| Folder       | Contents                                        |
| ------------ | ----------------------------------------------- |
| `apps/web`   | The main app (React)                            |
| `apps/admin` | The admin app at `/god-mode/`                   |
| `apps/space` | The public boards at `/spaces/`                 |
| `apps/api`   | The API and background jobs (Django)            |
| `apps/live`  | The server for writing pages together (Node.js) |
| `apps/proxy` | The web server in front of all of them (Caddy)  |
| `packages/`  | Code shared by the web apps                     |

Packages, folders, services and settings keep their names from Plane, such as `@plane/blocks` or `plane-db`, so that changes from Plane can still be merged.

## Help and security

- Report bugs and ask for features in [Beehive's issues](https://github.com/leoliu5550/beehive/issues), not at Plane.
- Report security problems as [SECURITY.md](./SECURITY.md) describes, not in a public issue.

## License

Copyright (c) 2023-present Plane Software, Inc. and contributors. The changes made for Beehive are copyright of their authors; the Git history shows who made each one and when.

Beehive is licensed under the [GNU Affero General Public License v3.0](./LICENSE.txt) (AGPL-3.0-only), like Plane. It comes without any warranty. Third-party packages come under their own licenses.

- Source code of Beehive: <https://github.com/leoliu5550/beehive>
- Source code of Plane: <https://github.com/makeplane/plane>

The app links to its source code: "Source code" in the top bar, on the sign-in and setup pages, in the help menu of the admin app, and on public boards. If you change Beehive and let others use it over a network, the AGPL asks you to offer them the source code of your version. Set `VITE_SOURCE_CODE_URL` in `.env` to your repository and build again, and the links point there.

## Names and logos

"Plane", its logo and its other marks belong to their owner, and the license of the code gives no right to them. The Beehive logo, icons and illustrations, the pictures of the bee, belong to their owner.

Beehive is not affiliated with, sponsored by or endorsed by Plane Software, Inc.
