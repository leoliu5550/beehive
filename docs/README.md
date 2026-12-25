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

| Page                                           | What you find there                                |
| ---------------------------------------------- | -------------------------------------------------- |
| [Install](./install.md)                        | Requirements, first start, address and HTTPS, mail |
| [Back up and restore](./backup-and-restore.md) | A backup every day, and how to get the data back   |
| [Upgrade](./upgrade.md)                        | Get a new version, and go back if it does not work |
| [Operations](./operations.md)                  | Status, logs, disk space, problems and solutions   |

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
