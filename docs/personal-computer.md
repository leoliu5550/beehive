# Run Beehive on a personal computer

English | [繁體中文](./zh-TW/personal-computer.md)

This guide walks you through running Beehive on your own Mac, Windows, or Linux computer. You do not need a domain name, HTTPS, email, or `sudo`.

Setting up a shared server for a team? Follow [Install Beehive on a server](./install.md) instead.

## Before you start

You need:

- **[Docker Desktop](https://www.docker.com/products/docker-desktop/)** (macOS / Windows) or [Docker Engine](https://docs.docker.com/engine/install/) with the Compose plugin (Linux)
- **Git**
- **Memory**: about 2 GB free for prebuilt images (or 8–12 GB if building from source). You do not need Node.js or Python.

> [!WARNING]
> Do not rename the `beehive` folder after you start Beehive. Docker uses the folder name to name your data volumes (for example `beehive_pgdata`). Renaming the folder makes Beehive look empty until you rename it back.

## Default vs. low-memory mode

Both modes run the exact same Beehive. The only difference is whether you add a small `docker-compose.override.yml` file to lower memory usage for one person:

| Mode (idle, nobody using it)               | Memory (approx.) | Best for                                               |
| ------------------------------------------ | ---------------- | ------------------------------------------------------ |
| Default                                    | 1.5 GB           | Several people, or if you have plenty of RAM           |
| Low-memory (`docker-compose.override.yml`) | 0.9 GB           | One person on a personal computer (recommended)        |
| Low-memory + stop `admin`, `space`, `live` | 0.6 GB           | Saving even more memory when you only use the main app |

## Step 1: Download Beehive and create `.env`

1. Clone the repository and enter the folder:

   ```bash
   git clone https://github.com/leoliu5550/beehive.git
   cd beehive
   ```

2. Check the newest release version and switch to it (needed for prebuilt images):

   ```bash
   git tag --sort=-version:refname | grep -Ex 'v[0-9]+(\.[0-9]+){2}'
   ```

   Take the first version shown (for example `v0.0.1`) and run:

   ```bash
   git checkout v0.0.1
   ```

   Git will mention "detached HEAD", which is expected. If you prefer to build the newest `main` branch from source instead, skip `git checkout` and stay on `main`.

3. Generate the `.env` files and secrets:

   ```bash
   ./setup.sh
   ```

   Wait until you see `Environment setup completed successfully!`. Running `./setup.sh` again later is safe — it keeps your existing settings and only fills in missing values.

## Step 2 (optional): Lower memory usage for one person

Skip this step if you want the default mode (~1.5 GB idle).

Create a new file named `docker-compose.override.yml` next to `docker-compose.yml` with the following contents:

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

What this does:

- Runs 1 API process instead of several.
- Lets `worker` also run scheduled jobs (`-B`), and disables the separate `beat-worker` container so you save a full Python container. `$$(dirname */celery.py)` finds the name of the Python package, which is `plane` in v0.0.1 and `beehive` in newer versions, so you can keep this file when you upgrade.
- Lowers the database buffer size.

## Step 3: Start Beehive

Choose **Option A** (prebuilt images — fastest, no build) or **Option B** (build from source).

### Option A: Prebuilt images (recommended)

1. Open `.env` in the repository root. Find the commented `COMPOSE_FILE` and `BEEHIVE_IMAGE_TAG` lines, remove the `#`, and set `BEEHIVE_IMAGE_TAG` to the version from Step 1:
   - **If you created `docker-compose.override.yml` in Step 2:**

     ```bash
     COMPOSE_FILE=docker-compose.yml:docker-compose.prebuilt.yml:docker-compose.override.yml
     BEEHIVE_IMAGE_TAG=v0.0.1
     ```

   - **If you skipped Step 2:**

     ```bash
     COMPOSE_FILE=docker-compose.yml:docker-compose.prebuilt.yml
     BEEHIVE_IMAGE_TAG=v0.0.1
     ```

   > [!IMPORTANT]
   > When `COMPOSE_FILE` is set in `.env`, Docker Compose no longer loads `docker-compose.override.yml` automatically. You must include `:docker-compose.override.yml` at the end for Step 2 to take effect. On Windows, separate file names with `;` instead of `:`.

2. Download the images and start Beehive:

   ```bash
   docker compose pull
   docker compose up -d
   ```

   If you previously ran Beehive in default mode and just added `docker-compose.override.yml`, remove the old `beat-worker` container first so scheduled jobs do not run twice:

   ```bash
   docker compose rm -sf beat-worker
   docker compose up -d
   ```

### Option B: Build from source

Keep `COMPOSE_FILE` commented out in `.env` (Docker Compose automatically reads `docker-compose.override.yml` if it exists), then run:

```bash
docker compose up --build -d
```

The first build takes a while and needs 8–12 GB of memory. If you are switching from default mode to low-memory mode, run `docker compose rm -sf beat-worker` before `docker compose up --build -d`.

### If port 80 is already in use

By default Beehive listens on port 80 (`http://localhost`). If another program on your computer already uses port 80, change these two lines in `.env`:

```bash
WEB_URL="http://localhost:8080"
LISTEN_HTTP_PORT=8080
```

Then run `docker compose up -d` again, and use `http://localhost:8080` in Step 4.

## Step 4: Create your account and sign in

Wait 10–30 seconds for the containers to finish starting. You can check with `docker compose ps -a` (`beehive-migrator` should be `Exited (0)`, and the other containers `Up`).

1. Open <http://localhost/god-mode/> and create your platform admin account.
2. Open <http://localhost>, sign in with that same account, and create your workspace.

## Everyday use

- **Pause Beehive when you are not using it** (uses no memory or CPU; all your data stays safe):

  ```bash
  docker compose stop
  ```

- **Start it again later:**

  ```bash
  docker compose start
  ```

  Note: restarting Docker Desktop also restarts containers because of `restart: always`.

- **Save even more memory (~0.6 GB idle, optional):**

  If you do not need `/god-mode/`, public boards, or real-time multi-user page editing right now, stop those three services after starting Beehive:

  ```bash
  docker compose stop admin space live
  ```

  Every `docker compose up -d` starts them again.

## Quick reference: default vs. personal low-memory

| Action                         | Default mode                                       | Personal low-memory mode                                    |
| ------------------------------ | -------------------------------------------------- | ----------------------------------------------------------- |
| `docker-compose.override.yml`  | Not needed                                         | Create it (Step 2)                                          |
| `COMPOSE_FILE` (prebuilt only) | `docker-compose.yml:docker-compose.prebuilt.yml`   | Add `:docker-compose.override.yml` at the end               |
| Switching from default mode    | —                                                  | Run `docker compose rm -sf beat-worker` once before `up -d` |
| Pull / start / stop            | `docker compose pull` / `up -d` / `stop` / `start` | Exact same commands                                         |
| Optional extra savings         | —                                                  | `docker compose stop admin space live`                      |

## Undo low-memory mode

1. Delete `docker-compose.override.yml` (or remove the entries you added).
2. If `COMPOSE_FILE` is set in `.env`, remove `:docker-compose.override.yml` from it.
3. Run `docker compose up -d`.

## Next steps

- Learn how to use Beehive: [Getting started](./getting-started.md) · [Work items: a tutorial](./work-items.md)
- Keep your data safe or update to a newer release: [Back up and restore](./backup-and-restore.md) · [Upgrade](./upgrade.md)
- Something did not start? See [Troubleshooting](./operations.md#problems-and-solutions)
- Moving Beehive to a shared server with HTTPS and email: [Install Beehive on a server](./install.md)
