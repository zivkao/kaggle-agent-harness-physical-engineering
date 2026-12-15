# 執行環境（Agent 必讀）

> 2026-11-27 從 `progress.md` §1 搬出。環境有變動時改這裡，並在進度日誌記一筆。

## 現行規則（2026-11-22 起）

原標題：2026-11-22 — 環境架構變更：canonical repo 改為 Windows 資料夾（Agent 必讀，取代下方 11-19 版的對應條目）

- **使用者指示（2026-11-22 18:0x）**：把 WSL 做到一半的工作拉回本機資料夾，由 Windows 端 Claude Code（desktop app）接手，並接上本機 Ollama 的 Gemma 4。
- **canonical Git repo＝`D:\project\vide-coding\ple-solo-harness`**（WSL 內路徑 `/mnt/d/project/vide-coding/ple-solo-harness`）。WSL `~/projects/ple-solo-harness` 的完整歷史（main 51 commits、quick 17 commits、tag `baseline-starter-0.3617`）已 fetch 進來：本機 `main`＝`71277af`、`quick`＝`7ab4ae6`，另留 `refs/remotes/wsl/*` 對照；工作區與 `71277af` 逐檔相同（`git status` 空）。本 repo 設 `core.autocrlf=false`，`.gitattributes` 為 `* text=auto eol=lf`。
- **WSL 舊 repo `~/projects/ple-solo-harness`（及 `-quick` worktree）停止使用**，保留不刪作備份；不得再在那裡 commit，否則兩邊分岔。
- **執行面仍在 WSL `Ubuntu`**：Docker、Harbor、uv、官方 kit（`~/projects/ple-reference`）、資料（`~/projects/ple-data`）、`local.env`、LiteLLM（`~/projects/model_proxy`）、run 目錄都不動。Windows 端以 `C:\Program Files\WSL\wsl.exe -d Ubuntu -u zivkao -e bash -c '...'` 驅動，`kit check`／`eval/run.py` 的 entry 參數改用 `/mnt/d/project/vide-coding/ple-solo-harness`。Windows 本身沒有 uv／Docker。
- **模型**：Windows 本機 llama-server router（`127.0.0.1:8090`，preset `D:\llama-model\models.ini`，Gemma 4 26B 128K；啟動 `D:\llama-model\start-llama.ps1`），WSL mirrored loopback 可直達。2026-11-24 以前是 Ollama 0.40.17（`127.0.0.1:11434`）。見日誌（五十四）；Ollama 時期見日誌（二十九）。
- **本機題目環境改動（2026-12-14，使用者同意）**：5 題 Nextcloud／OpenProject 題（backfeed、permission-to-operate、pre-application、solar-supplemental、solar-witness）的 `~/projects/ple-data/tasks/<t>/environment/tools/mcp_servers/nextcloud_browser/scripts/install.sh` 把 Collabora 金鑰網址 `https://collaboraoffice.com/downloads/gpg/...` 改成 `https://www.collaboraoffice.com/downloads/gpg/...`（前者轉到回 HTTP 500 的 `www.collaboraonline.com`）。只改這一行，原檔在 `~/projects/collabora-orig/<t>.install.sh`；harness 未動、不影響正式評測（日誌（一百零一）、（一百零二））。
- **磁碟防護（R-016）**：WSL 虛擬磁碟在 D 槽、只長不縮。每次發射前 `bash ~/projects/disk_guard.sh 40 || exit 1`；監控一律用 `~/projects/watch_run_disk.sh <python_pid> <log> 10`；Docker 建置快取上限 20 GB（`/etc/docker/daemon.json`）。

## 2026-11-19 版（歷史）

與上方現行規則衝突時以現行為準（主要是 canonical repo 位置、Claude 在哪裡跑、模型端點）。
原標題：2026-11-19 — 最終環境與通訊架構（Agent 必讀；canonical repo 與 Claude 控制面兩條已被上方 11-22 版取代）

- **WSL `Ubuntu` 是唯一 PLE 開發與 Agent 執行環境。** Claude Code、canonical repo、Docker、Harbor、LiteLLM 與評測均在此 distro 內執行；canonical repo 為 `/home/zivkao/projects/ple-solo-harness`。
- Windows 只負責以 `C:\\Program Files\\WSL\\wsl.exe -d Ubuntu ...` 按需啟動或停止 distro，不作為 Claude 的日常專案控制面。
- **WSL `Ubuntu-24.04` 不參與本專案。** 它是獨立 Claude CLI 環境，不得修改、啟動或監控 PLE 專案。
- 專案 Ubuntu 的 Claude Code 版本為 2.1.328，直接在 canonical repo 工作；允許 `bypassPermissions`，但必須以一般使用者 `zivkao` 執行，不得使用 root。
- 專案 Ubuntu 已關閉 Windows 整碟 automount 與 Windows interop，只精確掛載 `D:\\project\\vide-coding` 至 `/mnt/d/project/vide-coding` 作參考副本同步。
- WSL 全域網路採 `networkingMode=mirrored`。Windows Strata 僅監聽 `127.0.0.1:8080`；Claude 使用 `http://127.0.0.1:8080`，LiteLLM 使用 `http://127.0.0.1:8080/v1`。
- 舊的 `ple-model-bridge`、`forwarder.py`、watchdog、WSL gateway IP、distro 間 SSH、socat relay 與相關開機項均已移除，**不得重建**。
- Agent 在 Ubuntu 內直接使用 Linux 路徑，不得呼叫 `wsl.exe`、不得使用 `\\wsl.localhost`，也不得重新開放其他 Windows 磁碟。
- `D:\\project\\vide-coding\\ple-solo-harness` 只是 Windows 參考副本，不是 canonical Git repo；程式與 `progress.md` 先在 canonical repo 更新，再同步到該副本。
- 專案 Ubuntu 不隨 Windows 登入自動啟動；只有需要開發、評測或維護時才按需啟動。
