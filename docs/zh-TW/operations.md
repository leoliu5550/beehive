# 日常維運

[English](../operations.md) | 繁體中文

指令以 root 執行（`sudo -i`），並且要在 Beehive 的資料夾裡：

```bash
cd /opt/beehive
```

> [!WARNING]
> **以下指令可能刪除您的所有資料，絕對不要執行：**
>
> | 指令                                                      | 原因                                                                                                     |
> | --------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
> | `docker compose down -v`                                  | `-v` 會刪除 volume，也就是資料庫和所有上傳的檔案                                                         |
> | `docker volume prune -a`、`docker system prune --volumes` | 會刪除沒有容器使用的 volume。執行過 `docker compose down` 或啟動失敗之後，其中可能就有 Beehive 的 volume |
> | `docker volume rm beehive_...`                            | 會立刻刪除這個 volume                                                                                    |
>
> 刪除後無法復原，只能靠[備份](./backup-and-restore.md)。

## 狀態與記錄

```bash
docker compose ps -a
```

| 服務                                                                  | 容器                     | 用途                                       | 正常狀態     |
| --------------------------------------------------------------------- | ------------------------ | ------------------------------------------ | ------------ |
| `proxy`                                                               | `proxy`                  | 接收所有要求，處理 HTTPS                   | `Up`         |
| `web`、`admin`、`space`                                               | 名稱相同                 | 主要應用程式、`/god-mode/`、公開看板       | `Up`         |
| `api`                                                                 | `api`                    | 後端伺服器                                 | `Up`         |
| `live`                                                                | `beehive-live`           | 多人同時編輯頁面                           | `Up`         |
| `worker`、`beat-worker`                                               | `bgworker`、`beatworker` | 寄信、同步和其他背景工作；定時啟動這些工作 | `Up`         |
| `migrator`                                                            | `beehive-migrator`       | 每次啟動時更新資料庫，然後結束             | `Exited (0)` |
| `beehive-db`、`beehive-redis`、`beehive-mq`、`beehive-object-storage` | 名稱相同                 | 資料庫、快取、佇列、上傳的檔案             | `Up`         |

指令使用第一欄的名稱。查看某個服務的記錄，這裡先顯示最後 100 行，再持續顯示新的內容（按 Ctrl+C 結束）：

```bash
docker compose logs --tail 100 -f api
```

## 啟動、停止、重新啟動

| 要做的事                     | 指令                         |
| ---------------------------- | ---------------------------- |
| 重新啟動一個服務             | `docker compose restart api` |
| 全部停止，資料會保留         | `docker compose stop`        |
| 再次啟動，或套用修改後的設定 | `docker compose up -d`       |

伺服器重新開機時，Beehive 會隨 Docker 自動啟動，即使您之前停止了它。

## 磁碟空間

查看空間用在哪裡：

```bash
df -h
docker system df
du -sh /var/backups/beehive
```

每次升級都會留下舊的映像檔和建置快取。以下指令會清除它們，不會動到資料：

```bash
docker image prune -f
docker builder prune -f --filter until=168h
```

第一個指令刪除沒有名稱的映像檔，第二個刪除 7 天內沒有用到的建置快取。兩者都會影響這台機器上的整個 Docker，不只是 Beehive。下一次建置可能會比較久。

預建映像檔有名稱，所以第一個指令會留下舊版本的映像檔。以下指令會刪除沒有容器使用的 Beehive 映像檔。請在 Beehive 執行中時使用：

```bash
docker image prune -a -f --filter label=org.opencontainers.image.source=https://github.com/leoliu5550/beehive
```

另外請留意：

- 還原後留下的**舊資料庫**。不再需要 `beehive_old` 時可以刪除，請見[還原的步驟 10](./backup-and-restore.md#在同一台伺服器上還原)。以下指令會列出所有資料庫和大小：

  ```bash
  docker compose exec -T beehive-db sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "SELECT datname, pg_size_pretty(pg_database_size(datname)) FROM pg_database"'
  ```

- 容器的**記錄**。`docker-compose.yml` 限制每個容器最多保留 30 MB（3 個檔案，每個 10 MB），更舊的訊息會被刪除。這個限制只對新建立的容器有效：2027-01-02 之前的版本所建立的容器，會在下次[升級](./upgrade.md#升級)重新建立之後套用。想保留更多記錄時，請在 `docker-compose.override.yml` 為該服務設定 `logging`，請見 Docker 文件的 [Configure logging drivers](https://docs.docker.com/engine/logging/configure/)。

## 憑證

由 Beehive 自動取得的憑證會自動更新。以下指令會顯示有效期限：

```bash
echo | openssl s_client -connect beehive.example.com:443 -servername beehive.example.com 2>/dev/null | openssl x509 -noout -dates
```

如果無法取得憑證，原因會在 `docker compose logs proxy`。通常是網域沒有指向這台伺服器，或從網際網路連不到連接埠 80 或 443。如果憑證在您自己的 proxy 上，請在那裡更新。

## 問題與解決方法

### 出現「port is already allocated」或「address already in use」

有其他程式正在使用連接埠 80 或 443。以下指令會顯示是哪一個：

```bash
ss -ltnp 'sport = :80 or sport = :443'
```

請停止該程式，或讓 Beehive 使用[其他連接埠](./install.md#連接埠)。

### 建置中斷，出現「Killed」、exit code 137 或「heap out of memory」

記憶體不足。逐一建置各個部分，同時需要的記憶體會比較少：

```bash
for part in api web admin space live proxy; do docker compose build "$part" || break; done
docker compose build
```

然後從中斷的地方繼續。如果是[升級](./upgrade.md#升級)，就是步驟 6，它會先移除舊的容器。其他情況請執行 `docker compose up -d`。

如果仍然失敗，請增加記憶體或 swap，或[改用預建映像檔](./install.md#從自行建置改用預建映像檔)，就不需要建置。

### 無法下載預建映像檔

這時不會改為自行建置，正在執行的服務也會繼續執行。

- `not found` 或 `manifest unknown`：沒有標籤是 `BEEHIVE_IMAGE_TAG` 的映像檔。只有正式版本才有映像檔，`main` 沒有。新的正式版本大約需要一小時才會有映像檔。請見[讓映像檔與原始碼版本一致](./install.md#讓映像檔與原始碼版本一致)。
- `no such file or directory` 加上 Compose 檔案的名稱：`.env` 裡的 `COMPOSE_FILE` 列出了不存在的檔案。如果缺少的是 `docker-compose.prebuilt.yml`，表示原始碼早於 2027-01-01，只能[自行建置](./install.md#改回從原始碼建置)。
- 其他情況通常是伺服器的網路問題。它必須能連到 `ghcr.io`。

### 修改 `docker-compose.override.yml` 沒有作用

使用預建映像檔時，這個檔案必須列在 `COMPOSE_FILE` 裡：請見[預建映像檔](./install.md#預建映像檔)。

### 無法開啟頁面

1. 用 `docker compose ps -a` 確認 `proxy` 是否為 `Up`。如果不是，請看 `docker compose logs proxy`。
2. 在伺服器本機上有回應嗎？如果您使用其他連接埠，請取代 80：

   ```bash
   curl -I http://127.0.0.1:80
   ```

   只要出現以 `HTTP/` 開頭的回應，就表示連得到 Beehive。接著請檢查網域、防火牆或您自己的 proxy。

3. 頁面可以開啟，但顯示「Beehive 未能正常啟動」：API 還沒有準備好。請看 `docker compose logs --tail 50 api`。如果出現 `Waiting for database migrations to complete...`，請檢查 migrator。

### migrator 一直等待，或失敗

請看 `docker compose logs migrator`：

- 不斷出現 `Database unavailable, trying again`：它正在等待資料庫，連上後會自動繼續。第一次啟動或當機之後，等待一段時間是正常的。如果一直沒有結束，原因就在同一則訊息裡，`docker compose logs beehive-db` 則有更多內容。`password authentication failed` 表示第一次啟動之後改過 `POSTGRES_PASSWORD`：請改回原本的密碼，再執行 `docker compose up -d`。
- 升級之後 `beehive-migrator` 是 `Exited (1)`：請見[如果 migrator 失敗](./upgrade.md#如果-migrator-失敗)。

### 登入後，瀏覽器跳到錯誤的網址

`.env` 裡的 `WEB_URL` 不正確。它必須和使用者輸入的網址完全一樣：包含 `https://` 或 `http://`；連接埠不是 80 或 443 時要寫上；最後不要加斜線。修改後執行 `docker compose up -d`。電子郵件裡的連結也使用這個網址。

### 無法上傳檔案

| 情況                         | 處理方式                                                                                                                                                        |
| ---------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 只有大檔案失敗（狀態碼 413） | 調高 `.env` 裡的 `FILE_SIZE_LIMIT`，再執行 `docker compose up -d`。您自己的 proxy 另有上限                                                                      |
| 全部失敗，而且頁面使用 HTTPS | 您的 proxy 必須傳送 `X-Forwarded-Proto`，或設定 `MINIO_ENDPOINT_SSL=1`。請見[由您自己的 proxy 處理 HTTPS](./install.md#由您自己的-proxy-處理-https)             |
| 全部失敗                     | 您的 proxy 必須轉送主機名稱。請查看 `docker compose ps beehive-object-storage` 和 `docker compose logs beehive-object-storage`，並確認[磁碟](#磁碟空間)是否已滿 |

### 收不到電子郵件

請執行[郵件](./install.md#郵件)一節的測試。如果測試成功，請看 `docker compose logs worker`。

### 忘記平台管理員的密碼

1. 如果不記得電子郵件地址，以下指令會列出可以登入 `/god-mode/` 的平台管理員：

   ```bash
   docker compose exec -T beehive-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT u.email FROM instance_admins a JOIN users u ON u.id = a.user_id"'
   ```

2. 設定新密碼。它會要求輸入兩次，輸入時不會顯示任何內容：

   ```bash
   docker compose exec api python manage.py reset_password admin@example.com
   ```

   出現 `User password updated successfully` 就表示成功。太容易猜到的密碼會被拒絕。

使用 Active Directory 登入時，這個密碼只能用在 `/god-mode/`。其他人的密碼都要在目錄裡修改。

### 取得協助

請用[安裝與升級問題的表單](https://github.com/leoliu5550/beehive/issues/new/choose)回報。所有人都看得到內容。

> [!IMPORTANT]
> 絕對不要張貼 `.env` 檔案或 `docker compose config` 的輸出，兩者都包含機密。請移除記錄中的主機名稱、姓名和電子郵件地址。
