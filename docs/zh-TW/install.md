# 在伺服器上安裝 Beehive

[English](../install.md) | 繁體中文

Beehive 可以直接使用 GHCR 上預建的多架構映像檔啟動（`ghcr.io/leoliu5550/beehive-*`，免本機編譯），也可以複製（clone）儲存庫後由 Docker 從原始碼建置。

接下來：[備份與還原](./backup-and-restore.md) · [升級](./upgrade.md) · [日常維運](./operations.md)

## 開始之前

| 需要準備                                                                                                    | 說明                                                                                                    |
| ----------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| 一台 Linux 伺服器，已安裝 [Docker Engine](https://docs.docker.com/engine/install/)（含 Compose 外掛）和 Git | 不需要 Node.js                                                                                          |
| 4–8 GB 記憶體（預建映像）或 8–12 GB（本機建置）                                                             | 使用預建映像只需 2–4 vCPU / 4–8 GB RAM 即可穩跑；在伺服器上自行建置則建議 8–12 GB RAM（搭配 4 GB swap） |
| 安裝與升級時能連上網際網路                                                                                  | 用來從 GHCR 拉取映像檔，或在本機建置時下載套件                                                          |
| 兩個未使用的連接埠，通常是 80 和 443                                                                        | 也可以改用[其他連接埠](#連接埠)                                                                         |
| 足夠放映像檔、上傳檔案和[備份](./backup-and-restore.md)的磁碟空間                                           | `docker system df` 會顯示 Docker 用了多少                                                               |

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

1. 取得原始碼並建立設定檔：

   ```bash
   cd /opt
   git clone https://github.com/leoliu5550/beehive.git
   cd /opt/beehive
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

4. 啟動 Beehive。可選擇**拉取 GHCR 預建映像（最快、最省記憶體）**或**從原始碼本機建置**：

   **使用 GHCR 預建映像（正式機推薦）：**

   ```bash
   docker compose -f docker-compose.yml -f docker-compose.prebuilt.yml pull
   docker compose -f docker-compose.yml -f docker-compose.prebuilt.yml up -d
   ```

   如果想鎖定特定版本而非 `latest`，可在 `.env` 或指令前設定 `BEEHIVE_IMAGE_TAG=v1.5.2`（或 `sha-abc1234`）。

   **或從原始碼本機建置：**

   ```bash
   docker compose up --build -d
   ```

   若要在全新機器本機建置並複用 GHCR 的 BuildKit 快取以大幅縮短時間，可加上 `-f docker-compose.cache.yml`（ARM64 機器請加 `BEEHIVE_CACHE_ARCH=arm64`）：

   ```bash
   docker compose -f docker-compose.yml -f docker-compose.cache.yml up --build -d
   ```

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

## 其他設定

在 `/opt/beehive/.env`。修改後執行 `docker compose up -d`。

| 設定                                     | 用途                                                                                                                                       |
| ---------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| `FILE_SIZE_LIMIT`                        | 上傳檔案的大小上限，單位是位元組。預設是 5242880（5 MB）                                                                                   |
| `POSTGRES_PASSWORD`、`RABBITMQ_PASSWORD` | 可以不改；要改的話，**只能在第一次啟動之前**：這兩個服務會一直使用最初的密碼，之後再改，Beehive 就連不上它們。只有其他容器能連到這兩個服務 |
| `DATABASE_URL`、`AMQP_URL`、`REDIS_URL`  | 使用您自己的資料庫、佇列或快取。本文件的備份和還原指令只適用於 Beehive 內附的資料庫                                                        |
| `USE_MINIO=0` 和 `AWS_*`                 | 使用您自己的 S3 儲存空間，取代 volume `uploads`                                                                                            |
| `CORS_ALLOWED_ORIGINS`                   | API 接受的瀏覽器來源。預設跟著 `WEB_URL`，需要其他來源時才設定                                                                             |
| `VITE_SOURCE_CODE_URL`                   | 應用程式裡原始碼連結指向的位址。如果您改過程式碼，請設為您的儲存庫，然後重新建置                                                           |

`apps/api/.env` 裡的網址、資料庫和儲存空間設定只供開發使用，`docker-compose.yml` 會用 `.env` 的值取代它們。這個檔案裡真正有作用的是 `SECRET_KEY`，以及 [Active Directory](./active-directory.md) 和 [GitLab](./gitlab-sync.md) 的設定。

要修改 Compose 設定時，請在 `docker-compose.yml` 旁邊建立 `docker-compose.override.yml`。Docker Compose 會自動讀取它，Git 則會忽略它，因此不會妨礙[升級](./upgrade.md)。
