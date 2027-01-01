# Beehive

Beehive is a project management tool that you run on your own server. Teams use it to track work items, plan them in cycles and modules, look at them in saved views, and write pages next to them.

**[繁體中文說明](./docs/zh-TW/README.md)** · [Install](./docs/install.md) · [How Beehive is managed](./docs/management-model.md) · [Work items: a tutorial](./docs/work-items.md) · [All documentation](./docs/README.md)

> **Beehive is a modified version of [Plane](https://github.com/makeplane/plane) Community Edition.** It is based on version 1.5.2 (upstream commit `eb31f147f`) and has been modified since 23 December 2026. [CHANGELOG.md](./CHANGELOG.md) lists the changes, and the Git history after that commit is the complete record.

![The project overview: progress, overdue work and planned hours of five projects](./docs/images/en/project-overview.png)

## What it can do

- **[Work items](./docs/work-items.md)**: states, assignees, due dates, sub-work items, relations, comments and files, as a list, board, calendar, table or timeline
- **[Projects](./docs/projects.md)**: cycles, modules, saved views, pages that several people write at once, and requests to accept or decline
- **[Project overview](./docs/projects.md#project-overview)**: progress and overdue work of all projects on one page
- **[Planning](./docs/planning.md)**: who has time, and who has too much to do
- **[Holidays and absence](./docs/holidays-and-absence.md)**: days off are left out of the planning
- **[Roles](./docs/roles-and-permissions.md)**: fixed ones, and your own such as "Director"
- **[Active Directory](./docs/active-directory.md)**: sign in with the company account, and take roles from groups. Optional
- **[GitLab sync](./docs/gitlab-sync.md)**: keep work items and GitLab issues the same, in both directions. Optional
- **More**: analytics, public boards for people without an account, a REST API with keys, and webhooks

## Quick start

You need Docker with the Compose plugin and Git. Official multi-arch images (`linux/amd64`, `linux/arm64`) are published on GHCR under `ghcr.io/leoliu5550/beehive-*` (images named `makeplane/...` contain Plane, not Beehive).

**Option 1 — Prebuilt images (recommended, fastest, works with 4 GB RAM+):**

```bash
git clone https://github.com/leoliu5550/beehive.git
cd beehive
./setup.sh
docker compose -f docker-compose.yml -f docker-compose.prebuilt.yml pull
docker compose -f docker-compose.yml -f docker-compose.prebuilt.yml up -d
```

**Option 2 — Build from source (needs 8–12 GB RAM, or reuse the GHCR build cache):**

```bash
git clone https://github.com/leoliu5550/beehive.git
cd beehive
./setup.sh
docker compose up --build -d

# Optional: reuse the GHCR BuildKit cache on a fresh machine
# (set BEEHIVE_CACHE_ARCH=arm64 on Apple Silicon / ARM64)
docker compose -f docker-compose.yml -f docker-compose.cache.yml up --build -d
```

Then open <http://localhost/god-mode/> to create the platform admin, and <http://localhost> to sign in.

For a server with an address, HTTPS and mail, follow [Install](./docs/install.md).

## Documentation

> [!TIP]
> Begin with **[How Beehive is managed](./docs/management-model.md)**: who decides what, who sees what, and why.

| You want to             | Read                                                                                                                                                                                                                       |
| ----------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Work with Beehive       | [Getting started](./docs/getting-started.md) · [Work items: a tutorial](./docs/work-items.md) · [Absence](./docs/holidays-and-absence.md#absence)                                                                          |
| Lead a project          | [Projects](./docs/projects.md) · [Planning](./docs/planning.md) · [GitLab sync](./docs/gitlab-sync.md)                                                                                                                     |
| Manage people and roles | [Getting started](./docs/getting-started.md#set-up-the-workspace) · [Roles and permissions](./docs/roles-and-permissions.md) · [Active Directory](./docs/active-directory.md) · [Holidays](./docs/holidays-and-absence.md) |
| Run the server          | [Install](./docs/install.md) · [Back up and restore](./docs/backup-and-restore.md) · [Upgrade](./docs/upgrade.md) · [Operations](./docs/operations.md)                                                                     |
| Change the code         | [Developers](./docs/README.md#developers) · [CONTRIBUTING.md](./CONTRIBUTING.md) · [AGENTS.md](./AGENTS.md)                                                                                                                |

Packages, folders and names inside the code keep their names from Plane, such as `@plane/blocks` or the Python package `plane`, so that changes from Plane can still be merged. The Docker services are called `beehive-db`, `beehive-redis` and so on.

## Help and security

- Report bugs and ask for features in [Beehive's issues](https://github.com/leoliu5550/beehive/issues), not at Plane.
- Report security problems as [SECURITY.md](./SECURITY.md) describes, not in a public issue.

### Data that leaves your server

Beehive reports nothing to its authors, to Plane or to anyone else: it contacts other servers only for features that you set up, such as email, single sign-on, storage, webhooks, AI or Unsplash, and to fetch the titles and icons of links that people add to work items.

## License

Copyright (c) 2023-present Plane Software, Inc. and contributors. The changes made for Beehive are copyright of their authors; the Git history shows who made each one and when.

Beehive is licensed under the [GNU Affero General Public License v3.0](./LICENSE.txt) (AGPL-3.0-only), like Plane. It comes without any warranty. Third-party packages come under their own licenses.

- Source code of Beehive: <https://github.com/leoliu5550/beehive>
- Source code of Plane: <https://github.com/makeplane/plane>

The app links to its source code: "Source code" in the top bar, on the sign-in and setup pages, in the help menu of the admin app, and on public boards. If you change Beehive and let others use it over a network, the AGPL asks you to offer them the source code of your version. Set `VITE_SOURCE_CODE_URL` in `.env` to your repository and build again, and the links point there.

## Names and logos

"Plane", its logo and its other marks belong to their owner, and the license of the code gives no right to them. The Beehive logo, icons and illustrations, the pictures of the bee, belong to their owner.

Beehive is not affiliated with, sponsored by or endorsed by Plane Software, Inc.
