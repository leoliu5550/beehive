# 升級 Beehive

[English](../upgrade.md) | 繁體中文

指令以 root 執行（`sudo -i`），Beehive 位於 `/opt/beehive`。您需要先建立[備份指令稿](./backup-and-restore.md#設定備份)。

## 升級時會發生什麼事

- 下載或建置期間，舊版本會繼續執行。完成後，您要移除舊的容器並啟動新的容器，新的容器會更新資料庫。從這時起，到 API 準備好為止，沒有人能使用。資料存放在 volume 裡，會保留下來。
- 需要多久，取決於資料庫的大小和這次升級的內容。請選擇沒有人使用的時間。
- 如果必須退回舊版本，備份之後到升級之前輸入的內容會消失。

> [!WARNING]
> 沒有剛做好的備份，就不要升級。少了備份，資料庫無法退回舊版本。

## 升級

1. 閱讀 [CHANGELOG](../../CHANGELOG.md)，從您目前版本的日期看起。以下指令會顯示目前的版本，請記下來：

   ```bash
   cd /opt/beehive
   git log -1 --format='%H %cd'
   ```

   使用[預建映像檔](./install.md#預建映像檔)時，也請記下 `.env` 裡的 `BEEHIVE_IMAGE_TAG`。它是 `latest`，或沒有設定嗎？這時原始碼可能是另一個版本，請改為記下以下指令顯示的版本：

   ```bash
   docker inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' api
   ```

2. 在步驟 3 **之前**備份，因為備份也會記錄版本。看到 `Backup finished:` 才繼續。

   ```bash
   beehive-backup
   ```

3. 取得新版本。

   **從原始碼建置時**，請執行以下指令。只有在您原本位於其他版本時，`git switch main` 才會有作用：

   ```bash
   git switch main
   git pull
   ```

   **使用預建映像檔時**，請選擇正式版本。第二個指令會列出正式版本，最新的在最前面：

   ```bash
   git fetch --tags
   git tag --sort=-version:refname | grep -Ex 'v[0-9]+(\.[0-9]+){2}'
   ```

   確認它沒有比您記下的版本舊。以下指令不應顯示任何內容：

   ```bash
   git log --oneline v1.0.0..0123456789abcdef0123456789abcdef01234567
   ```

   如果列出 commit，表示這個正式版本缺少您已經在使用的內容，請等待更新的版本。沒有顯示任何內容時，就切換過去：

   ```bash
   git checkout v1.0.0
   ```

   接著在 `.env` 設定相同的版本，在這裡是 `BEEHIVE_IMAGE_TAG=v1.0.0`。

   如果 Git 因為 `Your local changes ... would be overwritten` 而停止，請見[如果您改過檔案](#如果您改過檔案)。

4. 補上新的設定。您已經設定的內容會保留：

   ```bash
   ./setup.sh
   ```

   如果它顯示這台機器上的所有使用者都能讀取 `.env` 檔案，請執行它列出的 `chmod` 指令。

   您的版本早於 2026-12-26 嗎？請現在先閱讀[從 2026-12-26 之前的版本升級](#從-2026-12-26-之前的版本升級)。

5. 下載或建置新的映像檔。這段期間 Beehive 會繼續執行。

   **使用預建映像檔：**

   ```bash
   docker compose pull
   ```

   **從原始碼建置**，也可以使用[已發布的快取](./install.md#使用已發布的快取從原始碼建置)：

   ```bash
   docker compose build
   ```

   成功才能繼續。如果失敗，請見[如果下載或建置失敗](#如果下載或建置失敗)。

6. 移除舊的容器，再啟動新的容器。資料會保留：

   ```bash
   docker compose down --remove-orphans &&
     docker compose up -d
   ```

   > [!WARNING]
   > 請不要省略 `docker compose down --remove-orphans`，也絕對不要加上 `-v`。少了這個指令，舊的資料庫容器可能會繼續執行，和新的容器同時使用同一批檔案，因而毀損資料庫。`-v` 則會刪除所有資料。

7. 查看資料庫的更新過程。migrator 完成後，這個指令會自己結束：

   ```bash
   docker compose logs -f migrator
   ```

8. 確認結果：

   ```bash
   docker compose ps -a
   docker compose logs --tail 20 api
   ```

   - `beehive-migrator` 必須是 `Exited (0)`，其他都是 `Up`。
   - API 的記錄最後會出現 `Listening at` 和 `Booting worker`。
   - 登入，並開啟一個工作項目和一個附件。

9. 一切正常之後，清除舊版本留下的檔案。請見[磁碟空間](./operations.md#磁碟空間)。

## 從 2026-12-26 之前的版本升級

從 2026-12-26 起，Docker 裡的名稱開頭由 `plane-` 改為 `beehive-`：`plane-db` 現在是 `beehive-db`，其他依此類推。存放資料的 volume 名稱不變。從較舊的版本升級時，需要注意一次以下事項。2026-12-26 當天的版本兩種名稱都有可能：如果在步驟 6 之前，`docker ps -a` 顯示名為 `plane-db` 的容器，就適用本節。

- **設定：**`./setup.sh` 會修改 `.env` 檔案裡的主機名稱。資料庫和佇列的使用者名稱、密碼和名稱都維持原樣，即使是 `plane` 也一樣。只有在您曾經從 `.env` 刪除 `POSTGRES_DB` 或其他這類設定時，才需要補上，值為 `plane`，因為預設值現在是 `beehive`。
- **您自己的檔案：**在步驟 5 之前，請修改 `docker-compose.override.yml`（如果有的話），以及您自己的指令稿和監控裡的舊名稱。
- **步驟 6** 會移除使用舊名稱的舊容器。請不要用其他方式啟動新版本。
- **等待中的工作會消失：**佇列會從空的開始。當時還在等待的電子郵件和其他工作不會執行。
- **備份：**已安裝的指令稿會尋找舊名稱，從此會失敗。步驟 8 之後，請用[設定備份](./backup-and-restore.md#設定備份)的步驟 1 安裝新的指令稿。如果您改過 `APP_DIR`、`BACKUP_DIR` 或 `KEEP_DAYS`，請再改一次，然後做一次備份。

### 回到 2026-12-26 之前的版本

適用於[退回之前的版本](#退回之前的版本)、[還原](./backup-and-restore.md#在同一台伺服器上還原)這種版本的備份，以及建置失敗後留在舊版本。這些版本沒有預建映像檔，請[從原始碼建置](./install.md#改回從原始碼建置)。如果在 `git checkout` 之後，`grep plane-db docker-compose.yml` 找得到內容，就適用本節。

1. 執行 `git checkout` 之後、啟動任何服務之前，把設定改回舊名稱。`docker-compose.override.yml` 也要改回來：

   ```bash
   cd /opt/beehive
   sed -i.old -E \
     -e '/^(POSTGRES_HOST|REDIS_HOST|RABBITMQ_HOST|AWS_S3_ENDPOINT_URL|DATABASE_URL|REDIS_URL|AMQP_URL)=/ s~([=/@].?)beehive-(db|redis|mq|minio)([^a-z0-9.-]|$)~\1plane-\2\3~' \
     -e '/^AWS_S3_ENDPOINT_URL=/ s~([=/@].?)beehive-object-storage([^a-z0-9.-]|$)~\1plane-minio\2~' \
     .env apps/api/.env apps/live/.env
   rm .env.old apps/api/.env.old apps/live/.env.old
   ```

   在[新伺服器](./backup-and-restore.md#搬到另一台伺服器或在新機器上還原)上請略過這一步：備份裡的設定本來就是舊名稱。

2. 在還原的指令中，把 `beehive-db` 改寫成 `plane-db`，把 `beehive-object-storage` 改寫成 `plane-minio`。

新的備份指令稿也能搭配舊名稱使用。之後再換到較新的版本時，或把舊備份的 `.env` 檔案放進較新的版本時，請在啟動之前執行 `./setup.sh`，它會修改名稱。

## 如果您改過檔案

您修改過 Beehive 的檔案時，`git pull` 和 `git checkout` 會這樣處理：

| 這次升級也改了同一個檔案嗎？ | 結果                                        |
| ---------------------------- | ------------------------------------------- |
| 沒有                         | 您的修改會保留                              |
| 有                           | Git 會停止並顯示 `Aborting`，什麼都不會更新 |

`.env` 檔案和 `docker-compose.override.yml` 不受影響，因為 Git 會忽略它們。

1. 查看您改了什麼，並存到資料夾以外的地方：

   ```bash
   git status --short
   git diff > /root/my-changes.patch
   ```

2. 先把修改收起來，再重做升級的步驟 3：

   ```bash
   git stash
   ```

3. 把仍然需要的修改移到 `.env` 或 `docker-compose.override.yml`，下次就不會再發生。原本的內容在 `/root/my-changes.patch`。

## 如果升級失敗

請先保存訊息，方便您自己和協助您的人查看：

```bash
docker compose ps -a > /root/upgrade-status.txt
docker compose logs --no-color --tail 200 migrator api > /root/upgrade-logs.txt
```

### 如果下載或建置失敗

資料沒有任何改變，舊版本仍在執行。原因通常是無法連上網際網路、映像檔標籤不對，或建置時記憶體不足：請見[問題與解決方法](./operations.md#問題與解決方法)，然後重做步驟 5。

如果想暫時留在舊版本，原始碼也要切換回去，使用您記下的版本。否則下次執行 `docker compose up` 會用到新的 Compose 檔案。如果那個版本早於 2026-12-26，[設定裡的名稱](#回到-2026-12-26-之前的版本)也要改回來：

```bash
git checkout 0123456789abcdef0123456789abcdef01234567
```

使用預建映像檔時，也請把 `.env` 裡的 `BEEHIVE_IMAGE_TAG` 改回您記下的值。如果您這次正要改用預建映像檔，則請改為刪除 `.env` 裡的 `COMPOSE_FILE`。

### 如果 migrator 失敗

`beehive-migrator` 顯示 `Exited (1)`，API 則停在 `Waiting for database migrations to complete...`。

如果它是 `Up`，而且記錄不斷出現 `Database unavailable`，就不是失敗，而是在等待資料庫。請見[問題與解決方法](./operations.md#migrator-一直等待或失敗)。

1. 看 `docker compose logs migrator` 的最後幾行。
2. 請不要在資料庫裡自行嘗試修改。請[退回之前的版本](#退回之前的版本)，並[回報問題](https://github.com/leoliu5550/beehive/issues/new/choose)，內容不要包含機密。

## 退回之前的版本

> [!WARNING]
> 只把原始碼或映像檔標籤切換回去是不夠的：舊版本無法搭配已更新的資料庫。您需要步驟 2 的備份。備份之後輸入的內容會消失。

1. 選擇升級之前的備份：`cat /var/backups/beehive/*/commit.txt` 會顯示各備份的版本。
2. 依照[在同一台伺服器上還原](./backup-and-restore.md#在同一台伺服器上還原)的步驟操作：這會移除新版本的容器，並退回原始碼、映像檔和資料庫。上傳的檔案不受影響，所以可以略過步驟 7。那個版本早於 2026-12-26 嗎？請先看[這兩項差異](#回到-2026-12-26-之前的版本)。

之後可以用上面同樣的方式再次升級。如果失敗的那個版本還沒有修正，請等待更新的版本。
