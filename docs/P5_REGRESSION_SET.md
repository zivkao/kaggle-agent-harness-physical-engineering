# P5-04 — 快速代表性回歸題組（2026-12-08）

用途：每次改 harness 之後先跑核心 7 題（實測約 4.5–5 小時），確認沒有退步；擴充 2 題（約 +4 小時）在改到 checks-judge 或 IFC 相關路徑時再加；29 題全量（約 30 小時）只在階段檢查點跑。本機 Gemma 4 26B 跑題＋Gemma judge（ADR-011），分數只做相對比較。

## 1. 題組

| # | 題目 | 領域 | 評分 | 交付物 | EXP-066 秒數 | 歷次分數（EXP-039 起） | 平均／標準差 | 為什麼選 |
|---|---|---|---|---|---:|---|---|---|
| 1 | landscape-sheet-revision | Civil | rubric | memo（無 MCP） | 736 | 7 次 0.052–0.104 | 0.076／0.015 | 最快、最穩；結論型（W） |
| 2 | fill-compaction-acceptance | Civil | rubric | docx（從範本） | 1403 | 0.111、0.028、0.083、0.120 | 0.086／0.036 | 紀錄缺口與來源不一致（候選 1、3） |
| 3 | footing-settlement-verification | Civil | rubric | docx memo | 685 | 0.274、0.210、0.210、0.129、0.258 | 0.216／0.051 | 計算＋來源條件（候選 2、3） |
| 4 | les-mesh-resolution | Mechanical | rubric | docx | 711 | 0、0.085、0.085 | 0.057／0.040 | 結論正反（W） |
| 5 | fire-test-validation-memo | Mechanical | rubric | memo（無 MCP） | 2518 | 0.125、0.188、0.159、0.111 | 0.145／0.030 | 深層推論（I）、「什麼都沒關閉」（G） |
| 6 | data-hall-device-takeoff | Electrical | checks | zip：多個 csv | 4109 | 0、0.070 | 0.035／0.035 | 37 MB 資料、計數與列舉（ledger `C` 檢查） |
| 7 | seismic-diaphragm-shear | Structural | checks | zip：dxf＋xlsx＋json＋md | 3233 | 10 次，近 6 次 0.106–0.118 | 0.075／0.049 | DXF／xlsx 格式工具（P4）、範本鍵 |
| 擴 | lv-cable-sizing | Electrical | checks-judge | zip：dxf＋xlsx＋csv＋md | 6356、21160 | 0.006、0.028、0.022 | 0.019／0.010 | 唯一的 checks-judge 中短題；耗時不穩（1.8–5.9 h） |
| 擴 | data-hall-mep-routing-offset | Mechanical | checks | IFC＋py＋json | 6914 | 3 次皆 0 | — | IFC 金絲雀：只看錯誤碼（`ERR_CLASH`／`ERR_VALIDATE`／`ERR_EXEC`），不看分數 |

覆蓋（核心 7 題）：四個領域（Civil 3、Mechanical 2、Electrical 1、Structural 1）；rubric 5、checks 2（checks-judge 在擴充）；交付物有 docx memo、範本 docx、csv 包、dxf＋xlsx 包（IFC 在擴充）；有 MCP 的檔案題 3 題、無 MCP 2 題。結果型態涵蓋正常交付、可修的格式錯誤（seismic 曾 0 分）、0 分但安全結束（IFC 金絲雀）。

不收的題與原因：
- 跑真 Nextcloud 的 5 題（backfeed、permission-to-operate、pre-application、solar-supplemental、solar-witness）：agent 跑得越久，資料庫差異檔越大，本機 judge 容易溢出（日誌（九十四）⑤），照 11-22 決定本機只看可靠度。
- 長題（frame-extension、division-26、mv-conveyance、data-hall-mep-routing、data-center、eor、foundation、heat-rejection）：單題 1–4 小時，留給全量。
- shoring、spillway、engineers 等其餘 rubric 題：型態已被 1–5 題涵蓋；shoring 單次起伏大（0.016–0.107）。

## 2. 判讀規則

雜訊估計：核心 7 題各自標準差合成，題組平均的標準差約 **0.015**。

1. **可靠度（硬性）**：每題都要 `serve stop condition: done`、0 崩潰、交付檔在、log 沒有 `harness error`；checks 題不可新增 `EXTRACTION_FAILED`／`valid=0`。任一不符即為退步，先查原因。
2. **題組平均**：比基準低 0.03 以上（約 2 個標準差）視為退步；高 0.03 以上才算可能改善，宣稱改善仍要重跑或全量確認。
3. **單題**：基準 > 0 的題變 0、或掉超過該題 2 個標準差，重跑該題一次再判斷；只掉一次不算退步。
4. IFC 金絲雀只比錯誤碼是否往回退（例如從 `ERR_CLASH` 退回 `ERR_VALIDATE` 或 `ERR_EXEC`）。
5. **先分 judge 還是 harness**：rubric 題掉分時，先用 `eval/run.py --artifacts` 重評該次交付物（約 1 小時、不跑 harness，做法見日誌（九十七））；重評就回到範圍內的是 judge 起伏，否則才照規則 3 重跑。EXP-069 對同一份交付物重評：checks 題與 3 題 rubric 完全相同，fill 差 2 項（+0.019）、fire-test 差 4 項（+0.010）。

## 3. 怎麼跑

- 腳本：`~/projects/exp066.sh` 為範本（與 exp029.sh 同一迴圈，可續跑、每題跑完刪映像）；複製後改 `for t in ...` 一行與表頭。核心 7 題依上表順序，擴充 2 題放最後。
- 前一個實驗還在跑時，用 `wait067.sh` 的寫法排隊（等 `^bash expNNN.sh` 結束再 `exec` 下一個），不要在實驗進行中改 `serve.py`（下一題會用新檔建置）。
- 結果：各 run 目錄的 `results.json`、`verifier/grade.json`；rubric 題逐條比對方法同日誌（九十四）④。

## 4. 基準

EXP-066（`dcd5901`，候選 1–3 皆在；12-08 11:38–20:02），規則 3 的重跑為 EXP-067（12-08 20:03–12-09 02:33）：

| 題目 | EXP-066 | 重跑（EXP-067） | EXP-054 |
|---|---:|---:|---:|
| landscape-sheet-revision | 0.0519 | | 0.0779 |
| fill-compaction-acceptance | 0.0093 | 0.0278 | 0.0278 |
| footing-settlement-verification | 0.2742 | | 0.2097 |
| les-mesh-resolution | 0.0854 | | 0.0854 |
| fire-test-validation-memo | 0.1827 | | 0.1875 |
| data-hall-device-takeoff | 0.0870 | | 0.0696 |
| seismic-diaphragm-shear | 0.0908 | | 0.1059 |
| **核心 7 題平均** | **0.1116** | 換入重跑 0.1143 | 0.1091 |
| lv-cable-sizing（擴） | 0 | 0.0052 | 0.0223 |
| data-hall-mep-routing-offset（擴） | `ERR_EXEC` | `ERR_CLASH`（EXP-068，修正後） | `ERR_CLASH` |

- 往後比較以 **0.1116**（核心 7 題、EXP-066 首跑）為基準；可靠度 7/7 正常交付。
- 候選 1–3 對沒針對的 checks 題（takeoff、seismic）沒有造成退步；takeoff 0.0870 為該題最高。
- 單次起伏：fill 0.0093→0.0278、lv-cable 0→0.0052（交付時登錄表放成計算書的複本），重跑後都回到範圍內，屬單次起伏；其中 fill 的落差單靠 judge 重評同一份交付物就會出現（EXP-069 重評 0.0278），lv-cable 則是 worker 起伏。
- IFC 金絲雀的 `ERR_EXEC` 找到 harness 缺陷：修正輪的模型呼叫因 context 溢出失敗時，harness 直接結束、沒做最終檢查與最佳版本回滾；已修（修正輪出錯即停、照常最終檢查），EXP-068 回到 `ERR_CLASH`（日誌（九十六））。
