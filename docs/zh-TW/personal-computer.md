# 在個人電腦上使用 Beehive

[English](../personal-computer.md) | 繁體中文

這份指南給想在自己電腦（macOS、Windows 或 Linux）上單獨使用 Beehive 的人。不需要網域、HTTPS、郵件伺服器，也不需要 `sudo`。

如果是要架設給團隊共用的正式伺服器，請改看[在伺服器上安裝 Beehive](./install.md)。

## 開始之前

只需要準備：

- **[Docker Desktop](https://www.docker.com/products/docker-desktop/)**（macOS / Windows）或已含 Compose 外掛的 [Docker Engine](https://docs.docker.com/engine/install/)（Linux）
- **Git**
- **記憶體**：使用預建映像檔時約需 2 GB 可用空間（從原始碼建置則需 8–12 GB）。不需要安裝 Node.js 或 Python。

> [!WARNING]
> 啟動 Beehive 之後，請不要更改 `beehive` 資料夾的名稱。Docker 會用資料夾名稱來命名存放資料的 volume（例如 `beehive_pgdata`）。改了名字，打開會以為資料不見；把資料夾改回原名資料就會回來。

## 正常模式與個人省記憶體模式

兩種模式執行的是**完全一樣的 Beehive**，差別只在於有沒有多放一個 `docker-compose.override.yml` 來減少背景程序、節省記憶體：

| 模式（啟動中但沒操作時）                             | 記憶體用量（大約） | 適合對象                               |
| ---------------------------------------------------- | ------------------ | -------------------------------------- |
| 正常模式（預設）                                     | 1.5 GB             | 多人使用，或電腦記憶體很充裕           |
| 個人省記憶體模式（加 `docker-compose.override.yml`） | 0.9 GB             | 一個人在個人電腦上使用（推薦）         |
| 省記憶體 + 停掉 `admin`、`space`、`live`             | 0.6 GB             | 只用主要工作管理功能，想把記憶體壓更低 |

## 步驟 1：取得程式並建立 `.env`

1. 下載專案並進入資料夾：

   ```bash
   git clone https://github.com/leoliu5550/beehive.git
   cd beehive
   ```

2. 查看最新的正式版本並切換過去（使用預建映像檔時需要）：

   ```bash
   git tag --sort=-version:refname | grep -Ex 'v[0-9]+(\.[0-9]+){2}'
   ```

   取最上面的版本號（例如 `v0.0.1`），執行：

   ```bash
   git checkout v0.0.1
   ```

   Git 會提示「detached HEAD」，這是正常的。如果你想從原始碼建置最新的 `main`，可以跳過 `git checkout`，直接留在 `main`。

3. 建立設定檔與金鑰：

   ```bash
   ./setup.sh
   ```

   看到 `Environment setup completed successfully!` 就完成了。之後隨時可以再跑一次 `./setup.sh`：原本的設定與金鑰都會保留，只會補上缺少的項目。

## 步驟 2（選用，推薦）：建立省記憶體設定

如果不在意多佔約 0.6 GB 記憶體，可以直接跳過這一步。

在專案根目錄（`docker-compose.yml` 旁邊）新增一個 `docker-compose.override.yml`，內容貼上：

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

這份檔案做了三件事：

- 只開 1 個 API 程序。
- 讓 `worker` 兼任定時排程（加上 `-B`），並隱藏獨立的 `beat-worker` 容器，直接省掉一個 Python 容器。`$$(dirname */celery.py)` 會自動找出 Python 套件的名稱（v0.0.1 是 `plane`，之後的版本是 `beehive`），所以升級時不用改這個檔案。
- 降低資料庫的記憶體緩衝區大小。

## 步驟 3：啟動 Beehive

二選一即可：**方式 A（預建映像檔，最快免編譯）** 或 **方式 B（從原始碼建置）**。

### 方式 A：使用預建映像檔（推薦）

1. 打開專案根目錄的 `.env`，找到被 `#` 註解掉的 `COMPOSE_FILE` 和 `BEEHIVE_IMAGE_TAG`，把 `#` 刪掉，並把版本號改成步驟 1 查到的版本：
   - **有做步驟 2（有建 `docker-compose.override.yml`）：**

     ```bash
     COMPOSE_FILE=docker-compose.yml:docker-compose.prebuilt.yml:docker-compose.override.yml
     BEEHIVE_IMAGE_TAG=v0.0.1
     ```

   - **跳過步驟 2（使用預設設定）：**

     ```bash
     COMPOSE_FILE=docker-compose.yml:docker-compose.prebuilt.yml
     BEEHIVE_IMAGE_TAG=v0.0.1
     ```

   > [!IMPORTANT]
   > 只要 `.env` 裡設定了 `COMPOSE_FILE`，Docker Compose 就**不會**自動讀取 `docker-compose.override.yml`，所以一定要把 `:docker-compose.override.yml` 寫在最後面，步驟 2 才會生效。Windows 請把分隔符號 `:` 改成 `;`。

2. 下載映像檔並啟動：

   ```bash
   docker compose pull
   docker compose up -d
   ```

   如果你**之前曾經用正常模式啟動過**，現在才加上 `docker-compose.override.yml`，請先執行這兩行清掉舊的 `beat-worker` 容器（避免新舊兩個排程同時跑，讓定時工作重複執行兩次）：

   ```bash
   docker compose rm -sf beat-worker
   docker compose up -d
   ```

### 方式 B：從本機原始碼建置

保留 `.env` 裡的 `COMPOSE_FILE` 為註解狀態（Docker Compose 會自動讀取 `docker-compose.override.yml`），然後執行：

```bash
docker compose up --build -d
```

第一次建置會花一段時間，且需要 8–12 GB 記憶體。如果你是從正常模式切換過來，同樣先跑一次 `docker compose rm -sf beat-worker` 再啟動。

### 如果 80 連接埠被佔用

Beehive 預設使用 80 連接埠（`http://localhost`）。如果啟動時顯示 port 80 已被佔用，請修改 `.env` 裡的這兩行：

```bash
WEB_URL="http://localhost:8080"
LISTEN_HTTP_PORT=8080
```

存檔後再執行一次 `docker compose up -d`，步驟 4 的網址改用 `http://localhost:8080` 即可。

## 步驟 4：建立帳號並登入

等 10～30 秒讓容器完成啟動（可以用 `docker compose ps -a` 確認：`beehive-migrator` 應為 `Exited (0)`，其餘容器為 `Up`）。

1. 開啟 <http://localhost/god-mode/>，建立你的平台管理員帳號。
2. 開啟 <http://localhost>，用同一個帳號登入，建立自己的工作區就能開始使用。

## 日常開關與進一步省記憶體

- **平常不用時暫停**（完全不佔記憶體與 CPU，資料全部保留）：

  ```bash
  docker compose stop
  ```

- **下次要繼續使用時：**

  ```bash
  docker compose start
  ```

  提醒：因為容器設為 `restart: always`，重新啟動 Docker Desktop 時，已暫停的容器也會跟著啟動。

- **進一步壓到約 0.6 GB（選用）：**

  如果平常不需要 `/god-mode/` 管理介面、公開看板和多人共同編輯頁面，啟動後可以再停掉這三個服務：

  ```bash
  docker compose stop admin space live
  ```

  之後每次執行 `docker compose up -d` 時，這三個服務會重新啟動。

## 正常模式 vs. 個人省記憶體：差異一覽

| 項目                               | 正常模式                                           | 個人省記憶體模式                                   |
| ---------------------------------- | -------------------------------------------------- | -------------------------------------------------- |
| `docker-compose.override.yml`      | 不用建                                             | 要建（步驟 2）                                     |
| `.env` 的 `COMPOSE_FILE`（預建版） | `docker-compose.yml:docker-compose.prebuilt.yml`   | 最後多加 `:docker-compose.override.yml`            |
| 從正常模式切換過來                 | 不用                                               | 啟動前多跑一次 `docker compose rm -sf beat-worker` |
| 下載 / 啟動 / 暫停 / 繼續          | `docker compose pull` / `up -d` / `stop` / `start` | 完全相同                                           |
| 選用再省記憶體                     | 不用                                               | `docker compose stop admin space live`             |

## 改回正常模式

1. 刪除 `docker-compose.override.yml`（或移除裡面加入的內容）。
2. 如果 `.env` 有設定 `COMPOSE_FILE`，把尾端的 `:docker-compose.override.yml` 刪掉。
3. 執行 `docker compose up -d`。

## 接下來

- 認識功能與操作：[開始使用](./getting-started.md) · [工作事項教學](./work-items.md)
- 備份資料與更新版本：[備份與還原](./backup-and-restore.md) · [升級](./upgrade.md)
- 啟動失敗或遇到異常：[問題與解決方法](./operations.md#問題與解決方法)
- 改架到團隊共用的伺服器（網域、HTTPS、郵件）：[在伺服器上安裝 Beehive](./install.md)
