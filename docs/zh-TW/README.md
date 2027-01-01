# Beehive 文件

[English](../README.md) | 繁體中文

不知道從哪裡開始？先看 [Beehive 的管理邏輯](./management-model.md)，幾分鐘就能了解誰決定什麼，以及為什麼。

Beehive 的功能簡介與快速安裝：[專案的 README](../../README.md)（英文）。

## 所有人

| 頁面                                    | 內容                                 |
| --------------------------------------- | ------------------------------------ |
| [開始使用](./getting-started.md)        | 登入、找到自己的工作、設定通知       |
| [工作事項](./work-items.md)             | 建立、推進、拆分和尋找工作事項的教學 |
| [假日與不在](./holidays-and-absence.md) | 登記您不在的時間                     |

## 專案經理

| 頁面                            | 內容                                             |
| ------------------------------- | ------------------------------------------------ |
| [專案](./projects.md)           | 設定專案、選擇功能、狀態和標籤，查看哪些工作逾期 |
| [人力排程](./planning.md)       | 誰有空、安排工時、解決衝突                       |
| [GitLab 同步](./gitlab-sync.md) | 讓工作事項與 GitLab 議題保持一致                 |

## 管理工作區的平台管理員

| 頁面                                        | 內容                                        |
| ------------------------------------------- | ------------------------------------------- |
| [Beehive 的管理邏輯](./management-model.md) | 角色、專案和工時背後的邏輯                  |
| [開始使用](./getting-started.md)            | 新工作區的第一步，有或沒有 Active Directory |
| [角色與權限](./roles-and-permissions.md)    | 所有角色，以及誰可以做什麼的對照表          |
| [Active Directory](./active-directory.md)   | 用公司帳號登入，由群組決定角色              |
| [假日與不在](./holidays-and-absence.md)     | 工作時間、假日、匯入行事曆                  |

## 維護伺服器的人

| 頁面                                                                  | 內容                                                       |
| --------------------------------------------------------------------- | ---------------------------------------------------------- |
| [安裝](./install.md)                                                  | 需求、首次啟動、網址與 HTTPS、郵件                         |
| [在個人電腦上減少記憶體用量](./install.md#在個人電腦上減少記憶體用量) | 適合一個人使用的選用設定：閒置時從約 1.5 GB 降到 1 GB 以下 |
| [備份與還原](./backup-and-restore.md)                                 | 每天備份，以及如何取回資料                                 |
| [升級](./upgrade.md)                                                  | 取得新版本，不順利時退回舊版                               |
| [日常維運](./operations.md)                                           | 狀態、紀錄、磁碟空間、問題與解法                           |

## 開發人員

開發時，API 和相關服務在 Docker 中執行，網頁程式在您的電腦上執行。需要 Node.js 22.22.0 以上版本和 pnpm。

```bash
./setup.sh
docker compose -f docker-compose-local.yml up -d
pnpm dev
```

接著開啟 <http://localhost:3001/god-mode/> 建立管理帳號，再到 <http://localhost:3000> 登入。

以下文件只有英文：

- [CONTRIBUTING.md](../../CONTRIBUTING.md)：詳細的環境設定、程式規範、翻譯和 pull request
- [AGENTS.md](../../AGENTS.md)：指令、程式風格、資料庫遷移和測試
- [Linting](../linting.md)

| 資料夾       | 內容                                |
| ------------ | ----------------------------------- |
| `apps/web`   | 主要的網頁程式（React）             |
| `apps/admin` | 位於 `/god-mode/` 的管理程式        |
| `apps/space` | 位於 `/spaces/` 的公開看板          |
| `apps/api`   | API 和背景工作（Django）            |
| `apps/live`  | 多人共同編輯頁面的伺服器（Node.js） |
| `apps/proxy` | 最前面的網頁伺服器（Caddy）         |
| `packages/`  | 網頁程式共用的程式碼                |

### 發布正式版本

合併到 `main` 不會發布映像檔。在 `main` 上推送版本標籤才會：

```bash
git switch main
git pull
git tag v1.0.0
git push origin v1.0.0
```

接著，工作流程「Publish Docker images to GHCR」會建置映像檔，並以 `v1.0.0`、`1.0.0` 和 `sha-` 加上 commit 的標籤發布。`latest` 只會移到最高的正式版本：`v1.1.0-rc1` 這類標籤會發布，但不會移動 `latest`。在分支上手動啟動時，工作流程只會發布 `sha-` 標籤，供試用。

**第一次發布時**，GitHub 上的套件是私有的，其他人無法下載。請在各套件的設定中，把七個都改為公開：`beehive-web`、`-admin`、`-space`、`-live`、`-api`、`-proxy` 和 `-cache`。然後確認不登入也能使用，每一行的結尾都必須是 `OK`：

```bash
docker logout ghcr.io
for image in web:v1.0.0 admin:v1.0.0 space:v1.0.0 live:v1.0.0 api:v1.0.0 proxy:v1.0.0 cache:web-amd64; do
  docker manifest inspect "ghcr.io/leoliu5550/beehive-$image" > /dev/null && echo "$image: OK"
done
```
