# PLE Solo Harness — Progress

> 本文件是唯一進度真相來源，只放**現在**的狀態。任務只有附上可重現的驗證證據後才可標記完成。
> 過程紀錄在 [docs/progress-log/](docs/progress-log/2026-11.md)；文中「日誌（N）」指那裡編號（N）的條目。

| 項目 | 現況 |
|---|---|
| 最後更新 | 2026-12-30 |
| 階段 | **已提交**：2026-12-20 Kaggle Writeup submit，entry commit `d307628`（P8 DONE）。**2026-12-30 改宣告 Neon**：新 commit `424e7c9`（branch `release-neon`）；同日使用者在 Kaggle 按 Update Submission，已生效；等 Stage 1 結果（01/19）（日誌（一百一十三）） |
| 階段任務 | 46/57 勾選（P0 9/9、P1 7/7、P2 6/6、P3 3/5（03/04 延後）、P4 4/5（03 延後）、P5 6/6、P6 0/5、P7 3/6、P8 8/8；明細 §3） |
| 最近全量 | **EXP-083 最終執行**（12/17–19，凍結版 `1995ac8`）：29 題 **0.0717** vs EXP-070＋078 0.0672；可比 24 題 0.0631 vs 0.0654；permission-to-operate 以 256K judge 重評補分；`artifacts/` 29/29 可用（日誌（一百零七）） |
| 最近單題 | EXP-046（12/01）：seismic 0.0346、roof-deck 0.0082，皆該題最高；IFC 兩題仍 0 |
| 模型 | Gemma 4 26B（跑題＋judge），llama-server 128K，`127.0.0.1:8090` |
| 截止 | 2027-01-05 23:59 UTC（台灣 01/06 07:59），原目標 01/03 凍結；**2026-12-17 使用者同意提前凍結於 `1995ac8`** |

## 1. Current focus

### 下一步

1. **P4（11/27–12/05，12/06 收尾：4/5，P4-03 延後；§3）**：harness 提供通用格式工具，不針對題目，每項以相關 5–6 題重跑驗證。設計改為「檢視＋從範本起手」，不做 IFC 骨架（各題 IFC 規範互相衝突，日誌（七十二））：
   - `/tmp/ple_formats.py` inspect／start 已上線（`39c24fa`，日誌（七十三））；EXP-045 證實 worker 會用，seismic 0.033 創新高，data-center 的 IFC 語法錯誤全修好（日誌（七十四））。
   - 日誌（七十四）④ 的 5 項通用改進已上線（`c566eb5`，日誌（七十五））；EXP-046：roof-deck 0.0082、seismic 0.0346 皆該題最高，IFC 兩題仍 0（日誌（七十六））。
   - `FAIL FORMAT`（harness 每輪自己跑 inspect、格式錯誤每輪都送）已上線（`4345316`，日誌（七十七））；EXP-047：IFC 兩題仍 0、seismic 0.0280——兩題以相對路徑點名交付檔，格式檢查空跑（日誌（七十八））。
   - 日誌（七十八）④ 三項修正已實作並驗證（格式檢查改掃交付資料夾、gate 腳本自身錯誤當下走修復、inspect 加「幾何沒掛上」；日誌（七十九））（`9b8edae`）；EXP-048：格式檢查兩題都有跑、FAIL FORMAT 送滿 5 輪，分數仍 0——data-center 容器無 ifcopenshell、worker 手寫 STEP 改不對；mep 後段 context 撐滿、把較好的版本改壞（日誌（八十））。
   - (A) 保留最佳版本、(B) 重複寫入偵測已上線（`1d4aeeb`，日誌（八十一））。(C) 沒有 ifcopenshell 時的 IFC 寫入輔助暫緩（日誌（八十）④）。
   - EXP-049：mep 0、seismic 0.0280；(A) 兩題都回滾——seismic 正確，mep 退回還沒產出 IFC 的第 1 輪（排名把「沒產出」當成「缺口少」）；已修 `worse()`：有新交付檔不算較差（`e5ecb70`，日誌（八十二））。
   - EXP-050（mep 單題）：0，但失敗型態進到 `ERR_VALIDATE`（solution.py 能跑、IFC 有 900 個 schema 違規）；(A) 正確回滾到第 3 輪、(B) 首次觸發 11 次（日誌（八十三））。下一步候選：FAIL FORMAT 附 ifcopenshell API 正確用法、(B) 多次被擋後提早結束修正輪。
   - IFC API 提示已實作並驗證（修正輪的 IFC FAIL FORMAT 依錯誤種類附上 ifcopenshell 0.8 寫法與 STEP 形式；日誌（八十四））。
   - EXP-051：兩題仍 0，mep 違規 900→128（只剩 USERDEFINED 缺 ObjectType）、data-center `no_body`（GlobalId、整數座標、缺 placement）；兩題都因 gate 同一行送滿而提早結束。inspect 已補 WHERE 規則與 4 項文字檢查＋提示，過去 9 次 data-center 交付檔 8 次被抓到、正確檔無誤報（日誌（八十五））。   - EXP-052：**mep 首次通過評分器格式驗證**（`ERR_CLASH`，只剩 1 處碰撞）；data-center 仍 `no_body`，inspect 再補名稱參照、Representation 直接指向 shape、GlobalId 首字 0–3（`346b9d4`，日誌（八十六））。
   - EXP-053：data-center 首次通過評分器幾何讀取，只剩比例（`scale_implausible`）。IFC 兩題的格式障礙皆已移除（日誌（八十七））。待辦：gate 同一行送滿後提早結束、剩餘時間沒用到。
2. **全量 29 題檢查點 EXP-054（12/03 23:16 發射、12/05 06:45 完成）**：`346b9d4`；可比較的 23 題平均 **0.0674 vs EXP-039 0.0619**；29 題平均 0.0535，差距全來自 6 題環境失敗（engineers 卡死中止、foundation judge 解析失敗、4 題 OpenProject 映像建置失敗）（日誌（八十八））。**補跑 EXP-055**：OpenProject 4 題仍建置失敗——Docker bridge 網路連 github.com 被 reset（host 網路與 gitlab 正常），本機網路問題、修法待定；foundation 補跑 0.0188（EXP-039 0.056）、engineers 補跑（EXP-057）0.0652（同 EXP-039）；併入後 25 題（扣 OpenProject 4 題）**0.0654 vs 0.0618**。**OpenProject 4 題補跑 EXP-060**（`b2f75d1`）：建置失敗原因是 VPN，關掉後 4 題都正常交付；solar-supplemental 0.0390、solar-witness 0.1493，permission-to-operate 與 pre-application 因本機 judge 視窗不夠（210K > 131K token）無分，非 harness 問題。29 題合併 **0.0629**（EXP-039 0.0673）；扣 judge 溢出兩題的 27 題 **0.0675 vs 0.0684**（日誌（九十））。
3. **12/07–12/13 緩衝週**：P5-03 scorecard 與 P5-05 三個通用修復已完成（日誌（九十一）～（九十五））；P5-04 回歸題組已建（核心 7 題基準 0.1116，日誌（九十六））；P5-02 離線重評可重現（EXP-069，日誌（九十七））；P5-06 第二次全量 EXP-070 提前完成：可比 24 題 0.0654 vs 0.0613、輸入 token +48%，Nextcloud／OpenProject 5 題因外部環境（映像缺 pg13、Collabora 金鑰網址 HTTP 500）沒量到（日誌（九十八））；之後每次改 harness 先跑核心 7 題。
4. **12/14–12/20**：P5 已提前完成；待辦——環境題 5 題已補跑（經同意改本機 Collabora 金鑰網址，EXP-078：3 題有分、2 題本機 judge 溢出，日誌（一百零一）、（一百零二））、P6 的 token／時間效率；EXP-070 看到的兩個通用缺口已修（gate 腳本 FAIL 後當掉→請修且不拿截斷的計數排名；只對題目提到的 `.py` 做語法檢查；EXP-072／073，日誌（九十九）），les-mesh 的錯是 planner 取錯來源、不是 gate 不查數值，暫不處理；P6-04 修正輪時間上限已實作（`FIX_ROUND_SHARE`＋提示倒數 `shown`，EXP-074～076，日誌（一百））：分數驗證過（核心 7 題 0.0957，掉分的 fire-test／seismic 在 EXP-076 回復），上限在 EXP-079 data-center 首次觸發（fix 1，2699 s），兩題分數同 EXP-070；累計 14 題次 1 次，省時效果無法單獨歸因（日誌（一百零三））；同時整理 Writeup 三張圖的素材（架構圖、score-vs-cost、29 題失敗分解）。
5. **12/15–12/17 Writeup 跨模型與預算掃描**：EXP-080（gpt-oss-20b 跑 29 題）已完成。29 題平均 0.0513，Gemma 0.0672；兩邊都有分的 25 題約為 Gemma 的 86%。solar 兩題映像建置超時，待重跑。另發現「空白範本也 PASS」的缺口（日誌（一百零四））。EXP-081 預算掃描（`4a5b946`，核心 7 題 × 4 種預算）12-17 完成：7 題平均 15 min 0.078、30 min 0.093、1 h 0.082、不設 0.057，30 分鐘後不再上升；token 隨預算約 4 倍成長（日誌（一百零五））。「空白交付物 FAIL」檢查已實作並通過 reviewer；EXP-082 實跑：gpt-oss takeoff 被抓到並送回修正（4 個空檔→0），Gemma 三題沒有誤判、分數在歷史範圍內（日誌（一百零六））。

6. **12/17 起 凍結與最終執行**：harness 凍結於 `1995ac8`。release 複本在 WSL `~/projects/entry-final`（branch `release`），EXP-083 用它跑最終 29 題並匯出 `artifacts/`。**`serve.py`、`taskbridge.py`、`requirements.txt`、`submission.yaml` 不再改；要改就得重跑 29 題。** 提交用的 commit＝凍結版＋`artifacts/`，只在 release 上做；main 照常更新文件（kit 只把 README／LICENSE／CHANGELOG 當文件，改其他檔會有「harness changed」警告）。EXP-083 已完成（12-19 16:04）：29 題 0.0717，`artifacts/` 29/29 可用；artifacts 已提交於 release `d307628`；EXP-084 在乾淨 clone 上完成 P8-02／03／04／06（`kit check` ready to submit、離線重評 0.0733）。P7-05 秘密掃描與 P8-07 tag／checksum／release note 完成（[docs/RELEASE.md](docs/RELEASE.md)）。P8-08 Writeup 英文草稿已完成（[docs/writeup/WRITEUP.md](docs/writeup/WRITEUP.md)，1,744 字；圖在 `docs/writeup/figures/`，已經 reviewer 審過並修正）。2026-12-20 經使用者同意已推到公開 repo `zivkao/kaggle-agent-harness-physical-engineering`：`release` 與 tag `submission-exp083` 都指向 `d307628`，main 也已推上；Writeup 的 clone 網址已填。**2026-12-20 Kaggle Writeup 已 submit**（使用者按下；頁面顯示「Submitted!」，截止前可撤回／修改／重送）；GitHub main 的 README 改成英文版（`6037498`）（日誌（一百零七）～（一百一十二））。之後不需要再做任何事；若要改 Writeup，截止前在 Kaggle 編輯即可，release `d307628` 不動。

排程依據：日誌（七十）。

### 未決事項

- 後面的修正輪改壞交付檔（日誌（六十五）④）：EXP-048 mep-routing 再次發生，已以「保留最佳版本」處理（日誌（八十一））；EXP-049 seismic 回滾正確，mep 暴露排名漏洞已修（日誌（八十二））；EXP-050 修正版回滾正確（日誌（八十三））——已解決。
- gate 的同一 FAIL 行（非 FAIL FORMAT）送滿兩次後修正迴圈提早結束，剩餘時間沒用到（EXP-051、052）：**已處理**——改跑唯讀審查輪（最多 2 次），EXP-058/059 驗證：heat-rejection 0→0.064（審查找到 4＋9 個新缺口），其餘無退步（日誌（八十九））。
- serve 斷線後評測端空等到時限（EXP-054 engineers）：relay 是連線發起端，兩端 websocket 都 `ping_interval=None`，TCP 半斷時 relay 收不到關閉、只能等到 21600 s；harness 端無法重連或通知 → **記為已知風險、不改程式**（日誌（八十八）④）。觸發點是同時段本機模型呼叫停住＋連線中斷，疑似 WSL 網路短暫中斷。
- 最終 artifacts 的本機→目標模型轉換點（日誌（二十八）⑧、R-014）：**已定**——最終 `artifacts/` 由本機 Gemma 4 26B（Q4_K_M）產生、宣告 `google-cloud/gemma-4-26b`，Writeup 第 0 節已註明（Kaggle Overview 允許）；不付費用 Vertex 重產。殘留風險見 R-014。
- quick 線暫停中（ADR-010）；DEF-002 的 live 重測排在 quick 復活時。
- **P7 已知洞：2026-12-20 使用者決定維持凍結、不修**（日誌（一百一十））。觸發機率極低（官方 LiteLLM proxy 會整形回應，整場期望 <1 題）；最小修補 (A) 回應形狀檢查＋接 `ValueError`、(B) tool call 正規化留作賽後改進。
- Kaggle 身分驗證（P0-01、R-001）：2026-12-17 完成（手機已驗證）；Writeup 已於 2026-12-20 submit（日誌（一百一十二））。

### 環境

執行環境、路徑、模型端點與磁碟防護：[docs/ENVIRONMENT.md](docs/ENVIRONMENT.md)（Agent 必讀）。

### 怎麼更新這份文件

- 進展寫進 `docs/progress-log/YYYY-MM.md` 的最上面，編號接續（目前最新是（七十一））；格式見 [docs/progress-log/README.md](docs/progress-log/README.md)。
- 這份文件只改狀態：表頭、§1 的下一步與未決事項、§2–§9 的表格。格子只寫一句結論，細節寫「見日誌（N）」。
- 做完或過時的下一步直接刪掉（紀錄已在日誌），不用刪除線保留舊內容。
- 新實驗列加在 [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md)；環境變動改 [docs/ENVIRONMENT.md](docs/ENVIRONMENT.md)。

---

## 2. Milestone board

| 階段 | 日期 | 狀態 | 完成 | 驗證摘要 |
|---|---|---:|---:|---|
| P0 環境與規格 | 11/16–11/19 | **DONE** | 8/8 | P0-01 Kaggle 身分驗證 2026-12-17 完成 |
| P1 最小合法 Harness | 11/20 | **DONE** | 7/7 | contract 注入 10/10（429/500/timeout/tool error/斷線有界；cancel≤8 s）；`kit check` 7 階段全 PASS（EXP-014，映像 `9b27c95b`） |
| P2 Baseline Agent Loop | 11/21 完成（提前 3 天） | **DONE** | 6/6 | P2-05 4/4：0.3673／0.2573（structural heavy）、0.1304（electrical）、0.8378（water），全部交付成功；P2-06＝`docs/P2_SCORECARD.md`（taxonomy 六族＋結論＋P3 輸入） |
| P3 工程驗證核心 | 11/30–12/06（實際 11/21–11/27） | **DONE**（11/27，`0ff74e1`；P3-03/04 DEFERRED） | 3/5 | P3-01/02/05 完成：ledger `6741308` 兩題 A/B 皆正向（0.130→0.348、0.838→0.919）；另完成 gate v1、修正 A／B／C、範本比對、DXF／zip 檢查、大小寫與 bytes 收尾（日誌（六十二）～（七十一）、EXP-040..044）；P3-03/04 等 P4 後依全量資料再評估 |
| P4 多格式工具能力 | 12/07–12/13 → **提前 11/27–12/05** | **DONE**（12/06；P4-03 DEFERRED） | 4/5 | IFC／DXF／xlsx／docx 通用工具＋每輪格式檢查；全量檢查點 EXP-054＋補跑 29 題 0.0629（日誌（八十八）、（九十）） |
| P5 完整 Dev Set/回歸 | 12/14–12/20（分析項 12/06 起） | DONE | 6/6 | P5-01～06 完成（12/10）；環境題 5 題已補跑（EXP-078） |
| P6 最佳化/模型選擇 | 12/21–12/27 | BACKLOG | 0/5 | — |
| P7 壓力/可靠度/安全 | 12/28–12/31 | IN PROGRESS | 3/6 | — |
| P8 凍結/驗收/提交 | 01/01–01/05（截止 01/05 23:59 UTC＝台灣 01/06 07:59） | **DONE** | 8/8 | 2026-12-20 Kaggle Writeup 已 submit，commit `d307628`（日誌（一百一十二）） |

狀態值：`BACKLOG / READY / IN_PROGRESS / VERIFYING / DONE / BLOCKED / DEFERRED / DROPPED`

---

## 3. Stage tasks

### P0 — 環境與規格

- [x] `P0-00` 下載 Google 官方 repo，建立獨立 harness 並匯入 `plan-verify` starter。
- [x] `P0-01` Kaggle 已加入且 Rules 已接受；手機驗證完成、Writeup 草稿已建立（2026-12-17）。
- [x] `P0-02` Hugging Face 已授權，29 題已下載並驗證。
- [x] `P0-03` WSL2 Linux filesystem 建立官方 repo 與獨立 harness repo。
- [x] `P0-04` Docker、uv、Harbor、gcloud 安裝驗證。
- [x] `P0-05` 建立 repo 外 `local.env`，完成 secret scan。
- [x] `P0-06` 官方 starter `kit check` 通過並保存輸出（`rc=0`，6 階段 `[PASS]`＋2 條 `[WARN]`）。
- [x] `P0-07` 建立開發書、短中長期計畫、測試與 progress tracker。
- [x] `P0-08` 跑單題 dev baseline（`frame-extension-method`），产出 `artifacts/` 並記錄分數、時間與 token。

驗證證據：

- `P0-00`：`../ple-reference/` commit `8320f0402fdca9f42476607f72bcfd5271cd50c9`；本 repo 含 `serve.py`、`taskbridge.py`、`submission.yaml`、`requirements.txt`、`LICENSE` 與 `.gitattributes`。
- `P0-00` 驗證：四個 starter 核心檔 SHA-256 與官方來源相同；`serve.py`、`taskbridge.py` 通過 Python AST parse；所有非 Git 檔案未偵測到 CRLF；獨立 Git repo 已初始化為 `main`。
- `P0-02` 驗證：release `0.4.6`，資料 commit `e0c21fa558c3127785656398e3b3bd7da5e5a5a6`。WSL 的 `~/projects/ple-data/tasks` 內 29 題共 33,410 個檔案，各題 SHA-256 同時吻合 `release.json` 和官方 `dev_set.yaml`。Windows 壓縮包為 `../ple-data/ple-data.tar.gz`。
- `P0-03`：官方 repo `~/projects/ple-reference`（commit `8320f040`）；獨立 harness `~/projects/ple-solo-harness`，首次 commit `c9f6d4d baseline: unmodified plan-verify starter + planning docs`。四個 starter 核心檔與來源逐位元組相同（`serve.py` MD5 `bd691d7ed22e9ec797535d86895e22ce`）。**開發發行版已依使用者要求改為 WSL `Ubuntu`（26.04.1 LTS）**；舊 `Ubuntu-24.04` 保留作為資料來源、未刪除（見 ADR-008）。
- `P0-04`：**遷移後（2026-11-18）** 在 WSL `Ubuntu`（Ubuntu 26.04.1 LTS，kernel 6.18.58.1）內：`uv 0.13.9`、Docker **29.10.0**（官方 apt repo `https://download.docker.com/linux/ubuntu` 的 `resolute` 通道，systemd `docker.service` active，`zivkao` 已加入 `docker` 群組）、Harbor **0.20.0** + `websockets 15.0.1`（`uv tool install "harbor==0.20.0" --with websockets`，執行檔 `harbor`/`hb`/`hr`）。磁碟 `/dev/sde` 1007G（955G 可用）、RAM 62G。root 可直接 `wsl.exe -d Ubuntu -u root` 進入（無密碼），因此 ADR-002 的「使用者手動 sudo」改由 root shell 執行。舊 `Ubuntu-24.04` 記錄：`uv 0.13.8`、Docker 29.9.2。所有指令需 `export PATH="$HOME/.local/bin:$PATH"`。
- `P0-04` 遷移方式（可重現）：舊 distro 內 `tar -C /home/zivkao -cf /mnt/d/ple-migration/old-distro-projects.tar projects .cache/plebench`（1.63 GB），新 distro 內 `tar -C /home/zivkao -xf` 解開；`projects` 1.1 GB（含 `ple-data` 1019 MB、`ple-reference` 47 MB、`ple-solo-harness`、`model_proxy`、`local.env`）與 `~/.cache/plebench` 231 MB 全部到位，git commit `c9f6d4d` 與 `8320f040` 兩 repo 皆完整。
- `P0-05`：`~/projects/local.env`（repo 外，權限 600）內有 `MODEL_PROXY_URL=http://localhost:4000`、`MODEL_PROXY_KEY`（`openssl rand -hex 24`）與 `JUDGE_*`。首次 `kit check` 的 `key-scan.json` 已掃描（1.4 KB）。
- `P0-06` 完成（2026-11-18）：新 distro 內 `uv run --with pyyaml -p 3.12 python -m kit check ../ple-solo-harness --env-file ../local.env --rebuild` → **`rc=0`**，`[PASS] submission.yaml / files: 14 files / build: bundle 115 MiB built in 32 s（映像 `plebench-serve:2bffb49f0e8d681e`）/ model: Claude Opus 5.5 answered in 17.7 s through the egress proxy / listen: websocket accepted 2 s after start / smoke: hello.txt written, done in 87 s with 6 request(s), 7839 in / 1399 out tokens`。兩條 `[WARN]`：`mcp`（harness 未走 HTTP 取回 `/app/mcp.txt`，官方提醒 held-out 任務可能依賴 task MCP server）、`artifacts`（尚未有 dev-set `artifacts/`，需跑 `eval/run.py`）。日誌 `~/projects/kitcheck3.log`，工作目錄 `~/.cache/plebench/plan-verify`。先前在 `Ubuntu-24.04` 的 `kit validate` rc=0 與 `kit build --rebuild`（bundle 115 MiB、61 s、映像 `plebench-serve:28de3108373667cc`）亦保留；兩地映像 tag 不同（`28de…` vs `2bfb…`）來自基礎映像重新解析，不影響 starter 位元組一致性。
- `P0-08` 完成（2026-11-18）：`uv run python eval/run.py ../ple-solo-harness --env-file ../local.env --tasks-dir "$HOME/projects/ple-data/tasks" --tasks frame-extension-method --no-export` → **score 0.3617，status ok**，`results.json` 記錄 `seconds: 14310`（3 h 58.5 m，agent＋verifier）、tokens `input 34,618,230 / cache 34,076,850（98.4% 命中）/ output 326,888`；proxy 日誌顯示共 **300 次 chat/completions**（平均 122k prompt、1,090 output tokens/次）。產物：run 目錄 `~/projects/ple-reference/runs/plan-verify-20261118-112652/`（`results.json`、`artifacts/frame-extension-method/{final_message.md, files/filesystem/.../output/submission.zip, trajectory.json}`，1.1 MB，1 個 deliverable）。因 `--no-export`，entry 的 `artifacts/` 尚未匯入（決策見 R-012）。
- 模型通道：`submission.yaml` 仍宣告 `google-cloud/claude-opus-5-5`，本地由 LiteLLM（`litellm[proxy,google]==1.90.0`，與 `kit/model_proxy/start.sh` 同版）在 `0.0.0.0:4000` 將 `claude-opus-5-5`、`claude-opus-5-5-judge` 與 `*` 別名映射到本機 strata `qwen3.8-flash-next-iq3_s`（WSL 經 `http://172.23.0.1:8080/v1` 的 TCP bridge 進入 Windows）。已驗證容器內 `host.docker.internal:4000` 可取回補全結果。
- 本機模型能力（probe）：`/v1/chat/completions` 支援 `tools` + `tool_choice: auto|required`（皆回傳 `tool_calls`）、`reasoning_effort: max|high` 皆被接受、`max_completion_tokens` 可用；n_ctx 262144；實測 14–34 tok/s（prompt 25–65 tok/s）。
- Dev set 時限調查（29 題全部 `[agent] timeout_sec = 21600`，即 6 小時）：`checks` 12 題、`checks-judge` 3 題、`rubric` 14 題；verifier 時限 0.5–2.75 小時。單題 baseline 選 `frame-extension-method`（`checks`，verifier 2.75 h）。

- `P0-07`：`DEVELOPMENT_PLAN.md`、`progress.md`、`README.md`。

### P1 — 最小合法 Harness

- [x] `P1-01` `submission.yaml`、`serve.py` 與 dependency lock。
- [x] `P1-02` WebSocket protocol adapter 與健康啟動。
- [x] `P1-03` model client、timeout、retry、cache marking。
- [x] `P1-04` taskbridge tool adapter 與統一錯誤型別。
- [x] `P1-05` state machine、deadline、graceful finalize。
- [x] `P1-06` structured logs、redaction、unit/contract tests。
- [x] `P1-07` MCP 中繼工具（`mcp_list`／`mcp_call`）通過官方 `kit check` 的 `mcp` 階段。

驗證證據：

- `P1-01`：starter 四核心檔逐位元組保持（見 P0-00），`requirements.txt` 為 dependency pin；`kit check` `[PASS] files: 14 files`、`kit validate` rc=0。
- `P1-02`：`kit check` `[PASS] listen: websocket accepted 2 s after start`（< 120 s 門檻）。
- `P1-03`：EXP-005 baseline 實測 34.6M prompt 中 34.1M cache 命中（98.4%，`CACHE_MARK` 生效）；`recover()` 重試邏輯在 3 h 58 m 跑中未觸發致命錯誤（0 errored trials）。
- `P1-04`／`P1-07`：commit `97cbd38 P1-01: expose task MCP servers to all agent roles via mcp_list/mcp_call meta-tools`（serve.py＋108/−5；pyflakes 0；AST ok；未新增 >80 char 行）。以 `taskbridge.MCPClient` 於任務開始時 `initialize`＋`list_tools` 並快取目錄，模型透過兩個中繼工具按需發現與呼叫（避免 ~500 KB 目錄進 context）；**官方 `kit check` 於 22:3x 完成：`[PASS] mcp: mcp.txt written, done in 82 s with 13 request(s), 13814 in / 1211 out tokens`，`[WARN] mcp` 消除**；全套 `submission.yaml/files/build/model/listen/smoke/mcp` 7 階段全 PASS，只剩 `artifacts` WARN（尚未匯入 dev artifacts，符合 R-012 決策）。新映像 `plebench-serve:b8a6572ec27dd14a`，日誌 `~/projects/kitcheck4.log`。統一錯誤型別：`run_tool` 錯誤路徑含 `TaskError`/`MCPError`/`KeyError`/`ValueError`。
- `P1-05`／`P1-06`：commit `eb918d8 P1-05/P1-06: phase markers, key redaction, testable retry waits + contract fault-injection suite (10/10)`。DEVELOPMENT_PLAN P1 出口條件全部由 `tests/mock_contract_test.py` 注入驗證（mock model＋fake evaluator，離線）：model 429（SDK 燒盡後 `recover()` 再接手→done）、model 500/400（不合重試規則→有界 `error` 幀，~0 s）、model timeout（慢模型＋6 s 時鐘→6.0 s done）、tool error（exit 1 進入對話、執行不中斷）、斷線（`socket_close` 後伺服器存活並完成新任務）、cancel（**8 s 內**收 `done`，final=`(stopped: time is up)`，符合官方 10 s 窗口）。structured logs：`phase: plan|work|verify N|fix N` 標記狀態機；redaction：`safe()` 將 `$OPENAI_API_KEY` 從所有 log 幀移除（`redaction` 案例：key 藏在 429 錯誤 body 內，断言 log 不含 key、含 `<api-key>`）。`RETRY_WAITS` 可由環境覆蓋以供測試縮時。mock 10/10、pyflakes 0、AST ok。

### P2 — Baseline Agent Loop

- [x] `P2-01` project discovery 與檔案 inventory。
- [x] `P2-02` TaskSpec/deliverable/hard-gate 抽取。
- [x] `P2-03` planning/execution/context loop。
- [x] `P2-04` preflight verifier 與 bounded repair。
- [x] `P2-05` 四領域代表題 run（4/4：structural×2（0.3673／0.2573）、電機＝EXP-018 #2 **0.130435**（#1 重開機 INVALID）、水資源＝EXP-019 **0.837838**；全四題 capture≠{}、`ok`）。
- [x] `P2-06` baseline scorecard 與 failure taxonomy：`docs/P2_SCORECARD.md`（四題分欄表、均值 0.3982、六族量化 taxonomy、五條結論、P3 輸入）。

驗證證據：

- `P2-01`：每题 run 内 planner／worker 以 bash＋read_file 於容器內探索並逐檔盤點（EXP-016/017 轉錄：`phase: plan` 後 `ls`／`find`／`head` 序列，`plan:` 逐交付物列出路徑與格式）；離線側 corpus inventory 已由 §13 分級表（D／files／MB／MCP／InstKB，29 題全量、可重算）提供。**無獨立 index 產物**——盤點存在於轉錄與 plan 文字，此為本項的既定邊界。
- `P2-02`：`85d1cbd` GATE 角色把 instruction／templates 的硬性要求機械化為逐條 PASS/FAIL 驗收腳本（必要檔路徑／表頭欄序／值格式／排序／計數／低成本重算）；mock `clean`／`fix_round`／`gate_fallback`／`gate_exec` 重現抽取（fenced 區塊＋`compile()` 把關）、執行、無可用腳本時的有界回退全路徑。live 佐證由 EXP-018 起累積。
- `P2-03`：plan→work→gate→fix 狀態機（`phase:` 標記，EXP-016/017 轉錄可逐步重播）；context 管理雙軌：事後 cut（`context full: cut`，EXP-017 觸發 5 次撐住主幹）＋事前守門 `$CONTEXT_TOKENS`（`85d1cbd`；mock `ctx_budget`：小視窗下先 cut 再送、全程無 400；`context_full` 案例證明事後路徑未回退）。
- `P2-04`：交付前機械驗收＋有界修復：`MAX_FIX_ROUNDS=2`、`MIN_STEP_SEC`／`time_for()` 時間不足即不再開新輪、fix 呼叫以 `WRAP_UP_SEC` 收尾；mock `fix_round`（FAIL→fix 1→**重跑同一腳本**→PASS）、`gate_exec`（壞腳本不重跑、reviewer 接手一輪）。EXP-016/017 亦證明時間壓力下仍能保留成品交付（`serve_status=completed`）。
- `P2-05`：structural 兩題已分數化（EXP-016 frame-extension-method **0.3673**、EXP-017 eor-review-corrections **0.2573**，皆成功交付 grader 可讀 artifacts、`ok`）；電機（EXP-018）、水資源（EXP-019）補齊後本項才算 DONE。
- `P2-06`：§7 DEF-001～003 與 §5 EXP 表已構成 failure taxonomy 雛形（失敗族：提前放棄／預算燒盡／步驟配額／只讀不寫／防護誤計／hard-gate 未全過→0.6 權重歸零）；正式 scorecard（domain／deliverable／grader 分欄＋hard-gate pass rate）待四領域完成後建立。

### P3 — 工程驗證核心

- [x] `P3-01` unit normalization/dimensional checks — 內建於 ledger 機制（WORKER 強制 in-code 單位轉換；GATE 腳本帶 unit 檢查，live 於 EXP-021 抓到 `FAIL S14: elevations stated without a unit`）。
- [x] `P3-02` calculation/assumption/evidence ledger — `6741308`：WORKER 逐推導值追加 `/tmp/ple_ledger.tsv`，GATE 逐列從來源重算（禁抄現成值）。兩題 A/B 皆正向（見 `docs/P2_SCORECARD.md` §5）。
- [ ] `P3-03` hard-gate 與 rubric evidence matrix。（**提案待核准**：把「解讀/取值/義務陳述」變成帶檔案引用的假設清單，GATE 反問每条依據。）
- [ ] `P3-04` consistency verifier 與 impact-based retest。（待 P3-03 定案後設計。）
- [x] `P3-05` 與 P2 baseline 比較 — light rubric 兩題 ledger A/B 完成：0.130→0.348、0.838→0.919。heavy 側因 `eb918d8` heavy 錨無 gate 碼，需先補 gate-only heavy 錨才可比（尚未做）。

驗證證據：待補。

### P4 — 多格式工具能力

- [x] `P4-01` PDF/DOCX inspect/render/verify——範圍縮小：.docx 有 inspect（標題、段落）＋開檔驗證；.pdf 只做檔頭檢查、不做 render。dev set 只有 wind-diaphragm-shear 交 PDF，它的 0 分來自工程內容（造價∞、撓度不合理），不是 PDF 格式（EXP-058）。
- [x] `P4-02` XLSX formula/recalc/error checks——inspect 列出每張表的列欄數、公式數與錯誤值（#REF／#DIV 等）＋開檔驗證；不做 recalc（容器不一定有 LibreOffice）。
- [ ] `P4-03` image/drawing visual checks——**DEFERRED**：drawing 部分由 DXF inspect 涵蓋（圖層、實體、文字、範本比對）；dev set 沒有點陣圖交付（png／jpg／svg 0 題），不做影像檢查。
- [x] `P4-04` CAD/BIM parse/metadata checks——DXF inspect＋範本比對；IFC inspect、IFC4 WHERE 規則與文字檢查、幾何未掛上偵測、ifcopenshell 0.8 寫法提示；每輪 gate 自動跑（FAIL FORMAT）。
- [x] `P4-05` corruption、large-file、quota tests——交付檔開檔檢查（Office／zip 損毀、zip 內成員逐一開檔、50 MB 以上成員略過）、Office 重建提示；mock `format_zip`、`office_hint`、`out_cap` 等案例。

驗證證據：commit `39c24fa`、`c566eb5`、`4345316`、`9b8edae`、`1d4aeeb`、`e5ecb70`、`346b9d4`（日誌（七十三）～（八十七））；mock 58 PASS（全函式庫版同）；kit check 44／45 7 階段 PASS；全量檢查點 EXP-054＋補跑（日誌（八十八）、（九十））：29 題 0.0629，扣 judge 溢出兩題的 27 題 0.0675 vs EXP-039 0.0684；IFC 兩題格式障礙全部排除（mep 首次通過 schema、data-center 首次通過幾何讀取）。

### P5 — 完整 Dev Set 與回歸

- [x] `P5-01` 完整 29 tasks 首跑（EXP-029，Gemma，平均 0.038；日誌（四十八））。
- [x] `P5-02` offline artifact regrade——EXP-069：`eval/run.py --artifacts` 重評 EXP-066 的 9 題，7 題分數完全相同，fill、fire-test 只差本機 judge 的 2／4 項翻轉，核心 7 題 0.1156 vs 0.1116（日誌（九十七））。
- [x] `P5-03` scorecard：domain/deliverable/grader breakdown——`docs/P5_SCORECARD.md`（EXP-054＋補跑 29 題，日誌（九十一））。
- [x] `P5-04` fast representative regression set——`docs/P5_REGRESSION_SET.md`：核心 7 題（約 4.5–5 h）基準 0.1116（EXP-066）、擴充 2 題；金絲雀找到並修好「修正輪出錯跳過回滾」（EXP-066～068，日誌（九十六））。
- [x] `P5-05` failure Pareto 與前三大通用修復——Pareto 見 `docs/P5_SCORECARD.md` §2–3；三個候選皆已上線、使用者確認保留，效果皆未證實：1 紀錄缺口要明說（EXP-061，日誌（九十二））、2 來源條件 `S<n>`（EXP-062～064，日誌（九十三）、（九十四））、3 來源不一致 `D<n>`（EXP-065，fill 翻 W 類 9 分，日誌（九十五））。
- [x] `P5-06` 第二次完整 run 與回歸比較——EXP-070＋EXP-071：可比 24 題 0.0654 vs EXP-054 0.0613（+0.004，持平略升）、核心 7 題 0.1023（基準 0.1116，±0.03 內）；輸入 token +48%；Nextcloud／OpenProject 5 題因題目映像缺 pg13 與 Collabora 金鑰網址 HTTP 500 沒有量到（日誌（九十八））。

驗證證據：EXP-066～071（日誌（九十六）～（九十八））；`docs/P5_REGRESSION_SET.md`；`~/projects/exp070_results.json`、`exp070.done`、`exp071.done`。

### P6 — 最佳化與模型選擇

- [ ] `P6-01` 模型 A/B。
- [ ] `P6-02` prompt/context/cache A/B。
- [ ] `P6-03` workflow routing by task features。
- [ ] `P6-04` token/time/tool-call efficiency（實作見日誌（一百）；EXP-079 首次觸發上限、分數不變，日誌（一百零三）；EXP-081 預算掃描：30 分鐘後分數不再上升、token 持續增加，日誌（一百零五））。
- [ ] `P6-05` 三次重跑 mean/std/zero-rate 報告。

驗證證據：待補。

### P7 — 壓力、可靠度與安全

- [ ] `P7-01` resource-limit stress suite。
- [ ] `P7-02` long-run/boot-stop soak suite。
- [x] `P7-03` model/tool/MCP fault injection（2026-12-20：`tests/p7_mock_test.py`，對凍結版 mock 跑：5xx／連線中斷／bridge 錯誤／MCP 故障全部恢復；已知洞：模型回 200 但內容壞掉、tool call 參數形狀錯會中止該題，修正輪內出現時跳過 final check；日誌（一百一十））。
- [x] `P7-04` path/command/prompt injection suite（2026-12-20：惡意檔名與惡意 workdir 下 harness 自己的 shell 指令沒有執行任何注入；題目文字的 prompt injection 不會讓 harness 外洩金鑰或寫 `/tests`；已知洞：error frame／stderr 不遮罩金鑰（需 endpoint 回顯金鑰）；日誌（一百一十））。
- [x] `P7-05` secret/artifact/repository scan（2026-12-20：release 與 main 全歷史、release 樹，只計次數：proxy／judge／LiteLLM 金鑰、HF／GitHub／AWS／Google token、個人 email 皆 0；唯一命中是 4 題 `wiki_dump.sql` 的 Wiki.js 容器 RSA 金鑰，照匯出保留；日誌（一百零九））。
- [ ] `P7-06` blocker remediation 與全套重測（2026-12-20：P7-03／04 的已知洞經使用者決定維持凍結、不修；無需重測）。

驗證證據：待補。

### P8 — 凍結、最終驗收與提交

- [x] `P8-01` feature freeze 與 release branch（2026-12-17，`1995ac8`；`~/projects/entry-final` branch `release`）。
- [x] `P8-02` clean clone/build/start 驗證（2026-12-19，release `d307628` 的乾淨 clone，`kit check --rebuild` build／model／listen／smoke／mcp 全 PASS；日誌（一百零八））。
- [x] `P8-03` final fast/full regression（2026-12-19，乾淨 clone：pyflakes 0、mock 兩種環境全 PASS）。
- [x] `P8-04` final 29-task artifacts 與 offline regrade（EXP-083 artifacts 已提交於 release `d307628`；EXP-084 `eval/run.py --artifacts` 29 題全部可評，0.0733 vs 跑題時 0.0717，25 題相同、4 題為本機 judge 雜訊；日誌（一百零八））。
- [x] `P8-05` `kit artifacts` 通過（2026-12-19：29/29 可用、124 MiB；唯一警告是 permission-to-operate 的 `final_message.md` 為空，日誌（一百零七））。
- [x] `P8-06` `kit check` 顯示 `ready to submit`（2026-12-19，乾淨 clone `d307628`）。
- [x] `P8-07` final commit/tag/checksum/release note（2026-12-20：本機 annotated tag `submission-exp083`→`d307628`；checksum 與說明見 [docs/RELEASE.md](docs/RELEASE.md)；2026-12-20 已推上公開 repo）。
- [x] `P8-08` Kaggle Writeup 提交成功並確認狀態（2026-12-20：1,658 words、頂端 40 字元 SHA、Project Links 放 repo、封面＋Media gallery 4 張圖、第 0 節註明本機模型與 judge；repo 公開；Kaggle 頁面顯示「Submitted!」；日誌（一百一十二））。

驗證證據：見 §11 與日誌（一百零七）～（一百一十二）。

---

## 4. Quality dashboard

四題代表 baseline 已建（`docs/P2_SCORECARD.md`，2026-11-21）；29 題 dev mean 待 P5-01。

| 指標 | Baseline | Current | Release target |
|---|---:|---:|---:|
| Dev mean score | N/A（29 題未跑） | 0.3982（4 題代表） | 高於 starter，且無重大領域退步 |
| Hard-gate pass rate | heavy 兩題全未全過（016 B8／017 hard_pass 0） | 同左＝P3-03 靶心 | 持續上升 |
| Zero-score rate | main 線 0/4＝0% | 0% | 低於 baseline |
| Artifact-producing rate | main 線 4/4＝100% | 100%（quick 線暫停不計） | >= 95% |
| 3-run score std | N/A | N/A | <= 0.05 或較 baseline -30% |
| Boot success | N/A | N/A | 100/100 |
| Controlled mock completion | N/A | N/A | >= 99% |
| P0 defects | 0 | 0 | 0 |
| P1 defects | 0 | 0 | 0 |
| Secret scan findings | N/A | N/A | 0 |

---

## 5. Test status

| Suite | Cases | Pass | Fail | Last run | Evidence |
|---|---:|---:|---:|---|---|
| Static/lint/type | 3 | 3 | 0 | 2026-11-20 | 官方檔案 SHA-256、Python AST、LF scan；另 pyflakes 0（serve.py＋兩個 mock 測試）於 `eb918d8` |
| Unit | 9 | 9 | 0 | 2026-11-20 | quick 預算/閘門 mock（`tests/mock_quick_test.py`，quick worktree，含 `quota`） |
| Contract | 10 | 10 | 0 | 2026-11-20 | `tests/mock_contract_test.py`：429/500/400/timeout/tool error/cancel≤10s/斷線/context 溢出/redaction/狀態機 |
| Integration | 0 | 0 | 0 | — | — |
| Functional | 0 | 0 | 0 | — | — |
| Regression-fast | 0 | 0 | 0 | — | — |
| Regression-full | 0 | 0 | 0 | — | — |
| Stress | 0 | 0 | 0 | — | — |
| Reliability/fault | 0 | 0 | 0 | — | — |
| Security | 0 | 0 | 0 | — | — |
| Official kit | 7 | 7 | 0 | 2026-11-21 | `kitcheck7.log`：7 階段全 PASS（`6741308`，映像 `cf345aa2`），僅 `artifacts` WARN（R-012）；前次 `kitcheck6.log`（`85d1cbd`） |
| Contract (mock) | 14 | 14 | 0 | 2026-11-22 | `tests/mock_contract_test.py` 於 window_probe commit 全綠（新 `ctx_discover`＋偵測證明：舊碼該案 FAIL）；前 13/13 於 `6741308` |

---

## 6. Experiment log

完整實驗表：[docs/EXPERIMENTS.md](docs/EXPERIMENTS.md)。新實驗列加在那裡。

---

## 7. Defect and failure log

| ID | Priority | Area | Symptom | Root cause | Fix | Retest | Status |
|---|---|---|---|---|---|---|---|
| DEF-001 | P0 | quick harness／ARTIFACT+TIMEOUT | EXP-008 score 0.0：grader `ERR_NO_SUBMISSION`，全程 25 呼叫都在 `sed/cat/grep` 讀規則檔，最後一步（step 29）模型正要 `cat > gen.py` 產出交付物時被收尾呼叫（`tool_choice=none`）擋下，改以文字輸出 pseudo-`<tool_call>`，從未執行 | ① 15k out 預算對重工程題少一個數量級（完整版 327k）；② 無「交付檢查點」：預算燒一半仍無 write_file 也不強制先寫最小交付版；③ 收尾呼叫完全禁工具，恰好殺掉最重要的一次寫入；④ plan 8 呼叫對小模型無產出（全花在讀檔）；⑤（EXP-009）提前放棄：檢查點按預算 share 觸發，模型只燒 11–22% 就以純文字結束，檢查點從不生效 | 候選：① 交付檢查點（呼叫／token 半數無寫入→注入「立即寫最小交付」指令，75% 後只准 write）；② 收尾呼叫允許 write 類工具（write-only wrap）；③ 依任務量級調-budget（重題 60 min／80 呼叫／60k out）或快速版只跑輕題；④ quick 模式跳過 planner | v2（`8d34278`）同題實測仍 0.0（EXP-009）→ v3 交付閘門（`_writes == 0` 時打回純文字結束 ≤2 次）＋mock gate 案例，再重測 mock＋實測；v3（`16053ed`）已實作：mock 7/7（`gate`：打回 1/2 後補寫 `cat >` 送達 exec；`gate2`：只打回 2/2 上限後接受） ；實測（EXP-010）仍 0.0：模型改以**空 content 結束**，繞過 gate 的 `message.content` 非空條件；v4（`1ea5c67`）實測（EXP-011）仍 0.0 但模式再變：19 次帶工具呼叫誠實工作（696 s、gate 0 次），第 19 呼叫生成交付腳本途中 `stop=output`（17,931 out）截斷未執行 → 失敗族從「提前放棄」轉為「預算燒盡」，根因①主導；預算加檔（EXP-012，`25e3173`）仍 0.0：wall／out 未盡（1,353 s／45,130 out）、`stop=requests@41` ≪ 全域 76 ⇒ 步驟級份額（L581）觸發；模型分段寫腳本（`part2 ok`）未及執行即停 → 失敗族再轉為「步驟配額耗盡」，根因從①轉為配額結構 | IN_PROGRESS（v3 實測失敗、根因已定位；v4（`1ea5c67`）已實作：任何無工具結束（含空 content）都打回、空 assistant turn 不回放；mock 8/8（新增 `gate_empty`）；v5（`c476e8c`）mock 9/9（`quota` 精確重現 EXP-012 於 41 死因：verifier 份額耗盡＋空 verdict→曾被當 PASS）並修復：out-of-share 步驟的空 verdict 不再終止 fix 迴圈；實測 EXP-013（2026-11-20）：capped→fix round 照跑（修復生效），但仍 0 分——失敗族轉為「fix round 只讀不寫」（模型收到明確 gap 後仍零 write） | SCOPED-BY-ADR-010（2026-11-20 使用者選 (c)：heavy 題不再跑 quick，DEF-001 的 quick 側修復止於 v5；剩餘驗證＝EXP-015 light 題能否正常產出。`writes==0` 事件式指令為備選單變因，僅在 light 題也出現同樣症狀時才動）**→ EXP-015 實測（2026-11-20，light）：零交付重現（0.0／capture `files={}`）。症狀雖同（收到明確 gap 仍不寫），直接原因是三線防護被 `_writes` 誤計關掉（轉 DEF-002）——事件式指令在誤計未除前無從生效；ADR-010 revisit 條件成立，待使用者決策** |
| DEF-002 | P0 | quick harness／FILE＋HARD_GATE | EXP-015 #1b 全程 `checkpoint:`＝0、`gate:`＝0、`wrap-write:`＝0：零交付的三道事件式防護從頭未觸發，模型兩度收到 verifier「完全沒有交付物」清單仍 0 次 write，最終 capture `files={}`、0/208 分 | checkpoint（40/70%）、交付閘門、wrap_write 共用 `_writes == 0` 前題，而 `_writes` 由 `_WRITE_BASH` 對命令**文字**猜寫入：裸 `>` 會命中 python heredoc 本體裡的比較式與箭頭字串（#1b 呼叫 #26：1,953 字元指令、`if series[i]>=lim:`／`" -> "`，`>` 在第 572 字元）→ `_writes=1` 一次、整題防護永久失效；轉錄只記 `arguments[:200]` 令誤計不可見。#1a 的 `2>&1` 誤計是同一缺陷族；v6（`738534b`）只修掉 fd 重新導向與 bare `mkdir` 兩類 | **待使用者核准（本輪授權修復範圍＝fd/mkdir 類，換計數機制屬新策略）**：①建議真值化——`_writes` 改由 taskbridge capture 增量（交付路徑實際檔案變化）推導，不再解析命令文字；②保守方案＝匹配前剝除 heredoc 本體與引號字串再跑 `_WRITE_BASH` | **FIXED（quick v7 `7ab4ae6`，2026-11-20）**：真值計數如上（PLELAND 探針＋baseline 差分、即時重算、刪除回零、探針失敗留痕保持武裝）；驗證＝mock **16/16**＋偵測證明（`heredoc`／`landflip`／`fixflow` 於 v6 全 `[FAIL]`）＋#1b 36 呼叫離線重放（root `/app/files/`：全程 landed=0）；順帶 `wrap_write` 限定 deliver 步驟＋每步一次性 | LIVE 重測待 quick 復活（同參單次，`DELIVERABLE_PATHS=/app/files/`）；quick 依使用者指示暫停中 |
| DEF-003 | P1 | main harness／RESOURCE（context window） | 兩次 main 正式 run 的**尾聲**都撞到 Strata 262,144 視窗：EXP-016 最終 prompt 261,799（僅剩 337）；EXP-017 `harness error after its summary: BadRequestError: 400 … request exceeds the context window: prompt (262159 tokens) leaves no room to answer in the context (262144)`；proxy 整 run 另有 9 次 400（全為 context overflow、LiteLLM 各重試 3 次） | 本機模型視窗固定 262,144，而 starter 只在 400 **之後**被動剪舊 tool 結果（EXP-017 轉錄 5 次 `context full: cut N old tool results`＝cut 5/2/1/1/1），沒有 headroom 規劃、沒有步驟級 prompt 上限；長 run 的 transcript 單調成長 ⇒ 收尾階段必然頂到天花板。實際損失＝EXP-017「summary 之後的最後一輪自我驗證／迭代」無法執行（交付已寫入、評分不受影響：`exception_info=None`、`serve_status=completed`） | **未動碼（待核准）**：① prompt 預算守門（目標 ≤ n_ctx − 安全邊際，事前剪／摘要而非事後 cut）；② 舊 tool 結果摘要化取代整筆 cut；③ 收尾前預留 headroom（最後 N 呼叫不得再讓 context 成長）。**不得對 262,144 overfit**：那是本機 Strata 常數，正式宣告模型視窗不同 | 下次 main run：`serve.log` 不得再出現 `harness error: BadRequestError … exceeds the context window`，並確認收尾自我驗證輪次保住 | ~~FIXED-PENDING-LIVE（`85d1cbd`）~~ **REOPENED→REFIXED（2026-11-22）**：EXP-023 #2 的 116×400 證明守門在 live 从未生效——根因不只是「沒設」而是**設不到**：serve 容器 env 只含模型鍵值＋`submission.yaml` `env:` 表，外層 shell 變數進不去（日誌（二十五）①）。修復＝`window_probe()`：首呼前向端點 `/v1/models` 查視窗（優先 id==MODEL、否則最小；顯式 `$CONTEXT_TOKENS` 仍優先；失敗→0＝退回被動，零回歸）＋margin 預設改自動 `max(8000, window/12)`（est chars/4 低估 code-heavy）。mock `ctx_discover` 14/14＋舊碼偵測證明；`CTX_MARGIN_TOKENS` 0＝自動。live 判準：轉錄見 `context window: 262144 tokens (announced…)`、egress 0 筆 exceeds-context 400、收尾自我驗證輪保住；若 egress 擋 GET（見 日誌（二十五）⑤）→ 退回被動並另案核准 `submission.yaml` env。**REOPENED（2026-11-22 17:46，EXP-023 #3 首次 live）**：轉錄＝`context window: not announced by the endpoint; reactive path only`——探測有回應（非 probe failed）但 **LiteLLM 從 `/v1/models` model 條目剝除 `max_model_len` 等欄位**（strata 直連預探有宣告、代理後沒有）＝守門在 live 依然無視窗值、#2 型 116×400 飽和風險原樣；退回被動＝零回歸已證。解法待拍板：① proxy 對 `/v1/models` 透傳 extra 欄位（改 LiteLLM 配置／中間層）② `submission.yaml` `env:` 帶視窗值（R-009 需核准，且 dev／正式需可切換）③ 首 response usage 推窗（未設計） **2026-11-22 補強（Gemma／Ollama）**：`learn_window`（`07e873f`）從第一個 400 學窗；但 EXP-026 #1 發現 **Ollama 在 prompt＋生成碰到 `num_ctx` 時不回 400，而是回 200＋`finish_reason=length`、生成被截短**（3 次停在 65,535 token，harness 要 32,000）⇒ 學不到窗、之後每次都貼著 64K 送。修正：回覆 `length` 且 `completion_tokens + CUT_SLACK(16) < max_out` ⇒ 視為撞窗，`learn_window(messages, made, "a reply cut at the window")`（視窗＝送出 est＋已生成）。mock 新 `ctx_trunc`（`MOCK_CTX_TRUNC`）**20/20**；舊碼偵測證明＝同案例 8 次截斷 vs 新碼 1 次。**2026-11-23 補強（EXP-027 #1）**：heavy 題 worker 以 heredoc 寫整份檔，舊 tool call 參數佔滿 64K 而 `shorten()` 只剪工具結果 → 227 次超預算只剪得動 16 次、撞窗截斷 146 次、被截斷的 call 照跑 198 次。修正：`shorten()` 以 `cut_args()` 一併剪舊 call 參數（仍為合法 JSON）；`length` 回覆中的 tool call 不執行、改送 `CALL_CUT`。mock `call_cut`／`args_cut`，**23/23**，舊碼兩案皆 FAIL。|

Failure taxonomy：`BOOT / PROTOCOL / MODEL / TOOL / MCP / FILE / FORMAT / CALCULATION / HARD_GATE / RUBRIC / RESOURCE / TIMEOUT / ARTIFACT / PLATFORM / UNKNOWN`

---

## 8. Risks and blockers

| ID | Risk/blocker | Impact | Owner | Next action | Status |
|---|---|---|---|---|---|
| R-001 | Kaggle 要求身分驗證 | 影響正式提交 | Solo | 提交前完成 Kaggle 身分驗證 | CLOSED（2026-12-17 手機已驗證） |
| R-002 | 工作區位於 Windows `D:` | 官方建議 WSL2 Linux filesystem | Solo | 已改在 WSL `~/projects/` 開發，Windows 端只放規劃文件 | CLOSED |
| R-003 | 本機模型費用/配額未知 | 無法估算完整 dev run 成本 | Solo | 單題 baseline 記錄 tok/s 與 wall time | CLOSED（EXP-005：out 326,888 tok／14,310 s＝22.8 tok/s wall；in 34.6M、cache 命中 98.4%；換算 DeepSeek flash 單題 $0.19–0.38、29 題 $5–25） |
| R-004 | Rules 頁需登入確認 | 資格/提交細節可能遺漏 | Solo | 官方 `docs/rules.md` 全文已讀＋ple-bench.com 賽期/3-run 已記錄（日誌（二十六））；**2026-11-22 Kaggle Overview 全文已讀（含提交管道、Timeline、評分兩階段、贊助模型，日誌（二十八））**；剩 Kaggle Rules tab 法務條款未逐條讀 | PARTIAL |
| R-005 | WSL 內未偵測到 uv 與 Harbor | 尚不能執行官方 kit 和 eval | Solo | 已安裝 uv 0.13.8 與 Harbor 0.20.0（官方 pin）| CLOSED |
| R-006 | Hugging Face 資料 access | 29 題已解壓且雜湊全數吻合 | Solo | 使用本機 `--tasks-dir` | CLOSED |
| R-007 | WSL 全面報 ERROR_FILE_NOT_FOUND（見 §12） | 所有 Linux 端工作暫停 | Solo | 根因為 `System32\wsl.exe` 缺少同目錄 `wslservice.exe`；改用 `C:\Program Files\WSL\wsl.exe` 後全部指令正常 | CLOSED |
| R-008 | Store 版 PowerShell 套件損壞（`pwsh.exe` alias 失效） | OpenCode shell 階段的 spawn 失敗 | Solo | 已在 `~\.config\opencode\opencode.json` 設定 `shell` 指向 `C:\Program Files\PowerShell\7\pwsh.exe` 繞過 | WORKAROUND |
| R-009 | 本機模型與官方評測模型不同（IQ3 量化 27B vs Claude Opus 5.5） | 本地分數僅供相对比较，不可外推正式分 | Solo | 每輪固定同一模型與設定做 A/B；正式提交前另評雲端模型 | OPEN |
| R-010 | 29 題 agent 時限皆 6 h，本機 ~20 tok/s | 單題全跑可能數小時，dev run 成本高 | Solo | 實測（EXP-005）：單題 3 h 58.5 m、out 僅 327k tokens → 本機串行 29 題要數天。對策：改接付費 API（DeepSeek flash 併發 2500）可 8–16 題並行、一晚跑完；或 `MAX_OUTPUT_TOKENS`／task 子集控制 | OPEN |
| R-012 | dev artifacts 由本機 strata（透過 `claude-opus-5-5` 別名）產生，而 entry 宣告模型是 `google-cloud/claude-opus-5-5`；官方規則「Call only the model you declared」 | 若把 strata 產物直接匯入 `artifacts/` 提交，與宣告模型不符，違反 fair-play 且 manifest 記錄 `model_api=claude-opus-5-5` | Solo | 本地 strata 只用於迴圈驗證與 P1 對照（維持 `--no-export`）；產生正式 artifacts 前把 proxy 上游換回真 Vertex（`aiplatform` API 目前 DISABLED，需先開通）後重跑 dev set。**2026-11-22 依 Kaggle Overview 修正：官方明文允許本機／個人 API 模型產生 `artifacts/` 後再切換 `model_api`（不取消資格），條件＝Writeup 註明本機模型與 judge ⇒ 本風險的前提不成立；剩餘風險轉由 R-014 追蹤** | MITIGATED |
| R-013 | 官方必要檔列「`serve.py`, `harness.py`」（另處寫作 `serve.py / harness.py`），本 repo 無 `harness.py`（入口為 `serve.py`＋`taskbridge.py`） | 若實為必要檔，Stage 1 資格檢查不過 | Solo | 對照官方 `submission-template`／sample_submissions 與 `kit check` 判定；必要時加 `harness.py`（不動核心邏輯） | OPEN |
| R-014 | Stage 2 會以宣告模型「re-runs a random dev sample live」做重現性檢查（失敗或 hard-code 即 DQ），未說明與已提交 artifacts 分數的容差 | 若 artifacts 由本機模型產生、即時重跑換成宣告模型，分數／產物差異大，可能被判重現性不符 | Solo | 最終 `artifacts/` 以目標 `google-cloud/<id>` 模型重產；或向官方 Discussion 確認容差 | OPEN |
| R-016 | WSL 虛擬磁碟 `D:\WSL\Ubuntu\ext4.vhdx` 放在 D 槽（931.5 GB，大部分是個人資料），動態 VHDX 只長不縮 | D 槽塞滿時 WSL 整個 I/O error，進行中的 run 失效（2026-11-22 EXP-025 #1） | Solo | **根因**：Linux 看到 1 TB 虛擬磁碟，BuildKit 依此推算的快取清理上限遠大於 D 槽實際剩餘，且未設 `daemon.json`，建置快取堆到 145 GB。**已上三道防護（2026-11-22）**：① `/etc/docker/daemon.json` `builder.gc` `defaultKeepStorage: 20GB`（`docker buildx inspect` 確認 Reserved Space 20GiB）；② `~/projects/disk_guard.sh [min=40]`：以 `/mnt/d/...`（drvfs，反映 D 槽真實剩餘）檢查，不足即拒絕發射，每個 `.start` 開頭呼叫；③ `~/projects/watch_run_disk.sh <pid> <log> [min=10]`：取代舊 watcher，每 60 s 檢查 D 槽，跌破門檻即 TERM 該 run（Harbor 會取消 trial 並清容器）。需要還空間給 Windows 時仍走 `fstrim`→`wsl --shutdown`→系統管理員 `Optimize-VHD -Mode Full`；sparse 維持關閉 | MITIGATED |
| R-015 | Stage 2 依「平均分×平均成本」Pareto 前緣排名，平均分 ≥0.138 才有獎項資格；每題容器 2 CPU／4 GB RAM | 成本與資源占用直接影響名次；harness 若在 4 GB 內 OOM 即該題 0 分 | Solo | P6 納入 token／成本報告與 score-vs-cost 曲線；本機評測確認容器資源限制與 Stage 2 一致 | OPEN |
| R-011 | Windows→WSL 的 TCP bridge（`forwarder.py`）會失活，導致上游 `Connection error` | 評測期間模型呼叫全部 500，smoke 600 s 內 0 次成功呼叫 | Solo | 已改寫為 supervisor 版：用 `Get-NetIPAddress` 偵測 `vEthernet (WSL*)`/`vEthernet (Default Switch*)` 並逐個 bind，每 300 s 重新檢查並自動 rebind。2026-11-18 換 distro 後 bridge 又失活一次，重啟後（pid 2632）自動綁上新位址 `172.23.0.1` 與 `172.23.80.1`（Default Switch 網段已從 `172.26.128.1` 改變），新 distro 全鏈路再次 200。排程方案失敗：`schtasks /create`（cmd 與 `Register-ScheduledTask` 兩種）一律回「存取被拒」，代表本機群組原則禁止一般使用者建立排程工作（已確認 `PLE_Model_Bridge` 不存在）。改用等價方案：HKCU 啟動鍵 `HKCU:\Software\Microsoft\Windows\CurrentVersion\Run\PLE_Model_Bridge = pwsh -File start-watchdog.ps1`（已寫入並回讀確認），開機後由 `watchdog.ps1`（30 s 巡邏、必要時重啟 `forwarder.py`）負責保活；目前 forwarder pid 2632、watchdog pid 28964 在跑。 | MONITOR |

---

## 9. Decisions

| ID | Date | Decision | Reason | Revisit trigger |
|---|---|---|---|---|
| ADR-001 | 2026-11-16 | 採單 Agent state machine 起步 | 可測、可觀察、較低複雜度 | 數據證明多 Agent 明顯改善 |
| ADR-002 | 2026-11-16 | hard gates 優先於成本最佳化 | 未通過 hard gate 會失去最佳化分 | hard-gate pass 已穩定後 |
| ADR-003 | 2026-11-16 | 以官方 starter 建 baseline | 降低 protocol/提交風險 | starter 無法滿足必要功能 |
| ADR-004 | 2026-11-16 | 01/01 feature freeze | 為最終可靠度與提交留緩衝 | 官方日期變更 |
| ADR-005 | 2026-11-17 | 開發環境固定在 WSL `Ubuntu-24.04`（`~/projects/`），Windows `D:` 只放規劃文件 | 該发行版的 14 GB vhdx 持有全部專案資料；新的 `Ubuntu`发行版無資料 | 官方要求其他 Linux 環境 |
| ADR-006 | 2026-11-17 | 不修改 `submission.yaml` 的模型宣告，改用 LiteLLM 別名代理接到本機 strata 模型 | 保持 starter 逐位元組不變，本地與官方只差上游端點；Proxy 設定與 `kit/model_proxy/start.sh` 同版（litellm 1.90.0） | 需要可比較雲端模型分數時 |
| ADR-007 | 2026-11-17 | Harbor 依官方 `HARBOR_VERSION` 釘在 0.20.0（外加 `websockets`） | 新版 Harbor 與 kit 的 agent/environment 介面不符 | 官方 repo 升級 pin |
| ADR-008 | 2026-11-18 | 開發发行版改為 WSL `Ubuntu`（26.04.1 LTS）；舊 `Ubuntu-24.04` 只作為資料來源保留 | 使用者明確要求換 distro；實測新 distro 可用：Docker 官方 apt repo 已有 `resolute` 通道（docker-ce 29.10.0）、Harbor 0.20.0 可裝、`kit check` 前 6 階段全 PASS | 新 distro 出現套件不相容（尚未發生） |
| ADR-009 | 2026-11-19 | 快速版走 `quick` branch＋`ple-solo-harness-quick` worktree：內部預算 30 分鐘／40 次呼叫（含重試與收尾）／15,000 累計輸出 tokens，保留 5 分鐘＋4 呼叫＋4,000 tokens 收尾；單次呼叫輸出≤2,000、逾時≤180 s；`submission.yaml` 與 main branch（正式提交設定）完全不動 | 本機 strata 完整版單題 3–4 h，dev 迴圈太慢；先跑快速版評估、再對收斂版跑完整版生成 artifacts | 快速版分數明顯掉到不可用（<基線 −0.1），且原因無法在完整版修復 — **已觸發，由 ADR-010 接手** |
| ADR-010 | 2026-11-20 | 依 ADR-009 revisit 使用者選 (c)：**quick 只跑 light 題（§13 分級 14 題）**；heavy（14 題）固定走 main 完整版；uncertain（1 題）以 quick 探測一次，失敗即歸 heavy、不反覆修 harness | EXP-013 證明配額結構已修好但模型在 heavy 題（294 activities／6 檔／zip）於任何 quick 預算下不產出（6×0 分，含 v5）；在 heavy 題繼續燒 quick 無資訊價值 | light 題的 quick run 仍 0 交付（EXP-015 失敗）→ 重新評估 quick 是否值得保留。**2026-11-20：revisit 條件已成立**（#1b light 題 0.0／零交付，主因 DEF-002 誤計關掉防護）；DEF-002 已修（v7 `7ab4ae6`）但 **quick 依使用者指示暫停開發與正式評測**，EXP-015 #1/#2/#3 與 uncertain 探測全部暫止；本輪資源轉入 main dev 子集（EXP-016/017）；quick 是否復活待使用者決策 |
| ADR-011 | 2026-11-22 | 本機 dev 的 judge 固定用 **Gemma**（`gemma-4-26b-judge` → Ollama `gemma4:26b-64k`），跑題模型同為 Gemma；不改用付費 Opus 5.5 judge，也不為對照舊錨點切回 Qwen judge | 使用者選擇（不花 API 費用、免分時開 Strata）；官方 judge 是 Claude Opus 5.5，本機 judge 只需在 Writeup 註明 | 已知偏差：Gemma judge 只看 verifier 的 `.pdf.txt` 渲染，會把合法 docx 判成「沒有 .docx」（EXP-024 #1/#2 item 8，每 run 少 1 分）。⇒ Gemma 時期分數只彼此比較，不與 Qwen judge 時期的錨點（0.838／0.919 等）直接比；若需要接近官方分數或發現更多 judge 誤判，再評估換 Opus judge。另：跑真 Nextcloud 的 5 題，grader 會把整份 `db_diff.txt` 給 judge，超過 Gemma 64K ⇒ 本機不評分、只看可靠度（日誌（三十四）②⑥） |

---

## 10. Weekly review template

範本與日誌寫法：[docs/progress-log/README.md](docs/progress-log/README.md)。

---

## 11. Final submission record

- Competition rules checked at：官方 `docs/rules.md`（`google-research/ple` `8320f04`）與 Kaggle Overview（2026-11-22，日誌（二十六）、（二十八））
- Official deadline checked at：2027-01-05 23:59 UTC（台灣 01/06 07:59），Kaggle Writeup 頁面 2026-12-20 再確認
- Final commit：`d307628e8c02f908fc8a0cb8e3abbc7502a5bbbe`（branch `release`，harness 凍結於 `1995ac8`）
- Final tag：`submission-exp083`（annotated）
- **目前提交版＝Neon 版（2026-12-30 使用者按 Update Submission）**：commit `424e7c9feb0785fadade552c60d21c7f5c3878d7`（branch `release-neon`、tag `submission-neon`），`google-cloud/gemini-4-neon`；與 `d307628` 只差 `submission.yaml`（日誌（一百一十三））
- Repository checksum：`git archive --format=tar d307628` SHA-256 `90d9f877…fa43e`（全文見 [docs/RELEASE.md](docs/RELEASE.md)）
- Model API：`google-cloud/gemma-4-26b`（artifacts 由本機 Gemma 4 26B A4B Q4_K_M 產生，Writeup 已註明）
- Dataset commit：dev-set digest `85ad6d96…c01a48`（`artifacts/manifest.json`）
- Artifact manifest digest：`artifacts/manifest.json` SHA-256 `374ca169…d3be`；harness digest `a4cbc929…ab051f66`
- `kit artifacts` result：29/29 可用、124 MiB；唯一警告 permission-to-operate 的 `final_message.md` 為空
- `kit check` result：ready to submit（乾淨 clone，EXP-084）
- Offline regrade result：29/29 可評，0.0733（跑題時 0.0717）
- Submission timestamp：2026-12-20（使用者在 Kaggle 按 Submit）
- Kaggle submission/entry ID：Writeup `new-writeup-1795329643699`（https://www.kaggle.com/competitions/physical-engineerings-last-exam/writeups/new-writeup-1795329643699）
- Final leaderboard result：待公布（Stage 1 01/19、Stage 2 01/26）

---

## 12. Incident log

見 [docs/INCIDENTS.md](docs/INCIDENTS.md)。

---

## 13. Dev-set triage（ADR-010，2026-11-20）

見 [docs/DEV_SET_TRIAGE.md](docs/DEV_SET_TRIAGE.md)。
