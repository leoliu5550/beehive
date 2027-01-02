# 在伺服器上安裝 Beehive

[English](../install.md) | 繁體中文

Beehive 可以使用[預建映像檔](#預建映像檔)，Docker 只需要下載；也可以由 Docker 在您的伺服器上從原始碼建置。兩種方式都需要原始碼，因為 Compose 檔案在裡面。

> [!TIP]
> 如果只想在個人電腦上自己使用，請直接看[在個人電腦上使用 Beehive](./personal-computer.md)，不需要設定網域、HTTPS 或 `sudo`。

接下來：[備份與還原](./backup-and-restore.md) · [升級](./upgrade.md) · [日常維運](./operations.md)

## 開始之前

| 需要準備                                                                                                    | 說明                                      |
| ----------------------------------------------------------------------------------------------------------- | ----------------------------------------- |
| 一台 Linux 伺服器，已安裝 [Docker Engine](https://docs.docker.com/engine/install/)（含 Compose 外掛）和 Git | 不需要 Node.js                            |
| 記憶體：預建映像檔 4–8 GB，從原始碼建置 8–12 GB                                                             | 只有 8 GB 又沒有 swap 時，建置可能會失敗  |
| 每次安裝和升級時都能連上網際網路                                                                            | 用來下載映像檔，或建置所需的套件          |
| 兩個未使用的連接埠，通常是 80 和 443                                                                        | 也可以改用[其他連接埠](#連接埠)           |
| 足夠放映像檔、上傳檔案和[備份](./backup-and-restore.md)的磁碟空間                                           | `docker system df` 會顯示 Docker 用了多少 |

請先決定：

1. **網址**：使用者要輸入的位址，例如 `https://beehive.example.com`。這個網域必須指向伺服器。
2. **HTTPS**：由 Beehive 自動取得憑證，或由前面[您自己的 proxy](#由您自己的-proxy-處理-https) 處理。
3. **資料夾**：本文件使用 `/opt/beehive`。

> [!WARNING]
> 之後請不要更改資料夾名稱。Docker 用它來命名存放資料的 volume（資料夾是 `beehive`，volume 就是 `beehive_pgdata`）。改了名稱，Beehive 啟動後會是空的。資料仍在舊的 volume 裡，把資料夾改回原名就會回來。

一台機器只能執行一套 Beehive，因為容器的名稱是固定的。

## 資料放在哪裡

| 位置                                          | 內容                                                 | 要備份嗎？                 |
| --------------------------------------------- | ---------------------------------------------------- | -------------------------- |
| Volume `pgdata`                               | 資料庫：上傳檔案以外的所有資料                       | **要**                     |
| Volume `uploads`                              | 上傳的檔案和圖片                                     | **要**                     |
| `.env`、`apps/*/.env`                         | 設定和機密，例如 `SECRET_KEY`                        | **要**                     |
| `docker-compose.override.yml`（如果您建立過） | 您對 Compose 檔案的補充                              | **要**                     |
| Volume `redisdata`                            | 快取                                                 | 不用                       |
| Volume `rabbitmq_data`                        | 等待執行的工作，例如待寄的電子郵件。更換容器時會保留 | 不用                       |
| Volume `proxy_data`、`proxy_config`           | HTTPS 憑證和 proxy 的狀態                            | 不用，proxy 會重新取得憑證 |

> [!IMPORTANT]
> `apps/api/.env` 裡有 `SECRET_KEY`。沒有它，資料庫裡的郵件密碼、第三方登入的金鑰、GitLab 權杖和其他機密就再也無法讀取，必須全部重新輸入。[備份](./backup-and-restore.md)會包含這個檔案。

## 安裝

這幾頁的指令都以 root 執行，請先輸入 `sudo -i`。

1. 取得原始碼：

   ```bash
   cd /opt
   git clone https://github.com/leoliu5550/beehive.git
   cd /opt/beehive
   ```

   **使用預建映像檔時**，請切換到最新的正式版本。第一個指令會列出正式版本，最新的在最前面。如果沒有列出任何版本，請從原始碼建置：

   ```bash
   git tag --sort=-version:refname | grep -Ex 'v[0-9]+(\.[0-9]+){2}'
   git checkout v1.0.0
   ```

   Git 會提到「detached HEAD」，在這裡是正常的。要從原始碼建置時，請留在 `main`。

   不論使用哪種方式，接著都要建立設定檔：

   ```bash
   ./setup.sh
   ```

   `setup.sh` 會建立只有 root 能讀取的 `.env` 檔案，並產生機密。之後隨時可以再執行：已有的內容會保留，只補上缺少的部分。

   看到 `Environment setup completed successfully!` 就表示成功。

2. 在 `/opt/beehive/.env` 設定網址。如果使用者直接連到這台伺服器，並由 Beehive 自動取得憑證：

   ```bash
   WEB_URL="https://beehive.example.com"
   SITE_ADDRESS=beehive.example.com
   CERT_EMAIL="email admin@example.com"
   ```

   `CERT_EMAIL` 裡的 `email` 這個字不能省略。其他情況請見[網址與 HTTPS](#網址與-https)。

3. 檢查設定。檔案可以讀取時，這個指令不會顯示任何內容：

   ```bash
   docker compose config --quiet
   ```

4. 啟動 Beehive。

   **使用預建映像檔時**，請在 `/opt/beehive/.env` 啟用，並填入步驟 1 的版本：

   ```bash
   COMPOSE_FILE=docker-compose.yml:docker-compose.prebuilt.yml
   BEEHIVE_IMAGE_TAG=v1.0.0
   ```

   接著下載並啟動：

   ```bash
   docker compose pull
   docker compose up -d
   ```

   **從原始碼建置時**，第一次需要一段時間：

   ```bash
   docker compose up --build -d
   ```

   使用[已發布的建置快取](#使用已發布的快取從原始碼建置)，第一次建置會比較快。

5. 確認是否成功：

   ```bash
   docker compose ps -a
   docker compose logs --tail 20 migrator
   docker compose logs --tail 20 api
   ```

   - `beehive-migrator` 必須是 `Exited (0)`。它負責建立資料庫，完成後就會結束。
   - 其他容器都必須是 `Up`。
   - API 的記錄出現 `Listening at`，就表示已經可以使用。

   結果不一樣？請見[問題與解決方法](./operations.md#問題與解決方法)。

## 建立第一位平台管理員

> [!WARNING]
> 請立刻完成這一步。在此之前，誰先開啟這個頁面，誰就會成為這台伺服器的平台管理員。

1. 開啟 `https://beehive.example.com/god-mode/`，建立平台管理員。這個頁面用來管理整台伺服器的設定。
2. 開啟 `https://beehive.example.com`，用同一個帳號登入。
3. 建立第一個工作區。建立的人也會是該工作區的平台管理員。
4. 如果從網際網路可以連到這台伺服器：在 `/god-mode/` 的「身分驗證」（Authentication）關閉 **Allow anyone to sign up even without an invite**，這樣只有受邀的人才能註冊。

接著讓其他人加入：

- **沒有 Active Directory**：用電子郵件地址邀請，並選擇角色。請見[開始使用](./getting-started.md)和[角色與權限](./roles-and-permissions.md)。請先設定[郵件](#郵件)。沒有郵件時，可以在「待處理的邀請」逐一複製邀請連結，自行傳給對方。
- **有 Active Directory**：請見 [Active Directory](./active-directory.md)。先設定登入，再選擇群組。啟用群組之前請先看預覽：不在任何已選群組裡的人會失去存取權。

最後，請設定[每天自動備份](./backup-and-restore.md#每天自動備份)。

## 網址與 HTTPS

這些設定都在 `/opt/beehive/.env`。修改之後執行：

```bash
cd /opt/beehive
docker compose up -d
```

只執行 `docker compose restart` 是不夠的，它不會讀取修改後的設定。

### 由 Beehive 自動取得憑證

做法就是上面的步驟 2。Beehive 會向 Let's Encrypt 取得憑證並自動更新。條件是：

- 網域必須指向這台伺服器。
- 從網際網路必須能連到連接埠 80 和 443，而且 `LISTEN_HTTP_PORT` 和 `LISTEN_HTTPS_PORT` 必須維持 80 和 443。

如果從網際網路連不到這台伺服器，請改用您自己的 proxy，搭配公司的憑證。

### 由您自己的 proxy 處理 HTTPS

憑證放在您的 proxy，它再以 HTTP 把要求轉給 Beehive。

1. 在 `.env` 設定對外的網址，並使用只有本機能連線的連接埠：

   ```bash
   WEB_URL="https://beehive.example.com"
   SITE_ADDRESS=:80
   LISTEN_HTTP_PORT=127.0.0.1:8080
   LISTEN_HTTPS_PORT=127.0.0.1:8443
   ```

   如果 proxy 在另一台機器上，請只寫 `8080` 和 `8443`，不要加位址，並且只允許 proxy 連到這兩個連接埠。

2. 設定 proxy。它必須轉送主機名稱和通訊協定、允許 WebSocket（多人同時編輯頁面時需要），並接受上傳。以 nginx 為例：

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

3. 如果您的 proxy 無法傳送 `X-Forwarded-Proto`，請在 `.env` 另外設定 `MINIO_ENDPOINT_SSL=1`。否則上傳檔案的連結會以 `http://` 開頭。
4. 為了讓登入次數的限制依每個人計算，而不是算在 proxy 上，請在 `apps/api/.env` 設定 `NUM_PROXIES=2`，並在 `.env` 把 `TRUSTED_PROXIES` 設為 proxy 來源的位址範圍。proxy 在同一台機器上時，就是 Docker 網路的範圍：

   ```bash
   docker network inspect beehive_default -f '{{range .IPAM.Config}}{{.Subnet}} {{end}}'
   ```

### 只用 HTTP 測試

保留 `SITE_ADDRESS=:80`，並把 `WEB_URL` 設為您在瀏覽器輸入的網址，例如 `http://192.0.2.10`。這樣密碼在傳送時不會加密。

### 連接埠

`LISTEN_HTTP_PORT` 和 `LISTEN_HTTPS_PORT` 是伺服器上的連接埠。如果使用者連的不是 80 或 443，網址也要寫上連接埠：`WEB_URL="http://192.0.2.10:8080"`。

## 郵件

請在 `/god-mode/` 的 **Email** 設定。先用 **Send test email** 測試，再按 **Save changes**。也可以在伺服器上，用已儲存的設定做同樣的測試：

```bash
docker compose exec api python manage.py test_email admin@example.com
```

它會顯示 `Email successfully sent`，或失敗的原因。如果沒有設定寄件者，而郵件伺服器的使用者名稱是電子郵件地址，就用它寄出；否則使用 `no-reply@` 加上您的網域。

## 預建映像檔

每個正式版本都有映像檔，名稱是 `ghcr.io/leoliu5550/beehive-*`。想使用 `main` 的最新狀態時，請從原始碼建置。`/opt/beehive/.env` 裡有兩個相關設定：

| 設定                | 用途                                                                                                                                        |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| `COMPOSE_FILE`      | 設為 `docker-compose.yml:docker-compose.prebuilt.yml`，所有 `docker compose` 指令就會使用預建映像檔。沒有這個設定時，Beehive 會從原始碼建置 |
| `BEEHIVE_IMAGE_TAG` | 正式版本，例如 `v1.0.0`。預設是 `latest`，也就是最新的正式版本                                                                              |

之後只需要 `docker compose pull` 和 `docker compose up -d`，不需要 `--build`。如果下載失敗，指令會顯示錯誤並停止，不會改為自行建置。

> [!IMPORTANT]
> 設定 `COMPOSE_FILE` 之後，Docker Compose 就不會再自動讀取 `docker-compose.override.yml`。如果您有這個檔案，或之後才建立，請把它加在最後面，否則您補充的內容不會生效：
>
> ```bash
> COMPOSE_FILE=docker-compose.yml:docker-compose.prebuilt.yml:docker-compose.override.yml
> ```
>
> 檔案存在時才能列入，否則所有 `docker compose` 指令都會顯示錯誤並停止。

### 讓映像檔與原始碼版本一致

Compose 檔案來自原始碼，所以原始碼和映像檔必須是同一個版本。在伺服器上請不要使用 `latest`，因為它會隨著下一個正式版本改變。每次換到另一個正式版本時，兩者都要改：執行 `git checkout v1.0.0`，並在 `.env` 設定

```bash
BEEHIVE_IMAGE_TAG=v1.0.0
```

如果 `docker compose pull` 找不到標籤，表示這個版本沒有映像檔：請選擇正式版本，或[從原始碼建置](#改回從原始碼建置)。

### 從自行建置改用預建映像檔

資料會保留。請依照[升級](./upgrade.md#升級)的步驟操作，包括備份，並採用其中預建映像檔的做法。如果還沒有夠新的正式版本，請先繼續從原始碼建置。在步驟 5 之前，依上面的說明設定 `COMPOSE_FILE`。

> [!WARNING]
> 用 `main` 建置的伺服器可能比最新的正式版本還新，而較舊的映像檔無法搭配它的資料庫。所以請不要直接啟用 `latest`：升級的步驟 3 會檢查這一點。

### 改回從原始碼建置

資料同樣會保留。請先做一次[備份](./backup-and-restore.md#設定備份)。除非您要還原較舊的備份，否則原始碼的版本必須與映像檔相同，或比它新。

1. 刪除 `.env` 裡的 `COMPOSE_FILE` 這一行。Docker Compose 會恢復自動讀取 `docker-compose.override.yml`，`BEEHIVE_IMAGE_TAG` 則不再有作用。
2. 建置並啟動：

   ```bash
   docker compose up --build -d
   ```

### 使用已發布的快取從原始碼建置

這會盡量下載已經建置好的部分。在 ARM64 上，請在第一個指令前面加上 `BEEHIVE_CACHE_ARCH=arm64`：

```bash
docker compose -f docker-compose.yml -f docker-compose.cache.yml build
docker compose up -d
```

`-f` 也會讓 `docker-compose.override.yml` 不被讀取。在這裡沒有影響，因為第二個指令會再讀取它。只有在您的檔案修改了建置方式時，才需要在第一個指令加上 `-f docker-compose.override.yml`。

### 如果您修改程式碼

請從原始碼建置。您也可以在 GitHub 上的 fork [發布正式版本](./README.md#發布正式版本)，再於 `.env` 設定 `BEEHIVE_IMAGE_REGISTRY=ghcr.io/your-name`，名稱使用小寫。

## 其他設定

在 `/opt/beehive/.env`。修改後執行 `docker compose up -d`。

| 設定                                     | 用途                                                                                                                                          |
| ---------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| `FILE_SIZE_LIMIT`                        | 上傳檔案的大小上限，單位是位元組。預設是 5242880（5 MB）                                                                                      |
| `POSTGRES_PASSWORD`、`RABBITMQ_PASSWORD` | 可以不改；要改的話，**只能在第一次啟動之前**：這兩個服務會一直使用最初的密碼，之後再改，Beehive 就連不上它們。只有其他容器能連到這兩個服務    |
| `DATABASE_URL`、`AMQP_URL`、`REDIS_URL`  | 使用您自己的資料庫、佇列或快取。本文件的備份和還原指令只適用於 Beehive 內附的資料庫                                                           |
| `WORKER_CONCURRENCY`                     | 同時執行的背景工作數量，例如寄送郵件和同步。預設是 2，每一個大約需要 70 MB 記憶體。如果有多個專案與 GitLab 同步時，郵件要等很久才寄出，請調高 |
| `USE_MINIO=0` 和 `AWS_*`                 | 使用您自己的 S3 儲存空間，取代 volume `uploads`                                                                                               |
| `CORS_ALLOWED_ORIGINS`                   | API 接受的瀏覽器來源。預設跟著 `WEB_URL`，需要其他來源時才設定                                                                                |
| `VITE_SOURCE_CODE_URL`                   | 應用程式裡原始碼連結指向的位址。如果您改過程式碼，請設為您的儲存庫，然後從原始碼建置。對預建映像檔沒有作用                                    |

`apps/api/.env` 裡的網址、資料庫和儲存空間設定只供開發使用，`docker-compose.yml` 會用 `.env` 的值取代它們。這個檔案裡真正有作用的是 `SECRET_KEY`，以及 [Active Directory](./active-directory.md) 和 [GitLab](./gitlab-sync.md) 的設定。

要修改 Compose 設定時，請在 `docker-compose.yml` 旁邊建立 `docker-compose.override.yml`。Docker Compose 會自動讀取它，除非設定了 `COMPOSE_FILE`：使用[預建映像檔](#預建映像檔)時，請把它加進去。Git 會忽略它，因此不會妨礙[升級](./upgrade.md)。

## 在個人電腦上減少記憶體用量

如果您要從頭在個人電腦（macOS、Windows 或 Linux）安裝與啟動，請直接看完整的[在個人電腦上使用 Beehive](./personal-computer.md)。

這些設定適合一個人使用。多人使用時 Beehive 會變慢，匯入等背景工作也要排隊等候。

| Beehive 執行中，但沒有人使用      | 記憶體用量（大約） |
| --------------------------------- | ------------------ |
| 安裝後的預設狀態                  | 1.5 GB             |
| 使用以下設定                      | 0.9 GB             |
| 再停止 `admin`、`space` 和 `live` | 0.6 GB             |

使用時會需要更多。最耗記憶體的是建置，使用[預建映像檔](#預建映像檔)就不需要建置。

1. 在 `docker-compose.yml` 旁邊建立 `docker-compose.override.yml`。如果已經有這個檔案，請把以下內容合併進去：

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

   這樣只會有一個 API 程序、一個兼管排程的背景程序，以及較小的資料庫。使用預建映像檔時，這個檔案也必須列在 [`COMPOSE_FILE`](#預建映像檔) 裡。

2. 移除排程的容器，再套用設定：

   ```bash
   docker compose rm -sf beat-worker
   docker compose up -d
   ```

   請不要省略第一個指令。否則舊的容器會和新的排程同時執行，工作就會執行兩次。

要復原時，請刪除這些內容，再執行 `docker compose up -d`。如果檔案裡沒有其他內容，請刪除檔案，並從 `COMPOSE_FILE` 中移除。

### 停止不需要的服務

這一步可以不做：

```bash
docker compose stop admin space live
```

停止 `admin` 後無法使用 `/god-mode/`，停止 `space` 後無法使用公開看板，停止 `live` 後無法多人共同編輯頁面。每次執行 `docker compose up -d`，這三個服務都會再次啟動。

不使用 Beehive 時，可以用 `docker compose stop` 全部停止。這時不會占用記憶體和 CPU，資料也會保留。要繼續使用時，請執行 `docker compose start` 或 `docker compose up -d`。Docker 重新啟動時，已停止的服務也會跟著啟動。
