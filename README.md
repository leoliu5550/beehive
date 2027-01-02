# Beehive

Beehive is a project management tool that you run on your own server. Teams use it to track work items, plan them in cycles and modules, look at them in saved views, and write pages next to them.

**[繁體中文說明](./docs/zh-TW/README.md)** · [Personal computer](./docs/personal-computer.md) · [Server install](./docs/install.md) · [How Beehive is managed](./docs/management-model.md) · [Work items: a tutorial](./docs/work-items.md) · [All documentation](./docs/README.md)

> **Beehive is a modified version of [Plane](https://github.com/makeplane/plane) Community Edition.** It is based on version 1.5.2 (upstream commit `eb31f147f`) and has been modified since 23 December 2026. [CHANGELOG.md](./CHANGELOG.md) lists the changes, and the Git history after that commit is the complete record.

![The project overview: progress, overdue work and planned hours of five projects](./docs/images/en/project-overview.png)

## What it can do

- **[Work items](./docs/work-items.md)**: states, assignees, due dates, sub-work items, relations, comments and files, as a list, board, calendar, table, timeline or [mind map](./docs/work-items.md#the-mind-map)
- **[Projects](./docs/projects.md)**: cycles, modules, saved views, pages that several people write at once, and requests to accept or decline
- **[Project overview](./docs/projects.md#project-overview)**: progress and overdue work of all projects on one page
- **[Planning](./docs/planning.md)**: who has time, and who has too much to do
- **[Holidays and absence](./docs/holidays-and-absence.md)**: days off are left out of the planning
- **[Roles](./docs/roles-and-permissions.md)**: fixed ones, and your own such as "Director"
- **[Active Directory](./docs/active-directory.md)**: sign in with the company account, and take roles from groups. Optional
- **[GitLab sync](./docs/gitlab-sync.md)**: keep work items and GitLab issues the same, in both directions. Optional
- **More**: analytics, public boards for people without an account, a REST API with keys, and webhooks

## Quick start

You need Docker with the Compose plugin, Git, and 4–8 GB of memory. This starts the newest [release](https://github.com/leoliu5550/beehive/tags) from prebuilt images, for x86-64 and ARM64:

```bash
git clone https://github.com/leoliu5550/beehive.git
cd beehive
version=$(git tag --sort=version:refname | grep -Ex 'v[0-9]+(\.[0-9]+){2}' | tail -n 1)
git checkout "$version" && ./setup.sh &&
  printf 'COMPOSE_FILE=docker-compose.yml:docker-compose.prebuilt.yml\nBEEHIVE_IMAGE_TAG=%s\n' "$version" >> .env &&
  docker compose pull && docker compose up -d
```

If it stops with `empty string is not a valid pathspec`, there is no release yet. Then build from source, which needs 8–12 GB of memory and also gives you the newest state of `main`. After the first two commands, run:

```bash
./setup.sh
docker compose up --build -d
```

Then open <http://localhost/god-mode/> to create the platform admin, and <http://localhost> to sign in.

Running Beehive alone on your own computer? Follow the step-by-step [Personal computer guide](./docs/personal-computer.md) (no domain, HTTPS or `sudo`, plus optional settings that lower idle memory from about 1.5 GB to below 1 GB).

For a team server with a domain, HTTPS and mail, follow [Install Beehive on a server](./docs/install.md). It also explains the [prebuilt images](./docs/install.md#prebuilt-images). Images named `makeplane/...` contain Plane, not Beehive.

## Documentation

> [!TIP]
> Begin with **[How Beehive is managed](./docs/management-model.md)**: who decides what, who sees what, and why.

| You want to             | Read                                                                                                                                                                                                                       |
| ----------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Work with Beehive       | [Getting started](./docs/getting-started.md) · [Work items: a tutorial](./docs/work-items.md) · [Absence](./docs/holidays-and-absence.md#absence)                                                                          |
| Lead a project          | [Projects](./docs/projects.md) · [Planning](./docs/planning.md) · [GitLab sync](./docs/gitlab-sync.md)                                                                                                                     |
| Manage people and roles | [Getting started](./docs/getting-started.md#set-up-the-workspace) · [Roles and permissions](./docs/roles-and-permissions.md) · [Active Directory](./docs/active-directory.md) · [Holidays](./docs/holidays-and-absence.md) |
| Run on your computer    | [Personal computer](./docs/personal-computer.md) · [Back up and restore](./docs/backup-and-restore.md) · [Upgrade](./docs/upgrade.md)                                                                                      |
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

The app links to its source code: "Source code" in the top bar, on the sign-in and setup pages, in the help menu of the admin app, and on public boards. If you change Beehive and let others use it over a network, the AGPL asks you to offer them the source code of your version. Set `VITE_SOURCE_CODE_URL` in `.env` to your repository and build from source, and the links point there. It has no effect on prebuilt images; those that the workflow publishes from your fork link to the fork.

## Names and logos

"Plane", its logo and its other marks belong to their owner, and the license of the code gives no right to them. The Beehive logo, icons and illustrations, the pictures of the bee, belong to their owner.

Beehive is not affiliated with, sponsored by or endorsed by Plane Software, Inc.
