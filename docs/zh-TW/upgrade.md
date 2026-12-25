# 升級 Beehive

[English](../upgrade.md) | 繁體中文

指令以 root 執行（`sudo -i`），Beehive 位於 `/opt/beehive`。您需要先建立[備份指令稿](./backup-and-restore.md#設定備份)。

## 升級時會發生什麼事

- 建置期間，舊版本會繼續執行。建置完成後會更換容器並更新資料庫。從這時起，到 API 準備好為止，沒有人能使用。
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

2. 在 `git pull` **之前**備份，因為備份也會記錄版本。看到 `Backup finished:` 才繼續。

   ```bash
   beehive-backup
   ```

3. 取得新版本。只有在您曾經退回舊版本時，`git switch main` 才會有作用：

   ```bash
   git switch main
   git pull
   ```

   如果因為 `Your local changes ... would be overwritten` 而停止，請見[如果您改過檔案](#如果您改過檔案)。

4. 補上新的設定。您已經設定的內容會保留：

   ```bash
   ./setup.sh
   ```

   如果它顯示這台機器上的所有使用者都能讀取 `.env` 檔案，請執行它列出的 `chmod` 指令。

5. 建置並啟動：

   ```bash
   docker compose up --build -d
   ```

   建置失敗時，舊版本會繼續執行。請見[如果建置失敗](#如果建置失敗)。

6. 查看資料庫的更新過程。migrator 完成後，這個指令會自己結束：

   ```bash
   docker compose logs -f migrator
   ```

7. 確認結果：

   ```bash
   docker compose ps -a
   docker compose logs --tail 20 api
   ```

   - `plane-migrator` 必須是 `Exited (0)`，其他都是 `Up`。
   - API 的記錄最後會出現 `Listening at` 和 `Booting worker`。
   - 登入，並開啟一個工作項目和一個附件。

8. 一切正常之後，清除舊版本留下的檔案。請見[磁碟空間](./operations.md#磁碟空間)。

## 如果您改過檔案

您修改過 Beehive 的檔案時，`git pull` 會這樣處理：

| 這次升級也改了同一個檔案嗎？ | 結果                                               |
| ---------------------------- | -------------------------------------------------- |
| 沒有                         | 您的修改會保留                                     |
| 有                           | `git pull` 會停止並顯示 `Aborting`，什麼都不會更新 |

`.env` 檔案和 `docker-compose.override.yml` 不受影響，因為 Git 會忽略它們。

1. 查看您改了什麼，並存到資料夾以外的地方：

   ```bash
   git status --short
   git diff > /root/my-changes.patch
   ```

2. 先把修改收起來，再更新：

   ```bash
   git stash
   git pull
   ```

3. 把仍然需要的修改移到 `.env` 或 `docker-compose.override.yml`，下次就不會再發生。原本的內容在 `/root/my-changes.patch`。

## 如果升級失敗

請先保存訊息，方便您自己和協助您的人查看：

```bash
docker compose ps -a > /root/upgrade-status.txt
docker compose logs --no-color --tail 200 migrator api > /root/upgrade-logs.txt
```

### 如果建置失敗

資料沒有任何改變，舊版本仍在執行。原因通常是記憶體不足或無法連上網際網路：請見[問題與解決方法](./operations.md#問題與解決方法)，然後重做步驟 5。

如果想暫時留在舊版本，原始碼也要切換回去，使用您記下的版本。否則下次執行 `docker compose up` 會用到新的 Compose 檔案：

```bash
git checkout 0123456789abcdef0123456789abcdef01234567
```

### 如果 migrator 失敗

`plane-migrator` 顯示 `Exited (1)`，API 則停在 `Waiting for database migrations to complete...`。

如果它是 `Up`，而且記錄不斷出現 `Database unavailable`，就不是失敗，而是在等待資料庫。請見[問題與解決方法](./operations.md#migrator-一直等待或失敗)。

1. 看 `docker compose logs migrator` 的最後幾行。
2. 請不要在資料庫裡自行嘗試修改。請[退回之前的版本](#退回之前的版本)，並[回報問題](https://github.com/leoliu5550/beehive/issues/new/choose)，內容不要包含機密。

## 退回之前的版本

> [!WARNING]
> 只把原始碼切換回去是不夠的：舊版本無法搭配已更新的資料庫。您需要步驟 2 的備份。備份之後輸入的內容會消失。

1. 選擇升級之前的備份：`cat /var/backups/beehive/*/commit.txt` 會顯示各備份的版本。
2. 依照[在同一台伺服器上還原](./backup-and-restore.md#在同一台伺服器上還原)的步驟操作，原始碼和資料庫都會退回。上傳的檔案不受影響，所以可以略過步驟 7。

之後可以用上面同樣的方式再次升級。如果失敗的那個版本還沒有修正，請等待更新的版本。
