# 事故紀錄（原 progress.md 12. Incident log）

> 2026-11-27 從 `progress.md` 搬出，內容未改。文中的 §N 指 `progress.md` 的章節，「日誌（N）」指 `docs/progress-log/` 的條目。


### 2026-11-22 — D 槽塞滿 → WSL I/O error，EXP-025 #1 中斷（R-016）

- **症狀**：EXP-025 #1（三題 light、`10513ac`）19:38 發射，20:04 python 結束；之後 WSL 內 `execvpe(bash) failed: I/O error`、`df: Input/output error`、`Bus error`。EXP-025 #1 **一題都沒跑**：死在建置 `backfeed-energization-reply` 的 verifier 映像（`plan-verify-20261122-193919`，INVALID，無分數）。
- **根因**：Ubuntu 的虛擬磁碟 `D:\WSL\Ubuntu\ext4.vhdx`（動態 VHDX，只長不縮）長到 **169.9 GB**，D 槽（931.5 GB，大部分是個人資料夾）**剩 0 GB**。一小時前 D 槽還有 28 GB；新題目的映像建置＋Docker 建置快取（144.9 GB，其中 85 GB 可回收）把它吃完。
- **處置（使用者核准）**：① 刪 `D:\ple-migration\old-distro-projects.tar`（11/18 搬遷用，1.5 GB；工具禁止刪 D 槽根目錄下的資料夾本身，空資料夾保留）；② `wsl --terminate` 後啟動失敗（`Wsl/Service/CreateInstance/E_FAIL`、錯誤碼 6、失敗步驟 2），改 `wsl --shutdown` 重開 VM 才恢復；③ `docker builder prune -f`＋`docker image prune -f` 回收 85 GB（題目映像保留），WSL 內 168 GB → 89 GB；④ `--set-sparse true`＋root `fstrim` 只回收 0.6 GB，而且 sparse 檔會讓 `Optimize-VHD` 拒絕執行 → `--set-sparse false`；⑤ 使用者以系統管理員執行 `Optimize-VHD -Path D:\WSL\Ubuntu\ext4.vhdx -Mode Full` → **vhdx 92.3 GB、D 槽空 79.1 GB**。
- **恢復驗證**：WSL `df` 89 G／1007 G、docker active、LiteLLM 重啟後 Gemma 端到端 200、repo 乾淨（`10513ac`）。核心 log 沒看到 ext4 錯誤。
- **教訓**：(a) 動態 VHDX 在 Linux 內刪檔不會還空間給 Windows，要 `fstrim`→`wsl --shutdown`→系統管理員 `Optimize-VHD -Mode Full`；(b) WSL 的 sparse 是實驗功能，回收很少又會擋住 `Optimize-VHD`，維持關閉；(c) 新題目第一次跑會建很大的映像，發射前要確認 D 槽空間（見 R-016）；(d) 本 session 不是系統管理員，壓縮必須請使用者執行。

### 2026-11-16 — WSL 環境故障（R-007）

症狀：本中段 Work 前 WSL 正常（Docker 曾通過），現在所有 `wsl.exe` 指令（`--version`、`-l -v`、`--status`、`--shutdown`、`-e echo ok`）皆 exit=1 並輸出 `系统找不到指定的文件`（ERROR_FILE_NOT_FOUND，UTF-16LE）。

診斷證據（Windows 端，非系統管理員）：

- WSL 套件 `MicrosoftCorporationII.WindowsSubsystemForLinux 3.0.5.0` 已註冊且 InstallLocation 存在於磁碟。
- 發行版註冊完整：`HKCU\...\Lxss\{9280068b-...}`，Ubuntu-24.04，Version=2，`BasePath=C:\Users\ZivKao\AppData\Local\wsl\{9280068b-...}`，`ext4.vhdx` 14,183,038,976 bytes 存在。
- `wslservice.exe` 在 session 0 執行中（pid 5736）；非系統管理員 `taskkill` 被拒。
- `LxssManager` 服務不在服務註冊表（WSL 3.x 正常現象，改由 wslservice 承擔）。
- 無 WSL 相關 crash（WER 空）、近 48h 無相關事件記錄、無近期 Windows Update。
- 旁證：Store 版 PowerShell 套件已從 `C:\Program Files\WindowsApps` 消失但註冊與 alias 还在 → 本機 WindowsApps 套件註冊/檔案曾发生漂移。

推論：session 0 中的 wslservice 持有舊版安裝路徑（套件更新後未重启），导致 spawn 時找不到執行檔。

處置：使用者以系統管理員執行 `wsl --update` → `wsl --shutdown` → 驗證 `wsl -d Ubuntu-24.04 -e echo ok`。待驗證後關閉 R-007。

### 2026-11-17 — R-007 關閉與 WSL 指令通道

重開機後確認根因：inbox 的 `C:\Windows\System32\wsl.exe` 旁邊缺少同目錄 `wslservice.exe`，因此每個子指令都回 `ERROR_FILE_NOT_FOUND`；Store 版 `C:\Program Files\WSL\wsl.exe`（WSL 3.0.58.0）完整可用。

- 可用指令形態：`& 'C:\Program Files\WSL\wsl.exe' -d Ubuntu-24.04 -u zivkao -e bash -lc '<script>'`；此 build 不認識 `--shell-mode`。
- 之前為繞過故障架設的排程中繼（`PLE_WSL_RELAY2`、`C:\Users\Public\ple-wsl-relay\`）已作废，可直接呼叫 WSL。
- 追記：`bash -lc` 內用 here-doc 傳 Python 會被引號層級吃掉，改由 `write` 工具產出 `.py` 後以 `/mnt/c/...` 路徑執行。
- 追記：在 WSL 內用 `nohup ... &` 起的長時間工作，shell 結束時仍會收到 SIGINT（`rc=130`）；改用 `setsid nohup ... </dev/null >log 2>&1 &` 才能活過 shell 終止。

規避（R-008）：OpenCode shell 原先指向失效的 `WindowsApps\pwsh.exe` alias；已於 `C:\Users\ZivKao\.config\opencode\opencode.json` 加入 `"shell": "C:\\Program Files\\PowerShell\\7\\pwsh.exe"`，shell 已恢復可用。
