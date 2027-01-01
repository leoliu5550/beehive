# 備份與還原

[English](../backup-and-restore.md) | 繁體中文

備份有三個部分，缺一不可：**資料庫**、**上傳的檔案**，以及包含 `SECRET_KEY` 的**設定檔**。本頁的指令稿會一次全部備份。

指令以 root 執行（`sudo -i`），Beehive 位於 `/opt/beehive`。使用 Mac 時，請先閱讀[在 Mac 上](#在-mac-上)。這些指令適用於 Beehive 內附的資料庫和儲存空間，不適用於您自己架設的服務。

## 設定備份

1. 建立指令稿。請複製整個區塊：

   ```bash
   cat > "${SCRIPT:-/usr/local/sbin/beehive-backup}" <<'EOF'
   #!/usr/bin/env bash
   # Backs up Beehive: the database, the uploaded files and the settings.
   set -euo pipefail
   umask 077

   APP_DIR=/opt/beehive
   BACKUP_DIR=/var/backups/beehive
   KEEP_DAYS=14
   if [ "$(uname)" = Darwin ]; then
     # On a Mac
     APP_DIR=$HOME/beehive
     BACKUP_DIR=$HOME/beehive-backups
     export COPYFILE_DISABLE=1
   fi

   cd "$APP_DIR"
   mkdir -p "$BACKUP_DIR"

   # One backup at a time. The lock names the process that holds it, so one left by a crash does not count
   lock="$BACKUP_DIR/.lock"
   if [ -L "$lock" ] && ! ps -p "$(readlink "$lock")" -o command= | grep -q beehive-backup; then rm -f "$lock"; fi
   ln -s "$$" "$lock" 2> /dev/null || { echo "Another backup is running." >&2; exit 1; }
   work=
   trap 'rm -rf "$work" "$lock"' EXIT

   # Left over if the machine went down during a backup
   rm -rf "$BACKUP_DIR"/.unfinished-*

   # The second keeps two backups in a row from getting the same name
   sleep 1
   name=$(date +%Y-%m-%d_%H%M%S)
   work="$BACKUP_DIR/.unfinished-$name"
   mkdir "$work"
   trap 'echo "BACKUP FAILED at line $LINENO. Older backups were kept." >&2' ERR

   # The version that belongs to this backup. Prebuilt images name theirs, also with the tag latest
   commit=$(docker container inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' api 2> /dev/null || true)
   [ -n "$commit" ] || commit=$(git -c safe.directory='*' rev-parse HEAD)
   echo "$commit" > "$work/commit.txt"

   # The settings, with SECRET_KEY and the passwords
   settings=(.env apps/*/.env)
   if [ -f docker-compose.override.yml ]; then settings+=(docker-compose.override.yml); fi
   tar czf "$work/settings.tar.gz" "${settings[@]}"

   # Older versions have other names
   db=beehive-db storage_service=beehive-object-storage
   if docker compose config --services | grep -x plane-db > /dev/null; then
     db=plane-db storage_service=plane-minio
   elif docker compose config --services | grep -x beehive-minio > /dev/null; then
     storage_service=beehive-minio
   fi

   # The database, then read the whole dump once to see that it is complete
   docker compose exec -T "$db" sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > "$work/database.dump"
   docker compose exec -T "$db" pg_restore -f /dev/null < "$work/database.dump"

   # The uploaded files, after the database, so that no file is missing that the database knows
   storage=$(docker compose ps -aq "$storage_service")
   [ -n "$storage" ] || { echo "The $storage_service container does not exist." >&2; false; }
   image=$(docker compose config --images "$db")
   docker run --rm --network none --volumes-from "$storage:ro" "$image" \
     tar czf - -C /export --exclude ./.minio.sys/tmp . > "$work/files.tar.gz"
   gzip -t "$work/files.tar.gz"

   checksum=sha256sum
   command -v sha256sum > /dev/null || checksum="shasum -a 256"
   (cd "$work" && $checksum commit.txt settings.tar.gz database.dump files.tar.gz > SHA256SUMS)
   mv "$work" "$BACKUP_DIR/$name"

   # Only reached when everything above worked
   find "$BACKUP_DIR" -mindepth 1 -maxdepth 1 -type d -name '20??-??-??_??????' \
     -mtime "+$KEEP_DAYS" -exec rm -rf {} +
   echo "Backup finished: $BACKUP_DIR/$name"
   EOF
   chmod 755 "${SCRIPT:-/usr/local/sbin/beehive-backup}"
   ```

   `APP_DIR` 是 Beehive 的資料夾，`BACKUP_DIR` 是備份存放的位置，`KEEP_DAYS` 是保留天數。需要時請直接在指令稿裡修改。

2. 執行一次備份：

   ```bash
   beehive-backup
   ```

   最後一行是 `Backup finished:` 加上資料夾路徑，就表示成功，例如 `/var/backups/beehive/2026-12-25_023000`。

| 資料夾中的檔案    | 內容                                        |
| ----------------- | ------------------------------------------- |
| `database.dump`   | 資料庫                                      |
| `files.tar.gz`    | 上傳的檔案                                  |
| `settings.tar.gz` | `.env` 檔案和 `docker-compose.override.yml` |
| `commit.txt`      | 這份備份對應的 Beehive 版本                 |
| `SHA256SUMS`      | 檢查碼，用來發現檔案損壞                    |

> [!WARNING]
> 備份裡有密碼和您的所有資料。只有 root 能讀取這個資料夾，每一份複本也請同樣保護。

如果您透過 `docker-compose.override.yml` 掛載了 `/opt/beehive` 以外的憑證或其他檔案，備份不會包含它們，請自行複製。

### 使用中備份，還是停止後備份？

| Beehive 的狀態     | 結果                                                                                                                                                                               |
| ------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 使用中（一般情況） | 資料庫會保存某一個時間點的完整狀態。檔案在資料庫之後才備份，所以可能比資料庫記錄的多幾個，這沒有影響。如果剛好有檔案在這時被永久刪除，備份可能會失敗；它會顯示失敗，再執行一次即可 |
| 暫停使用           | 資料庫和檔案完全一致                                                                                                                                                               |

需要完全一致時，請在備份期間暫停使用。容器必須存在，資料庫也必須在執行：

```bash
cd /opt/beehive
docker compose stop proxy live api worker beat-worker
beehive-backup
docker compose up -d
```

## 每天自動備份

1. 建立排程，每天凌晨 2:30 執行：

   ```bash
   cat > /etc/cron.d/beehive-backup <<'EOF'
   PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
   30 2 * * * root /usr/local/sbin/beehive-backup >> /var/log/beehive-backup.log 2>&1
   EOF
   ```

2. 隔天請查看結果，之後也請不時檢查：

   ```bash
   tail -n 5 /var/log/beehive-backup.log
   ls -l /var/backups/beehive
   ```

只有在新的備份成功之後，才會刪除超過 `KEEP_DAYS` 天的舊備份。備份失敗時，記錄會顯示 `BACKUP FAILED`，未完成的備份會被移除，舊的備份全部保留。

> [!IMPORTANT]
> 備份失敗時不會通知任何人。請把這份記錄，或最新備份資料夾的時間，納入您的監控。

## 複製到另一台機器

備份如果和資料放在同一顆磁碟，磁碟故障時就沒有用。例如用 `rsync` 透過 SSH 複製：

```bash
rsync -a --exclude '.*' /var/backups/beehive/ backup@backup.example.com:beehive/
```

在那台機器上可以這樣檢查複本是否完整，每一行都必須以 `OK` 結尾：

```bash
cd beehive/2026-12-25_023000
sha256sum -c SHA256SUMS
```

指令稿在備份時已經完整讀過一次資料庫備份。真正的證明是實際還原：請不時在[另一台機器](#搬到另一台伺服器或在新機器上還原)上試一次。

## 在同一台伺服器上還原

備份之後輸入的內容都會消失。還原期間沒有人能使用。

> [!WARNING]
> 請不要像舊的說明那樣，用 `pg_restore --clean` 還原到使用中的資料庫。如果備份比上一次升級更早，新版本的資料表會留下來，部分資料不會還原，而且下次升級會因 `already exists` 而失敗。以下步驟會還原到新的資料庫，並保留舊的資料庫，直到您確認結果無誤。

1. 選擇備份並檢查。所有步驟都請在同一個終端機執行，因為都會用到 `BACKUP`：

   ```bash
   BACKUP=/var/backups/beehive/2026-12-25_023000
   (cd "$BACKUP" && sha256sum -c SHA256SUMS)
   ```

   使用預建映像檔時，也請記下目前執行的版本，[取消還原](#取消還原)時會用到：

   ```bash
   docker inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' api
   ```

2. 移除所有容器，讓資料庫沒有人使用。只要不加上 `-v`，資料就會保留：

   ```bash
   cd /opt/beehive
   docker compose down --remove-orphans
   ```

   在這裡只用 `docker compose stop` 是不夠的：其他版本的資料庫容器可能會再次啟動，並毀損資料。

3. 切換到備份的版本。如果就是目前的版本，可以略過：

   ```bash
   git checkout "$(cat "$BACKUP/commit.txt")"
   ```

   Git 會提到「detached HEAD」，在這裡是正常的。如果因為本機有修改而停止，請見[升級](./upgrade.md#如果您改過檔案)。如果 Git 找不到這個版本，請執行 `git fetch` 再試一次。

   **使用預建映像檔時**，請不要略過這一步。執行 `git checkout` 之後，請把映像檔標籤設為相同的版本，並立刻下載。備份記錄的是 commit，不是正式版本的名稱，但每個正式版本也有對應其 commit 的標籤：

   ```bash
   tag=sha-$(git rev-parse HEAD | cut -c 1-7)
   (umask 077; { grep -v '^BEEHIVE_IMAGE_TAG=' .env; echo "BEEHIVE_IMAGE_TAG=$tag"; } > .env.new) &&
     cat .env.new > .env && rm .env.new
   docker compose pull
   ```

   沒有映像檔，或那個版本沒有 `docker-compose.prebuilt.yml` 嗎？請刪除 `.env` 裡的 `COMPOSE_FILE`，接下來依從原始碼建置的做法操作。

   > [!IMPORTANT]
   > 備份的版本早於 2026-12-26 嗎？那麼設定和以下指令裡的名稱會不同。請先依照[回到 2026-12-26 之前的版本](./upgrade.md#回到-2026-12-26-之前的版本)操作，再繼續。

4. 只啟動資料庫，等到出現 `accepting connections`：

   ```bash
   docker compose up -d beehive-db
   until docker compose exec -T beehive-db sh -c 'pg_isready -h 127.0.0.1 -U "$POSTGRES_USER" -d postgres'; do sleep 2; done
   ```

5. 還原到新的資料庫 `beehive_new`：

   ```bash
   docker compose exec -T beehive-db sh -c 'dropdb -U "$POSTGRES_USER" --if-exists beehive_new'
   docker compose exec -T beehive-db sh -c 'createdb -U "$POSTGRES_USER" -T template0 beehive_new'
   docker compose exec -T beehive-db sh -c 'pg_restore -U "$POSTGRES_USER" -d beehive_new --exit-on-error' < "$BACKUP/database.dump" \
     && echo "Restore finished" \
     || { echo "RESTORE FAILED"; docker compose exec -T beehive-db sh -c 'dropdb -U "$POSTGRES_USER" beehive_new'; }
   ```

   > [!IMPORTANT]
   > 出現 `Restore finished` 才能繼續。如果出現 `RESTORE FAILED`，也還沒有任何改變：您的資料庫仍是原來的樣子。

6. 交換兩個資料庫。原本的資料庫會保留，名稱改為 `beehive_old`：

   ```bash
   docker compose exec -T beehive-db sh -c 'psql -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 -1 -c "ALTER DATABASE \"$POSTGRES_DB\" RENAME TO beehive_old" -c "ALTER DATABASE beehive_new RENAME TO \"$POSTGRES_DB\""'
   ```

   出現兩次 `ALTER DATABASE` 就表示成功。如果失敗，兩個名稱都不會改變：
   - `"beehive_new" does not exist`：還原失敗。請重做步驟 5。
   - `is being accessed by other users`：還有程式在使用資料庫。請重做步驟 2，再做步驟 4。
   - `"beehive_old" already exists`：這是上一次還原留下的。如果不再需要，請依步驟 10 刪除，再重做這一步。

7. 只有在上傳的檔案遺失時才需要：還原檔案。比備份新的檔案會保留。

   ```bash
   docker compose create beehive-object-storage
   docker run --rm -i --network none --volumes-from "$(docker compose ps -aq beehive-object-storage)" "$(docker compose config --images beehive-db)" tar xzf - -C /export < "$BACKUP/files.tar.gz" && echo "Files restored"
   ```

   出現 `Files restored` 就表示成功。

8. 全部啟動。使用預建映像檔時：

   ```bash
   docker compose up -d
   ```

   從原始碼建置時：

   ```bash
   docker compose up --build -d
   ```

9. 確認結果：`docker compose ps -a` 應顯示 `beehive-migrator` 為 `Exited (0)`，其他為 `Up`。請登入，並開啟一個工作項目和一個附件。如果有專案與 GitLab 同步，也請看一下：還原成較舊的資料之後的同步行為尚未測試過。

10. 確定沒有問題之後，才刪除舊的資料庫：

    ```bash
    docker compose exec -T beehive-db sh -c 'dropdb -U "$POSTGRES_USER" beehive_old'
    ```

### 取消還原

只要 `beehive_old` 還在，就可以換回來。還原的那個資料庫會改名為 `beehive_new`。如果您為了還原而切換過版本，`git switch main` 會回到您原本最新的版本。使用預建映像檔時，請改用 `git checkout` 加上您在步驟 1 記下的版本，並先重新執行步驟 3 中預建映像檔的指令，再繼續執行 `./setup.sh`。如果您為了還原而刪除了 `COMPOSE_FILE`，請把它加回來：

```bash
cd /opt/beehive
docker compose down --remove-orphans
git switch main
./setup.sh
docker compose up -d beehive-db
until docker compose exec -T beehive-db sh -c 'pg_isready -h 127.0.0.1 -U "$POSTGRES_USER" -d postgres'; do sleep 2; done
docker compose exec -T beehive-db sh -c 'psql -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 -1 -c "ALTER DATABASE \"$POSTGRES_DB\" RENAME TO beehive_new" -c "ALTER DATABASE beehive_old RENAME TO \"$POSTGRES_DB\""'
```

最後全部啟動：使用預建映像檔時執行 `docker compose up -d`，從原始碼建置時執行 `docker compose up --build -d`。

## 在 Mac 上

小型安裝也可以在 Mac 上用 Docker Desktop 執行。本頁的指令稿和步驟同樣適用，差異如下：

| Linux                            | Mac                                                                   |
| -------------------------------- | --------------------------------------------------------------------- |
| `/opt/beehive`                   | `~/beehive`，在您的個人專屬資料夾裡                                   |
| `/var/backups/beehive`           | `~/beehive-backups`                                                   |
| `/usr/local/sbin/beehive-backup` | `~/bin/beehive-backup`                                                |
| 以 root 執行指令（`sudo -i`）    | 用您自己的帳號執行，也就是執行 Docker Desktop 的帳號。不要使用 `sudo` |
| `cron`                           | `launchd`                                                             |
| `sha256sum -c`                   | `shasum -a 256 -c`，因為較舊的 macOS 沒有 `sha256sum`                 |

> [!IMPORTANT]
> Docker Desktop 必須在執行中，每天的自動備份也一樣。請在它的設定裡，讓它在您登入時自動啟動。請不要把 Beehive 或備份放在「文件」、「桌面」或「下載項目」：macOS 可能會拒絕背景工作存取這些資料夾。

### 在 Mac 上設定備份

1. 複製建立指令稿的區塊之前，先指定它的位置。兩者請在同一個終端機執行：

   ```bash
   mkdir -p ~/bin
   SCRIPT=~/bin/beehive-backup
   ```

2. 接著執行[設定備份](#設定備份)的步驟 1。指令稿會自動選擇 Mac 的資料夾。

3. 執行一次備份：

   ```bash
   ~/bin/beehive-backup
   ```

### 在 Mac 上每天自動備份

1. 建立排程，每天 12:30 執行。如果當時 Mac 正在睡眠，會在喚醒後執行；如果已關機或沒有人登入，當天就不會備份：

   ```bash
   mkdir -p ~/Library/LaunchAgents ~/Library/Logs
   cat > ~/Library/LaunchAgents/beehive-backup.plist <<EOF
   <?xml version="1.0" encoding="UTF-8"?>
   <!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
   <plist version="1.0">
   <dict>
     <key>Label</key><string>beehive-backup</string>
     <key>ProgramArguments</key><array><string>/bin/bash</string><string>$HOME/bin/beehive-backup</string></array>
     <key>EnvironmentVariables</key><dict><key>PATH</key><string>/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin</string></dict>
     <key>StartCalendarInterval</key><dict><key>Hour</key><integer>12</integer><key>Minute</key><integer>30</integer></dict>
     <key>StandardOutPath</key><string>$HOME/Library/Logs/beehive-backup.log</string>
     <key>StandardErrorPath</key><string>$HOME/Library/Logs/beehive-backup.log</string>
   </dict>
   </plist>
   EOF
   launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/beehive-backup.plist
   ```

2. 立刻試一次，並查看記錄：

   ```bash
   launchctl kickstart gui/$(id -u)/beehive-backup
   sleep 30
   tail -n 5 ~/Library/Logs/beehive-backup.log
   ```

   最後一行是 `Backup finished:` 就表示成功。如果還沒出現，請再執行一次最後一個指令。

要移除這個排程：

```bash
launchctl bootout gui/$(id -u)/beehive-backup
rm ~/Library/LaunchAgents/beehive-backup.plist
```

### 在 Mac 上還原

請這樣開始，並換成您自己的備份。使用預建映像檔時，請先依照[在同一台伺服器上還原](#在同一台伺服器上還原)的步驟 1 記下版本。然後從其中的步驟 3 繼續，之後的指令都相同：

```bash
BACKUP=~/beehive-backups/2026-12-25_023000
(cd "$BACKUP" && shasum -a 256 -c SHA256SUMS)
cd ~/beehive
docker compose down --remove-orphans
```

## 搬到另一台伺服器，或在新機器上還原

1. 如果舊伺服器還能使用：先暫停使用、做最後一次備份，之後不要再啟動。否則大家會繼續在舊的那台工作，而且兩台都會寄出電子郵件並與 GitLab 同步：

   ```bash
   cd /opt/beehive
   docker compose stop proxy live api worker beat-worker
   beehive-backup
   docker compose down
   ```

   `docker compose down` 會移除容器，但保留資料。如果只用 `stop`，伺服器重新開機後 Beehive 會再次啟動。

2. 依照[開始之前](./install.md#開始之前)準備新伺服器，並把備份資料夾複製過去。

3. 在新伺服器上，取得備份對應版本的原始碼和設定：

   ```bash
   BACKUP=/var/backups/beehive/2026-12-25_023000
   (cd "$BACKUP" && sha256sum -c SHA256SUMS)
   cd /opt
   git clone https://github.com/leoliu5550/beehive.git
   cd /opt/beehive
   git checkout "$(cat "$BACKUP/commit.txt")"
   tar xzf "$BACKUP/settings.tar.gz"
   chmod 600 .env apps/*/.env
   ./setup.sh
   ```

   > [!WARNING]
   > 請先解開設定檔，再執行 `setup.sh` 或啟動任何服務。否則 `setup.sh` 會產生新的 `SECRET_KEY` 和新的密碼。

   **使用預建映像檔時**，備份裡的設定在這裡也會啟用它。請執行[在同一台伺服器上還原](#在同一台伺服器上還原)的步驟 3 中預建映像檔的指令。如果沒有映像檔，請刪除 `.env` 裡的 `COMPOSE_FILE`，改為從原始碼建置。

4. 網址會改變嗎？會的話，請修改 `.env` 裡的 `WEB_URL` 和 `SITE_ADDRESS`。請見[網址與 HTTPS](./install.md#網址與-https)。

5. 執行[在同一台伺服器上還原](#在同一台伺服器上還原)的步驟 4 到 10，包含步驟 7。在這裡 `beehive_old` 是空的。如果備份的版本早於 2026-12-26，指令要使用[舊名稱](./upgrade.md#回到-2026-12-26-之前的版本)。

6. 把網域指向新伺服器。之後要更新到最新版本，請見[升級](./upgrade.md)。

舊伺服器請保持關機，但先不要刪除，等新伺服器使用幾天沒有問題再處理。
