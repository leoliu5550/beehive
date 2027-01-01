# Documentation of Beehive

English | [繁體中文](./zh-TW/README.md)

Not sure where to begin? Read [how Beehive is managed](./management-model.md). It explains in a few minutes who decides what, and why.

What Beehive can do, and the quick start: [README of the project](../README.md).

## Everybody

| Page                                              | What you find there                                           |
| ------------------------------------------------- | ------------------------------------------------------------- |
| [Getting started](./getting-started.md)           | Sign in, find your work, set up notifications                 |
| [Work items](./work-items.md)                     | Create them, move them on, divide them, find them: a tutorial |
| [Holidays and absence](./holidays-and-absence.md) | Say when you are away                                         |

## Project leads

| Page                            | What you find there                                                         |
| ------------------------------- | --------------------------------------------------------------------------- |
| [Projects](./projects.md)       | Set up a project, choose its functions, states and labels, see what is late |
| [Planning](./planning.md)       | Who has time, plan hours, solve conflicts                                   |
| [GitLab sync](./gitlab-sync.md) | Keep work items and GitLab issues the same                                  |

## Platform admins who manage the workspace

| Page                                                | What you find there                                                   |
| --------------------------------------------------- | --------------------------------------------------------------------- |
| [How Beehive is managed](./management-model.md)     | The logic behind the roles, the projects and the hours                |
| [Getting started](./getting-started.md)             | The first steps of a new workspace, with and without Active Directory |
| [Roles and permissions](./roles-and-permissions.md) | All roles, and a table of who may do what                             |
| [Active Directory](./active-directory.md)           | Sign in with the company account, take roles from groups              |
| [Holidays and absence](./holidays-and-absence.md)   | Working hours, holidays, import of a calendar                         |

## Who runs the server

| Page                                                                                          | What you find there                                                            |
| --------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| [Install](./install.md)                                                                       | Requirements, first start, address and HTTPS, mail                             |
| [Use less memory on a personal computer](./install.md#use-less-memory-on-a-personal-computer) | Optional settings for one person: below 1 GB when idle instead of about 1.5 GB |
| [Back up and restore](./backup-and-restore.md)                                                | A backup every day, and how to get the data back                               |
| [Upgrade](./upgrade.md)                                                                       | Get a new version, and go back if it does not work                             |
| [Operations](./operations.md)                                                                 | Status, logs, disk space, problems and solutions                               |

## Developers

In development, Docker runs the API and its services, and the web apps run on your machine. This needs Node.js 22.22.0 or newer and pnpm.

```bash
./setup.sh
docker compose -f docker-compose-local.yml up -d
pnpm dev
```

Then open <http://localhost:3001/god-mode/> to create an admin, and <http://localhost:3000> to sign in.

- [CONTRIBUTING.md](../CONTRIBUTING.md): setup in detail, coding guidelines, translations and pull requests
- [AGENTS.md](../AGENTS.md): commands, code style, migrations and tests
- [Linting](./linting.md)

| Folder       | Contents                                        |
| ------------ | ----------------------------------------------- |
| `apps/web`   | The main app (React)                            |
| `apps/admin` | The admin app at `/god-mode/`                   |
| `apps/space` | The public boards at `/spaces/`                 |
| `apps/api`   | The API and background jobs (Django)            |
| `apps/live`  | The server for writing pages together (Node.js) |
| `apps/proxy` | The web server in front of all of them (Caddy)  |
| `packages/`  | Code shared by the web apps                     |

### Publish a release

Merging to `main` publishes no images. A version tag on `main` does:

```bash
git switch main
git pull
git tag v1.0.0
git push origin v1.0.0
```

The workflow "Publish Docker images to GHCR" then builds the images and publishes them as `v1.0.0`, `1.0.0` and `sha-` with the commit. `latest` moves only to the highest finished version: a tag such as `v1.1.0-rc1` is published, but does not move it. Started by hand on a branch, the workflow publishes only the `sha-` tag, as a trial.

**The first time**, the packages on GitHub are private, and nobody else can download them. Make all seven public in their settings: `beehive-web`, `-admin`, `-space`, `-live`, `-api`, `-proxy` and `-cache`. Then check that it works without signing in. Every line must end with `OK`:

```bash
docker logout ghcr.io
for image in web:v1.0.0 admin:v1.0.0 space:v1.0.0 live:v1.0.0 api:v1.0.0 proxy:v1.0.0 cache:web-amd64; do
  docker manifest inspect "ghcr.io/leoliu5550/beehive-$image" > /dev/null && echo "$image: OK"
done
```
