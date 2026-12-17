# Kaggle Writeup 三張必附圖的素材（2026-12-15）

本檔只整理資料與圖的草稿，不含最終 PNG。三張圖：(1) 架構圖、(2) score-vs-cost 圖、(3) 29 題 dev 失敗分解圖。

通用說明：

- 本機 Gemma 4 26B 跑題＋Gemma judge（ADR-011），分數只做相對比較，不能當官方分數。
- 資料檔：`docs/writeup/score_cost.csv`（層級表）、`docs/writeup/tasks29.csv`（逐題）。
- 資料在 WSL（`~/projects/`），不在本 repo；重算方式寫在各節開頭。數字若與舊文件不同，兩個都列、註明差異，舊文件未改。
- 狀態：未提交 git。

---

## 1. 架構圖

資料來源：

- `serve.py` 的 `solve()`（2744–3160 行）與 `agent()`（2529 行起）；常數與函式名都照原檔寫。
- `taskbridge.py`：`Session`（`instruction`、`workdir`、`limits.agent_timeout_sec`、`time_left()`、`final_message`）與 `run(solve)`、`done` 訊息。
- `README.md` 只有文件入口與狀態（仍寫 P0），沒有流程描述，沒有採用。
- 各元件的由來：`docs/progress-log/2026-11.md`（日誌編號見圖下說明）。

重算：圖不是由資料算出，是人工對照程式。更新程式後用 `grep -nE "PLAN_SHARE|CHECK_SHARE|MAX_FIX_ROUNDS|FIX_ROUND_SHARE|REVIEW_ROUNDS|GAP_SENDS|RESEND_SHARE|FINAL_CHECK_SEC|MAX_REPEATS|WRAP_UP_SEC|CALL_TIMEOUT_SEC" serve.py` 重核數值。

沒有畫進圖的（太細或與流程主幹無關）：`window_probe`／`shorten`／`recover` 的上下文視窗處理、`IFC_HINTS`、MCP 工具（`MCP_TOOLS`）、`install_formats` 失敗時略過。

```mermaid
flowchart TD
  START(["taskbridge.run(solve)<br/>Session：instruction、workdir、limits.agent_timeout_sec"]) --> MCP["setup_mcp<br/>連題目的 MCP 伺服器"]
  MCP --> PLAN["phase: plan<br/>PLANNER（READ_ONLY 工具）<br/>until(1 - PLAN_SHARE) 收尾，PLAN_SHARE=0.1"]
  PLAN --> SECT["plan_section：S 來源條件、D 來源不一致<br/>組成 src_gate（給 GATE）與 src_check（給 VERIFIER）"]
  SECT --> FMT["install_formats<br/>寫入 /tmp/ple_formats.py<br/>（inspect、start 兩個子命令）"]
  FMT --> WORK["phase: work<br/>WORKER + FORMATS_WORK（TOOLS）<br/>until(CHECK_SHARE) 收尾，CHECK_SHARE=0.25"]
  WORK -.->|"worker 自行呼叫"| FTOOL["ple_formats.py inspect 檢視交付檔<br/>ple_formats.py start 範本 輸出檔：從範本起手"]
  WORK --> MISS{"missing_files(named)<br/>FILES_CHECK：題目指名的檔案<br/>缺、空或打不開？"}
  MISS -->|"有，且 time_for(until(CHECK_SHARE / 2))"| PUSH["MISSING 訊息<br/>worker 補寫（只推一次）"]
  MISS -->|"沒有，或時間不足"| LOOP
  PUSH --> LOOP
  LOOP{"round_num 在 1 到 MAX_FIX_ROUNDS=5<br/>且 time_for(until(CHECK_SHARE / 2))？"}
  LOOP -->|"否"| FINAL
  LOOP -->|"是"| GATE

  subgraph CHECK["檢查階段：前後 guard save／restore，檢查角色改的檔會還原"]
    GATE["phase: gate N<br/>check_script 還沒有且 time_for(until(CHECK_SHARE / 4))：GATE 角色寫檢查腳本（gate_script）<br/>寫不出能編譯的腳本：GATE_REPAIR 修一次"]
    GATE --> RUN["gate_run：python3 /tmp/ple_gate.py<br/>得 verdict 與 crash"]
    RUN --> REP["crash：GATE_RUN_REPAIR 修一次（run_fixed）<br/>FAIL 行像腳本自身錯誤：GATE_EXC_REPAIR 修一次（exc_fixed）<br/>CHECK_SELF 的行不限；CHECK_EXC 的行只計先前送過的（gap_key 在 sends 內）"]
    REP --> NOV{"verdict 是 None？"}
    NOV -->|"是，且 time_for(until(CHECK_SHARE / 2))：沒有可用腳本"| VER["phase: verify N<br/>VERIFIER 唯讀人工檢查"]
  end
  NOV -->|"否"| MERGE
  VER --> MERGE
  NOV -->|"是，但時間不足：直接結束迴圈"| FINAL

  MERGE["併入機械檢查（不靠 model 的腳本）<br/>missing_files：FAIL DELIVERABLE<br/>template_gaps（TEMPLATE_CHECK）：範本缺的鍵、工作表、表頭、圖層<br/>format_gaps：FAIL FORMAT<br/>FAIL TEMPLATE 開頭的行不在 KEEP_SENDING，未變時會被 drop"]
  MERGE -.-> FG["format_gaps 用 ple_formats.py inspect 掃：<br/>題目指名的檔與同資料夾的 .ifc／.dxf<br/>output、outputs、submission、deliverables 下的 .ifc／.dxf<br/>與 named_scripts 題目指名的 .py（compile 失敗：SYNTAX，成為 FAIL FORMAT）"]
  MERGE --> PASS{"verdict 為 PASS 或空<br/>或 not time_for(WRAP_UP_SEC)？"}
  PASS -->|"是"| FINAL
  PASS -->|"否"| DEDUP["逐行比對上輪已送的 FAIL 行<br/>未變的行：剩餘時間大於 until(RESEND_SHARE) 且已送少於 GAP_SENDS 次，附 UNCHANGED_NOTE 再送<br/>其餘 drop（FAIL DELIVERABLE、FAIL FORMAT 一律再送：KEEP_SENDING；FAIL TEMPLATE 不在其中）"]
  DEDUP --> STUCK{"gaps 全被 drop？"}
  STUCK -->|"否"| BEST
  STUCK -->|"是，且 plenty（剩餘大於 until(RESEND_SHARE)）、reviews 少於 REVIEW_ROUNDS=2、time_for(until(CHECK_SHARE / 2))"| REVIEW["phase: review N<br/>VERIFIER 唯讀審查 + REVIEW_NOTE<br/>找沒送過的新缺口"]
  STUCK -->|"是，但審查條件不成立"| FINAL
  REVIEW -->|"有新缺口"| BEST
  REVIEW -->|"沒有"| FINAL
  BEST["not worse(now, best)：guard save 到 BEST_SNAP<br/>保留最佳版本（同分取較新）"]
  BEST --> FIX["phase: fix N<br/>work 對話收到缺口清單（同一個 worker 對話）<br/>FAIL FORMAT 附 FORMAT_NOTE 與 ifc_hints；Office 檔打不開附 OFFICE_HINT<br/>round_until = max(WRAP_UP_SEC, left - total x FIX_ROUND_SHARE)，FIX_ROUND_SHARE=0.125"]
  FIX --> APIERR{"修正輪拋 openai.APIError？"}
  APIERR -->|"是：記 fix N stopped"| FINAL
  APIERR -->|"否"| LOOP

  FINAL{"best 存在、fixed_after 為真<br/>且剩餘時間大於 FINAL_CHECK_SEC=90？"}
  FINAL -->|"是"| FC["final check：missing_files、template_gaps、format_gaps、deliverable_sizes<br/>gate_run 只在 best 的 script 與 check_script 都不是 None 時重跑"]
  FC --> WORSE{"worse(now, best)？"}
  WORSE -->|"是"| RB["guard restore BEST_SNAP<br/>summary 換成 best_summary"]
  WORSE -->|"否"| DONE
  FINAL -->|"否"| DONE
  RB --> DONE
  DONE(["回傳 summary<br/>taskbridge 送 done 與 final_message"])

  subgraph AG["每次 agent() 呼叫（plan、work、gate、verify、review、fix 共用）"]
    A1["left 小於 until：附 WRAP_UP 訊息、tool_choice=none<br/>wrap-up 呼叫最長 WRAP_UP_SEC=240 s"]
    A2["單次呼叫沒回覆超過 CALL_TIMEOUT_SEC=1200 s：停掉重送"]
    A3["工具結果附 minutes left for this step 提示<br/>fix 輪倒數到 shown=WRAP_UP_SEC，不顯示 FIX_ROUND_SHARE 上限"]
    A4["write_file 與前面連續相同呼叫達 MAX_REPEATS=2：不執行，回 REPEATED"]
    A5["回覆只宣告還有工作（unfinished）：UNFINISHED 推回，最多 MAX_PUSHES=2"]
  end
  WORK -.-> AG
  FIX -.-> AG
```

元件為何存在（日誌編號見 `docs/progress-log/2026-11.md`）：

1. **plan 與 S／D 清單**：planner 列 `## Source conditions`、`## Source discrepancies`，harness 編號後放進 gate／verify／review 訊息，因為只改提示時 gate 不會逐條檢查（EXP-062／063，日誌（九十四）、（九十五））。
2. **gate 由 model 寫成腳本、每輪重跑同一支**：驗收判斷機械化、不隨每輪模型心情浮動（日誌（四十七）首次走完整圈）；`guard` 讓檢查角色改過的檔還原（（四十四））；腳本寫不出、跑不起來、FAIL 行是腳本自身錯誤時各給一次修復（（四十六）、（六十四））；腳本印 PASS 或 FAIL 後當掉不再當成完整判決（（六十二）、（九十九））。
3. **機械檢查疊在 model 腳本之上**：`FILES_CHECK` 實際打開交付檔（（四十九）、（六十八））、`TEMPLATE_CHECK` 比對範本（（六十六））、`FAIL FORMAT` 由 harness 每輪自己跑 `inspect`（（七十七）、（七十九））；`.py` 只查題目指名的檔，因為 EXP-072 的片段檔造成假警報（（九十九）④）。
4. **修正輪、重送上限與審查輪**：未變的 FAIL 行附說明再送、上限 `GAP_SENDS`（（六十四））；所有行都卡住時改跑唯讀審查找新缺口（（八十九））。
5. **最佳版本保留與 final check 回滾**：後面的修正輪會把較好的版本改壞（（八十）、（八十一）、（八十二））；修正輪出錯也要走最終檢查與回滾（（九十六）⑤）。
6. **`FIX_ROUND_SHARE` 修正輪時間上限**：EXP-070 有 8–9 個失控修正輪佔 66% 的修正輪模型時間（（一百）、P6-04）。上限實測沒觸發；剩餘分鐘提示改為 `shown` 以免提示本身讓修正輪變短。
7. **重複寫入偵測與「宣告未做」推回**：避免同一段內容連寫數十次（（八十一）B）與寫了「Next Steps」就收工（（四十））。
8. **WRAP_UP、`CALL_TIMEOUT_SEC` 與時間份額**：評測端會丟掉靜默 1800 s 的呼叫，故單次呼叫 1200 s 上限（（六十））；`PLAN_SHARE`／`CHECK_SHARE` 讓規劃、工作、檢查各有預算，題目最多 6 小時。

與使用者原描述的順序差異：唯讀審查輪（`phase: review`）在程式裡是在檢查階段內、「所有缺口行都被 drop」時才跑，不是修正輪之後固定一步；輪數上限 `REVIEW_ROUNDS=2`。圖照程式畫。

---

## 2. score-vs-cost

資料來源（WSL，唯讀）：

- `~/projects/exp{039,054,055,057,060,070,071,078}.done`：每行 `done <task> rc=.. run=runs/plan-verify-... end=..`；同題多筆以最後一筆為準（EXP-078 的題名帶 `#n` 後綴，已去掉）。
- `~/projects/ple-reference/<run>/results.json` 的 `tasks[0]`：欄位 `score`、`measured`、`status`、`kind`、`seconds`、`tokens.input`／`tokens.cache`／`tokens.output`。`tokens.input` 含 cache 命中的部分（EXP-039 備註的 cache 95% 即此）。
- `~/projects/exp070_results.json`（dict：task → {rc, score, status, sec, inp, out, run}）：與 `results.json` 逐題比對一致。
- `~/projects/rows060.json`：領域與評分器類型（`grading`）。
- 對照文件：`docs/EXPERIMENTS.md`（EXP-039／054／060／070／071／078 各列）、`docs/P5_SCORECARD.md`、日誌（九十八）、（一百零二）。

重算方式：對每個版本，逐題取 `.done` 指到的 run 的 `results.json["tasks"][0]`；`measured` 為假（映像建不起來、judge 溢出、評測端取消等）的題記 0 分。組合規則：

| 版本 key | 組成 |
|---|---|
| 039 | `exp039.done` |
| 054raw | `exp054.done` |
| 054c | `exp054.done`，換入 `exp055.done` 的 foundation-strategy、`exp057.done` 的 engineers-estimate-check、`exp060.done` 的 4 題 OpenProject（P5_SCORECARD 版本） |
| 070raw | `exp070.done` |
| 070+071 | 070raw，換入 `exp071.done` 的 data-hall-device-takeoff |
| 070+071+078 | 070+071，換入 `exp078.done` 的 5 題環境題 |

「可比 24 題」＝29 題扣掉 5 題環境題（backfeed、permission-to-operate、pre-application、solar-supplemental、solar-witness），與日誌（九十八）③ 同一定義。token 與時間只加總有資料的題（缺值：映像沒建起來、HealthcheckError 的題）。

### 2.1 全量層級表（資料：`score_cost.csv`）

| 層級 | 29 題平均（無分記 0） | 有分題數／平均 | 可比 24 題平均 | 可比 24 題輸入 token | 可比 24 題輸出 token | 可比 24 題時間（h） | 29 題輸入／輸出 token | 29 題時間（h） |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| EXP-039 | 0.0673 | 28／0.0697 | 0.0582 | 76.9M | 1.90M | 9.6 | 99.1M／2.67M | 13.3 |
| EXP-054 原始 | 0.0535 | 23／0.0674 | 0.0578（22 題有分） | 145.0M | 3.40M | 25.1 | 146.1M／3.50M（25 題有資料） | 25.5 |
| EXP-054＋補跑（055／057／060） | 0.0629 | 27／0.0675 | 0.0613 | 140.3M | 3.33M | 21.3 | 171.2M／4.50M | 27.5 |
| EXP-070 原始 | 0.0505 | 24／0.0611 | 0.0611 | 207.5M | 4.89M | 31.0 | 207.5M／4.89M（24 題有資料） | 31.0 |
| EXP-070＋071 | 0.0541 | 24／0.0654 | 0.0654 | 205.7M | 4.75M | 29.9 | 205.7M／4.75M（24 題有資料） | 29.9 |
| EXP-070＋071＋078 | 0.0672 | 27／0.0722 | 0.0654 | 205.7M | 4.75M | 29.9 | 230.7M／6.23M | 37.3 |

「時間」是各題 `results.json` 的 `seconds` 加總（題目時間，不含建映像與評分）。`score_cost.csv` 另有 `sum_score_all29` 欄。

與既有文件的對照：

| 項目 | 文件值 | 重算值 | 判斷 |
|---|---|---|---|
| EXP-039 29 題平均、題內時間、token | 0.0673；13.3 h；99.1M／2.67M（EXPERIMENTS、日誌（五十九）） | 0.0673；13.3 h；99.1M／2.67M | 一致 |
| EXP-054 29 題；可比 23 題 vs EXP-039 | 0.0535；0.0674 vs 0.0619 | 0.0535；0.0674 vs 0.0619 | 一致 |
| EXP-054＋補跑 29 題／27 題／可比 24 題 | 0.0629／0.0675／0.0613（P5_SCORECARD、日誌（九十八）） | 0.0629／0.0675／0.0613 | 一致 |
| EXP-070＋071 可比 24 題；29 題 | 0.0654；0.0541 | 0.0654；0.0541 | 一致 |
| EXP-070＋071＋078 29 題 | 0.0672（日誌（一百零二）④） | 0.0672 | 一致 |
| EXP-070 24 題輸入 token、題目時間（日誌（九十八）④、EXPERIMENTS EXP-070 列） | 207.5M；31.0 h；「+48%」 | 207.5M／31.0 h 是 **EXP-070 原始**（takeoff 仍是 0 分的那次）；換入 EXP-071 takeoff 後是 205.7M／29.9 h（相對 EXP-054 同 24 題 140.3M／21.3 h：+46.6%／+40%） | 差異：文件的成本數字用換入前，分數 0.0654 用換入後；兩者不同基準 |
| EXP-054 那 5 題環境題合計分（日誌（九十八）③） | 0.39 | 0.352 | **不一致**；日誌（一百零二）④ 寫「約 0.35」，與重算相符；（九十八）③ 的 0.39 與重算不符，原因未查（反推：29×0.0629 − 24×0.0613 ≈ 0.353，與 0.352 相符；未換入補跑時 5 題合計是 0.164，也不是 0.39） |
| EXP-070＋071＋078 這 5 題合計 | 0.380（日誌（一百零二）④） | 0.3803 | 一致 |
| EXP-070 原始 29 題平均 | 文件沒有單列 | 0.0505 | 新增，僅供對照 |
| 核心 7 題（landscape、fill、footing、les-mesh、fire-test、takeoff、seismic）平均 | EXP-054 0.1091、EXP-070＋071 0.1023、EXP-039 沒寫 | 0.1091、0.1023、EXP-039 0.0975 | 一致 |
| EXPERIMENTS EXP-054「約 31 小時（含暫停）」 | 31 h | 題目時間 25.5 h；done 檔的牆鐘合計 30.5 h（含建映像、評分、暫停） | 不同定義，不算不一致 |

版本差異提醒：EXP-070／071 是 `8e6a702`，EXP-078 是 `8657dec`（含 P6-04 修正輪時間上限、`.py` 語法檢查等）；EXP-039 是 `c6faa5a`，EXP-054 是 `346b9d4`，補跑 EXP-060 是 `b2f75d1`。同一個層級裡的題目不一定是同一版程式。

### 2.2 逐題散點（資料：`tasks29.csv`）

`tasks29.csv` 的 29 題是現行最新版本：EXP-070 的 24 題＋EXP-071 重跑的 takeoff（0.1043）＋EXP-078 的 5 題。欄位：`score`、`seconds`、`input_tokens`、`output_tokens`（缺值留空）；另附 `score_exp039`、`score_exp054_plus_reruns`、`score_exp070_original`，方便畫同題跨版本。EXP-070 缺值的 5 題環境題已由 EXP-078 補齊，**29 題都有 seconds 與 token**（backfeed、PTO 雖無分，仍有秒數與 token）；CSV 的空值只會出現在日後換版本時。

畫圖建議：x＝`input_tokens`（對數軸）或 `seconds`，y＝`score`，點的顏色＝評分器（rubric／checks／checks-judge），judge 溢出的兩題（`status` 為「grader failed（judge 溢出）」）用空心點，因為分數是 0 但實際有交付。

我算了一個數字供判讀（27 題 `status=ok`，不含兩題溢出）：

| 輸入 token 區間 | 題數 | 平均分 |
|---|---:|---:|
| 小於 2M | 8 | 0.1050 |
| 2M 到 6M | 6 | 0.0795 |
| 6M 以上 | 13 | 0.0487 |

Spearman（分數對輸入 token）＝ −0.36，（分數對秒數）＝ −0.31。方向是**負的**：花得多的題分數低。這最可能反映題目難度（難題跑得久、改得多、得分少），現有資料無法區分難度與算力效果；因此既不能說「多花算力就更好」，也不能說「多花算力沒用」。

### 2.3 結論：目前資料能說什麼、不能說什麼

能說的：

- 三個版本的 29 題平均都在 0.05–0.07 之間（0.0673→0.0629→0.0672），可比 24 題 0.0582→0.0613→0.0654，每次改版略升，差距在單次雜訊內（日誌（九十八）：逐題差平均 +0.0041、標準差約 0.04）。
- 成本變化是有量的：可比 24 題輸入 token 由 76.9M（EXP-039）到 140.3M（EXP-054＋補跑）到 205.7M（EXP-070＋071），題目時間由 9.6 h 到 21.3 h 到 29.9 h。也就是**成本成長約 2.7 倍（token）、3.1 倍（時間），可比 24 題分數只由 0.0582 到 0.0654（+0.007）**。
- EXP-054→EXP-070 的成本增加已查：修正輪變多（日誌（九十八）④、（一百）），`FIX_ROUND_SHARE` 是針對它的修正（EXP-074～076 上限沒觸發）。EXP-039→EXP-054 的增幅（可比 24 題輸入 token 76.9M→140.3M）**沒有分析**，原因未知。

不能說的：

- **沒有真正的 plateau**。這三點不是同一版程式只改預算：每個版本同時改了 gate、格式檢查、S／D 檢查、審查輪、修正輪上限等許多東西。三點連成線不能解讀為「分數對算力曲線」，更不能在其中標 plateau。
- 沒做過 budget sweep（同一版程式只改 `agent_timeout` 或 token 預算），所以沒有「相同程式、不同算力」的資料。
- 單次執行雜訊約 ±0.02 到 ±0.04（逐題）、核心 7 題平均 ±0.03（P5 回歸規則）；層級間的差距大多落在雜訊內。
- 分數來自本機 Gemma judge；兩題 judge 溢出記 0（實際有交付），所以含這兩題的平均偏低；官方 judge 窗口未知。
- 逐題散點的負相關最可能反映題目難度，現有資料無法區分難度與算力效果。

### 2.4 budget sweep 實驗設計（已執行為 EXP-081，結果見 §2.5）

目的：產生 Efficiency & Scaling 要的「dev score vs 算力」曲線，並標出 plateau。

設計：

- 程式版本固定一個 commit，且四組都用同一版重跑。現有結果沒有一組能沿用：`8657dec` 沒有完整的核心 7 題結果（EXP-074 是 `0133613`＋未提交，且沒有 `shown`；EXP-076 只跑 seismic、fire-test），所以 6 h 組也要在凍結版上另跑。
- 題組：核心 7 題（landscape、fill、footing、les-mesh、fire-test、takeoff、seismic）。現行版本這 7 題的題目時間合計約 3.8 h（EXP-070＋071：839／492／1033／641／2704／2788／5299 s）；EXP-066 基準時是 4 h 40 min。
- 算力軸：`agent_timeout`（一般題上限 21600 s，見 EXP-005 紀錄，各題實際值未逐題確認）。因為 7 題中有 6 題一次就小於 1 h，若只取 1.5 h／3 h／6 h，限制幾乎不會綁住任何題。建議 4 組：15 min、30 min、1 h、6 h，各跑 1 次，共 28 題次。
- 時間估計：6 h 組約 3.8–4.7 h（等於重跑一次核心 7 題）；1 h 組上限 7 h、實際約 3.5 h 左右；30 min 組上限 3.5 h；15 min 組上限 1.75 h；加上建映像與評分，合計粗估 12–16 h，約 1 天。
- 記錄：每題 `score`、`seconds`、`tokens.input／output`、修正輪數與是否用完時間（`serve.log` 的 `phase: fix N`、`hit its time cap`）。
- 判讀：以 4 點的題組平均畫曲線；因單次雜訊約 ±0.03，若 1 h 到 6 h 的差小於 0.03，才可說接近 plateau，且要註明只有 1 次重複。能再加一輪就對 1 h 重跑一次，估計重複雜訊。
- 要先確認的事：評測 kit 是否能覆寫 `agent_timeout`（或要加一個只給實驗用的環境變數縮放 `Session.deadline`，需另行核准；`serve.py` 目前沒有）；token 預算軸（例如 `MAX_OUTPUT_TOKENS`）可作第二組，但先做時間軸。
  - 2026-12-16 更新：kit 不能覆寫（`eval/run.py` 固定 `spec.AGENT_TIMEOUT_SEC`），已加開發用 `PLE_BUDGET_SEC`（`serve.py` 的 `solve()` 開頭把 `session.deadline` 縮到此秒數；只縮不延；未設定＝原行為；mock `budget_cap`）。實驗用 `~/projects/exp081.sh`，每組一份 entry 複本，在 `submission.yaml` 加 `env: PLE_BUDGET_SEC`。
- 解讀限制（reviewer 2026-12-16）：
  - 上限是軟性的：時間到了只會讓 harness 自己收尾，不會強制中斷；最後開始的一個 exec 可能多跑最多約 120 s（guard／format 類 300 s）。15 min 組因此可能超時約 13%，x 軸改用實際秒數或 token 數，或兩者都記。
  - `WRAP_UP_SEC` 240、`MIN_STEP_SEC` 120、`FINAL_CHECK_SEC` 90 是絕對秒數，不隨上限縮放。15 min 組的 gate 需要剩 ≥ 232.5 s 才能開始，而 worker 在剩 225 s 時收尾，所以除非 worker 提早完成，否則只會跑 plan＋work；30 min 組起 gate 才能跑。Writeup 要寫明這點。

### 2.5 budget sweep 結果（EXP-081，資料：`budget_sweep_exp081.csv`）

`4a5b946`，Gemma 4 26B，本機 Gemma judge，核心 7 題 × 4 種時間預算，每組各跑 1 次（2026-12-17 01:08–16:26）。CSV 每列一題次：`budget_sec`（不設記 21600）、`score`、`seconds`、`input_tokens`、`output_tokens`、`run`。

| 預算 | 7 題平均 | 有分題數 | 題目時間（h） | 輸入 token | 輸出 token |
|---|---:|---:|---:|---:|---:|
| 15 min（900 s） | 0.0779 | 4 | 1.22 | 7.5M | 0.25M |
| 30 min（1800 s） | **0.0933** | 6 | 2.18 | 12.3M | 0.41M |
| 1 h（3600 s） | 0.0822 | 5 | 3.07 | 17.6M | 0.57M |
| 不設（21600 s） | 0.0568 | 5 | 3.95 | 29.4M | 0.75M |

逐題（分數／秒數）：

| 題目 | 15 min | 30 min | 1 h | 不設 |
|---|---|---|---|---|
| landscape-sheet-revision | 0.052／478 | 0.104／546 | 0.078／1483 | 0.078／1815 |
| fill-compaction-acceptance | 0.130／668 | 0.148／1082 | 0.120／737 | 0.019／451 |
| footing-settlement-verification | 0.258／567 | 0.161／838 | 0.210／985 | 0.161／770 |
| les-mesh-resolution | 0／561 | 0.085／1190 | 0.085／553 | 0／516 |
| fire-test-validation-memo | 0.106／726 | 0.067／1327 | 0.082／1925 | 0.058／785 |
| data-hall-device-takeoff | 0／681 | 0.087／1393 | 0／2036 | 0／6419 |
| seismic-diaphragm-shear | 0／708 | 0／1483 | 0／3340 | 0.082／3456 |

gate／修正輪（`plan-verify.txt` 的 `phase: gate`／`phase: fix` 次數）：15 min 組 7 題中 6 題有跑 gate（worker 提早完成，與 §2.4 的預期不同），修正輪共 3 次；30 min 組 13 次；1 h 組 22 次；不設組 16 次。

能說的：

- 從 15 分鐘到 30 分鐘，平均 +0.015，有分題數 4→6（les-mesh、takeoff 由 0 變有分）。
- 30 分鐘之後分數**沒有再上升**（0.093→0.082→0.057），但 token 持續增加（12.3M→17.6M→29.4M，約 2.4 倍）。以 Efficiency & Scaling 的說法：plateau 約在 30 分鐘，之後的算力換不到分數。
- 每次執行實際秒數都低於預算（最接近的是 1 h 組 seismic 3340 s）；harness 多半自己提早收工，所以「預算」綁住的主要是 15／30 分鐘組。

不能說的：

- 每點只跑 1 次。同題跨組差異達 0.1（fill 0.019–0.148、footing 0.16–0.26），大於組間平均差；不設組的 0.057 低於較早版本（`0133613`＋未提交）的 EXP-074 不設時的 0.0957，兩者差 0.039，正是單次雜訊的量級。因此「多給時間反而變差」**不成立**，只能說「30 分鐘後沒有可見的增益」。
- 只有 7 題、只有 Gemma；其他模型或題型的 plateau 位置未知。

畫圖建議：x＝每組總輸入 token（對數軸）或題目時間，y＝7 題平均；另以淡色點畫 28 個題次，並在不設組旁標 EXP-074 的 0.0957 作為重複點，讓讀者看見雜訊幅度。

---

## 3. 29 題失敗分解

資料來源：

- 版本＝現行最新：EXP-070（24 題，含 les-mesh 的 0 分）＋EXP-071（takeoff 重跑，0.1043）＋EXP-078（backfeed、solar-witness、solar-supplemental、permission-to-operate、pre-application）；與第 2 節 `070+071+078` 相同。
- 評分器類型：`docs/P5_SCORECARD.md`（rubric 14、checks 12、checks-judge 3）與 `~/projects/rows060.json` 的 `grading`。
- 分數、狀態：各 run 的 `results.json`；0 分原因：該 run 的 `attempt1/jobs/dev/<trial>/verifier/` 內的結果檔（`metrics.json`、`grade.json`、`GRADER_FAILED.txt`），加 `docs/EXPERIMENTS.md`、日誌（九十八）②⑤、（一百零二）②③。**沒有讀任何評分用的隱藏檔案**；只讀 verifier 輸出的結果，且只用其中錯誤碼、旗標與計數。
- 逐題資料：`tasks29.csv`（`zero_reason_category`、`zero_reason_evidence` 兩欄）。

重算：同第 2 節取 `070+071+078`，`score == 0` 的題用上述 verifier 結果歸類；非 0 分的題欄位為 `n/a（非 0 分）`，沒有拆解低分原因（那是 `docs/P5_SCORECARD.md` §2 的 rubric Pareto，不在本節）。

### 3.1 彙總（各類別題數）

29 題平均 0.0672；27 題有分、2 題 judge 溢出無分；0 分共 8 題。

| 評分器 | 題數 | 平均 | 0 分題 | 格式 | 格式／內容（評分器讀不到設計） | 幾何／工程 | 內容 | 環境（本機 judge 溢出） | 未查明 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| rubric | 14 | 0.0966 | 3 | 0 | 0 | 0 | 1 | 2 | 0 |
| checks | 12 | 0.0387 | 5 | 2 | 1 | 1 | 0 | 0 | 1 |
| checks-judge | 3 | 0.0442 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 合計 | 29 | 0.0672 | 8 | 2 | 1 | 1 | 1 | 2 | 1 |

「未查」（完全沒找到證據）為 0 題；「未查明」是有 verifier 結果但看不出原因的 heat-rejection。

非 0 分 21 題（rubric 11、checks 7、checks-judge 3）。

### 3.2 8 題 0 分明細

| 題目 | 評分器 | 來源 | 類別 | 證據 |
|---|---|---|---|---|
| data-center-site-model | checks | EXP-070 | 格式 | `metrics.json`：`verdict=EXTRACTION_FAILED`、`gate_errors=Building:no_body`（IFC 的 Building 沒有可讀的 Body）；P5_SCORECARD 同列為格式 |
| data-hall-mep-routing | checks | EXP-070 | 幾何／工程 | `exec_status=ERR_CLASH`、`valid=1`、`clash_count=27`、`gate_1_no_hard_clash=false`、`gate_2_connectivity.passed=false`（9 個互不相連網路）；EXP-054 為 `ERR_CONNECTIVITY` |
| data-hall-mep-routing-offset | checks | EXP-070 | 格式 | `exec_status=ERR_EXEC`，`solution.py` 語法錯（括號未關）；日誌（九十八）⑤；`.py` 語法檢查是之後（`9555ac2`）才加。同題 EXP-054 是 `ERR_CLASH`（幾何），EXP-068／073 又回到碰撞，所以此題的類別隨執行而變 |
| heat-rejection-life-cycle-cost | checks | EXP-070 | 未查明 | `metrics.json`：`valid=0`、`exec_status=ok`、`hard_pass_rate=0`、`mean_O=0`。評分器判為不可評，但沒有直接證據說明是內容、格式還是其他；P5_SCORECARD 寫「交付內容」，本檔不採用 |
| mv-conveyance-study | checks | EXP-070 | 格式／內容（評分器讀不到設計） | `metrics.json`：`per_item` 的 C01、C02、C04、C05、C06 五項 `notes.error` 都是 `item missing or unparseable design`，`register_rows_filed=0`、`mean_p=0`；評分器沒讀到任何迴路的設計。EXP-039、EXP-054 的 `metrics.json` 同樣 5 項都是這個錯誤。是檔案格式不符還是內容沒寫出來，未再區分；不是工程計算錯 |
| les-mesh-resolution | rubric | EXP-070（EXP-071 重評） | 內容 | `grade.json`：14 項 0 通過、judge 收到 4117 字；EXP-071 `--artifacts` 重評仍 0、文字長度相同；日誌（九十八）②：網格尺寸與指數等數值錯（來源判讀），不是 judge |
| backfeed-energization-reply | rubric | EXP-078 | 環境（本機 judge 溢出） | 有交付；`GRADER_FAILED.txt`：`ContextWindowExceededError`，judge 請求 210764 token 超過本機 131072；日誌（一百零二）②③ |
| permission-to-operate-memo | rubric | EXP-078 | 環境（本機 judge 溢出） | 交付物 `Corwyn_PTO_Memo.docx`（PDF 是評分器產生的 rendering）；`GRADER_FAILED.txt`：`ContextWindowExceededError`，judge 請求 210240 token 超過本機 131072；verifier 目錄有 `no_final_message.txt`（找不到最終 agent 訊息） |

`tasks29.csv` 的 `status` 欄是摘要；judge 溢出兩題的原文是 `grader failed: GRADER FAILED: judge failed: ...ContextWindowExceededError...`（見各 run 的 `results.json`）。

類別判斷的信心：

- 證據直接（錯誤碼或旗標明確）：data-center、mep-routing、offset、mv-conveyance（錯誤訊息明確，但「格式或內容」未分）、les-mesh、backfeed、PTO。
- 未查明：heat-rejection，只有 `valid=0` 等旗標。
- offset 歸「格式」是因為這次的錯誤是交付腳本無法執行；若按 EXP-054 的 `ERR_CLASH` 就是「幾何／工程」。寫 Writeup 時建議這題寫「格式＋幾何（隨執行變）」。
- 本節不採用 P5_SCORECARD 的原因欄當佐證（mv-conveyance 原列「工程」、heat-rejection 原列「交付內容」），只用 verifier 結果。

### 3.3 圖的草稿

建議畫堆疊長條圖，橫軸評分器（rubric、checks、checks-judge），縱軸題數，堆疊＝非 0 分、格式、格式／內容（讀不到設計）、幾何／工程、內容、環境（本機 judge 溢出）、未查明。數字直接用 3.1 表。圖旁加一句：兩題環境類是本機 judge 的窗口限制，不是 harness 的失敗。可靠度出處：EXP-070 的 24 題（扣掉映像建不起來的 5 題）、EXP-071 takeoff、EXP-078 的 5 題，共 29 題的 serve log／`plan-verify.txt` 都是 `serve stop condition: done`（我逐題確認過）。注意 permission-to-operate 的 verifier 目錄有 `no_final_message.txt`，所以不能寫成「29 題都有最終訊息」。

---

## 4. Cross-Model Generalizability（EXP-080，資料：`crossmodel_gptoss20b.csv`）

- **設定**：harness 程式和 Gemma 全量那次相同（`7181cab`），只把 `model_api` 換成本機 gpt-oss-20b（MXFP4，llama.cpp，整個放在 2×RTX 3060 上，effort high）。judge 一樣是本機 Gemma 4 26B。
- **分數**：
  - 29 題（未評分記 0）：gpt-oss-20b **0.0513**，Gemma **0.0672**。
  - 兩邊都有分的 25 題：0.0577 vs 0.0669（約 86%），勝 5／負 14／平 6。
  - 有分的題中，0 分有：gpt-oss-20b 12/26 題，Gemma 6/27 題。
- **算力**：gpt-oss-20b 合計 21.9 h、輸入 161.0M、輸出 3.04M；Gemma 37.3 h、230.7M、6.23M。
- **3 題沒有分數**，原因是環境，不是模型：
  - backfeed：本機 judge 溢出，兩個模型相同。
  - solar-supplemental、solar-witness：映像建置超時（PyPI 下載太慢），待重跑。
  - 另外，permission-to-operate 的 gpt-oss-20b 有 0.045 分，但 Gemma 那次 judge 溢出、沒有分數，兩者不能直接比。
- **可以寫進 Writeup 的觀察**：
  - 換模型不需要改 harness 程式。模型呼叫、工具、壓縮、評分流程全程沒有錯誤。
  - 弱模型主要的失敗方式是「提早收工、交空白範本」：多數題 20–60 分鐘就結束，它自己寫的 gate 檢查全部 PASS。這暴露出 harness 的固定檢查沒有抓「沒有資料列」的缺口（日誌（一百零四）⑤）。修正後可以重跑驗證。
  - 兩個模型都 0 分的題（data-center、兩題 mep、heat-rejection、mv-conveyance、wind 等），問題在題目難度或格式障礙，和模型無關。
  - 每題只跑一次，逐題雜訊約 ±0.02–0.04。所以結論只用平均和勝負數，不拿單題差異下結論。

### 4.1 後續：空白交付物檢查（EXP-082）

EXP-080 暴露的缺口（弱模型交只有表頭的範本，自寫 gate 全 PASS）已補上通用的機械檢查：harness 自己檢查交付檔是否只有表頭、空值或佔位文字，多數檔是空的（或整份報告幾乎沒字）時送回修正輪。EXP-082 實跑：gpt-oss-20b takeoff 4／5 空白→送回→剩 0；Gemma 三題 0 誤判、分數在歷史範圍內。限制：弱模型被要求填資料時會填 `UNKNOWN`／0，檔案不再是空的，但內容仍無用，分數沒有上升。可寫進 Writeup 作為「跨模型測試找到 harness 缺口、通用修補、並誠實標出限制」的例子。EXP-080 的 29 題分數是修補前的結果，不重算。

## 附：我不確定、需要使用者或 reviewer 看的地方

1. 日誌（九十八）③ 的「EXP-054 這 5 題合計 0.39」與重算 0.352 不符（見 2.1）。
2. 3.2 中 offset 的類別（隨執行而變）、mv-conveyance 的「格式或內容」未分、heat-rejection 未查明。
3. 日誌編號與元件的對應是我讀標題後對的，只逐一核過標題，沒有逐篇讀全文。
4. `agent_timeout` 現行值以 EXP-005 紀錄的 21600 s 為準，沒有逐題確認；sweep 能否覆寫該值要先查評測 kit。
5. 圖一的 mermaid 沒有用 mermaid 工具實際渲染過（環境沒有），只照語法檢查過一次；渲染前請先貼到 mermaid live editor 確認。
