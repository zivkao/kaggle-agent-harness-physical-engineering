# P5-03／P5-05 — 29 題 Scorecard 與失敗 Pareto（2026-12-06）

資料：EXP-054 全量（`346b9d4`），換入補跑 EXP-055 foundation、EXP-057 engineers、EXP-060 OpenProject 4 題（`b2f75d1`）。本機 Gemma 4 26B 跑題＋Gemma judge（ADR-011），分數只做相對比較。
可重算：`~/projects/rows060.json`（每題 run／trial／分數／EXP-039 對照）、`~/projects/grades060.json`（rubric 逐條判定、checks 指標），由 `exp{054,055,057,060}.done` 指到的 run 目錄產生。

## 1. 總表

| 分組 | 題數 | 平均 | EXP-039 | 備註 |
|---|---:|---:|---:|---|
| 全部 | 29 | **0.0629** | 0.0673 | 兩題 judge 溢出記 0 |
| 扣 judge 溢出 2 題 | 27 | **0.0675** | 0.0684 | 單次雜訊內 |
| rubric（judge 評） | 14 | 0.0871 | 0.1079 | 含 judge 溢出兩題 |
| checks（程式評） | 12 | 0.0469 | 0.0315 | |
| checks-judge | 3 | 0.0137 | 0.0207 | |

依領域（括號為 EXP-039）：Civil 9 題 0.0818（0.1139）、Electrical 9 題 0.0588（0.0622）、Mechanical 7 題 0.0574（0.0328）、Structural 4 題 0.0390（0.0342）。

0 分 9 題：

| 題目 | 評分 | 直接原因 | 類別 |
|---|---|---|---|
| data-center-site-model | checks | `EXTRACTION_FAILED`（IFC 比例） | 格式（P4 已修到只剩比例） |
| data-hall-mep-routing | checks | `ERR_CONNECTIVITY` | 幾何／工程 |
| data-hall-mep-routing-offset | checks | `ERR_CLASH` | 幾何／工程 |
| heat-rejection-life-cycle-cost | checks | `valid=0`（不可評） | 交付內容；EXP-059 審查輪後 0.064 |
| mv-conveyance-study | checks | register 0/5 迴路、mean h=0 | 工程 |
| wind-diaphragm-shear | checks | 造價∞、`feasible_all=False` | 工程 |
| eor-review-corrections | checks-judge | 34 項 mean_p=0 | 內容 |
| permission-to-operate-memo | rubric | 本機 judge 視窗溢出 | 環境（非 harness） |
| pre-application-capacity-response | rubric | 本機 judge 視窗溢出 | 環境（非 harness） |

可靠度：29/29 正常交付（`serve stop condition: done`），0 崩潰；EXP-054 的 engineers 卡死屬評測端空等（日誌（八十八）④，已知風險）。

## 2. rubric 失分 Pareto（12 題有判定、224 項未過）

以權重 ≥5 的未過項為準（86 項、701 分，佔 rubric 失分大宗），逐條讀 judge 理由人工分類：

| 類別 | 權重 | 佔比 | 例 |
|---|---:|---:|---|
| O 漏寫來源裡的事實／條件 | 252 | 36% | backfeed 沒寫 NFPA 70-2023 與 TC／USE 電纜條款；landscape 沒提 Condition 14；shoring 沒寫 250 psf 超載、錨定高程 |
| **G 沒明說紀錄缺什麼、什麼不適用** | **182** | **26%** | fill「實際填料的 D1557 判定不存在、上下限未定」；fire-test「沒有 run record／run id」；fire-solve「未加 contingency／overhead」；witness「可放行清單為空」；spillway「沒有文件授權排入 curb & gutter」 |
| W 結論相反或錯 | 100 | 14% | landscape 說「可以」承諾 11/30（應是不能）；les 說需 Marguerite 裁定（應是不需）；fill 用錯土源的 Proctor |
| I 深層技術推論 | 70 | 10% | fire-test：偏差來自兩條熱路徑共用的穿牆物理、非保守 |
| N 數值錯 | 58 | 8% | engineers bond $5,361,000（應 $5,384,000）、Section 2 小計；fire-solve writeInterval |
| S 結構缺段 | 20 | 3% | solar-supplemental 沒有 Screen A／B／C／E 段 |
| D 來源之間的不一致沒點出 | 19 | 3% | footing：基礎高程 740.5 vs 746.0、LL 34–39 vs 40–41 |

觀察：W 有一半跟 G 同源——紀錄缺值時，模型拿鄰近來源的值頂上（fill、les），結論跟著錯。G＋這部分 W 約佔高權重失分的三成以上。

## 3. 前三大通用修復候選（P5-05）

1. **紀錄缺口要明說（G＋部分 W）**：worker 提示加一條通用規則——任務要的值、依據或紀錄在檔案裡找不到或互相矛盾時，交付物要直接寫出「缺什麼、因此什麼無法判定或不能放行」，不拿其他來源的值頂替；有明確的「不適用／未採用／清單為空」也要寫出來。gate 提示對應檢查：交付物用到的每個依據都能在檔案找到，找不到的要被明說。對象 8 題、182 分。
2. **來源條件逐條覆蓋（O）**：gate 已要求「來源寫的條件要在交付物出現」，但只檢查任務直接點名的。候選：planner 輸出每份被引用文件的條件清單，gate／審查輪逐條對照。對象 10 題、252 分，但最難自動判定。
3. **來源之間的不一致（D）**：審查輪提示加「同一量在兩份檔案的值不同時，交付物要指出」。對象小（19 分），但成本低。

checks 類的 0 分多是工程或幾何本身（造價、撓度、連通、碰撞），不在提示層能修的範圍，暫不列入。

建議順序：先做 1（範圍最清楚、只動提示），用 fill-compaction、fire-test-validation-memo、landscape-sheet-revision、les-mesh-resolution 四題驗證，再看 2。

## 4. 驗證紀錄

- 候選 1（紀錄缺口要明說）：EXP-061 四題平均 0.0958 vs 0.0947，G 類失分項 0 項翻轉——模型沒辨識出缺口（自認有值），提示規則不觸發。保留、效果未證實（日誌（九十二））。
- 候選 2（來源條件逐條覆蓋）：只改提示時 gate 不產生逐條檢查（EXP-062／063，0/4 題）；改由 harness 把 planner 的 `## Source conditions` 編號成 `S<n>` 放進 gate／verify／審查輪訊息後（EXP-064），3/4 題有 `S` 檢查，有分三題平均 0.1002 vs 0.1013 持平，O 類翻 1 項（shoring +5）；backfeed 因本機 judge 溢出無分。保留、效果未證實（日誌（九十三）、（九十四））。
- 候選 3（來源之間的不一致）：planner 加 `## Source discrepancies`、harness 編號 `D<n>` 放進 gate／verify／審查輪訊息（EXP-065）；四題平均 0.1285 vs EXP-054 0.0830。fill 列出 D698 vs D1557 與 PASS vs 規範兩項，翻成退件處置 +9（W 類）；footing 的 4 項不一致（高程、S-101 版次、LL、PI，共 23 分）planner 沒找到、仍失分。效果只在 planner 自己找到不一致時出現；保留、效果未證實（日誌（九十五））。
