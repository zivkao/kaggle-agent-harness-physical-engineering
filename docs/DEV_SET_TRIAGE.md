# Dev-set 分級（原 progress.md 13. Dev-set triage（ADR-010，2026-11-20））

> 2026-11-27 從 `progress.md` 搬出，內容未改。文中的 §N 指 `progress.md` 的章節，「日誌（N）」指 `docs/progress-log/` 的條目。


訊號全部取自本地 dev 資料（`~/projects/ple-data/tasks/<id>/`），可重算、不靠題名：

- **D**＝`instruction.md` 內反引號裸檔名（無斜線）＋ `/filesystem|/app/output` 輸出路徑的 distinct 數（交付檔數代理；prose 命名的單文件 memo 題 D 會低估，已逐題核對 8 個 D≤1 候選）。
- **Corpus**＝`environment/filesystem/`（無則 `environment/files/`）總檔案數／MB（agent 要讀的資料量；world-export 題另透過 MCP app 讀同一文件樹）。
- **MCP**＝`environment/tools/mcp.json` 的 `mcpServers` 數（0＝純檔案題）。
- **InstKB**＝`instruction.md` KB（規格長度代理）。

分類規則（依序套用，first-hit-wins；先寫規則再看資料）：

1. `R-H1` D ≥ 4 → **heavy**
2. `R-H2` Corpus > 15 MB → **heavy**
3. `R-H3` InstKB ≥ 10 → **heavy**
4. `R-H4` instruction 明文要求「以程式產出」交付物（如 "IFC4 model built by a script"）→ **heavy**
5. `R-L1` D ≤ 1 且 InstKB ≤ 2 且 Corpus ≤ 6 MB → **light**
6. `R-L2` D ≤ 1 且 InstKB ≤ 3 且 Corpus ≤ 3 MB → **light**
7. 其餘 → **uncertain**（只准 quick 探測一次；失敗歸 heavy）

過往 run 佐证：`frame-extension-method` full 0.3617（300 呼叫／14,310 s）、quick 六次全 0（EXP-008/009/010/011/012/013）——與 heavy 分類一致。其餘 28 題無 run 資料。

| task | D | files | MB | MCP | InstKB | class | 觸發 |
|---|---:|---:|---:|---:|---:|---|---|
| backfeed-energization-reply | 1 | 95 | 5.5 | 13 | 1.7 | light | R-L1 |
| emergency-spillway-check | 1 | 56 | 1.0 | 8 | 1.1 | light | R-L1 |
| engineers-estimate-check | 0 | 56 | 1.0 | 8 | 1.2 | light | R-L1 |
| fill-compaction-acceptance | 1 | 55 | 1.5 | 9 | 1.1 | light | R-L1 |
| fire-solve-convergence | 1 | 50 | 1.2 | 8 | 1.8 | light | R-L1 |
| footing-settlement-verification | 0 | 55 | 1.5 | 9 | 0.8 | light | R-L1 |
| les-mesh-resolution | 1 | 50 | 1.2 | 8 | 1.0 | light | R-L1 |
| permission-to-operate-memo | 1 | 95 | 5.5 | 13 | 1.7 | light | R-L1 |
| pre-application-capacity-response | 1 | 95 | 5.5 | 13 | 1.0 | light | R-L1 |
| shoring-design-verification | 1 | 55 | 1.5 | 9 | 1.4 | light | R-L1 |
| solar-supplemental-review | 0 | 53 | 5.3 | 13 | 0.6 | light | R-L1 |
| solar-witness-test-package | 0 | 53 | 5.3 | 13 | 1.5 | light | R-L1 |
| fire-test-validation-memo | 0 | 50 | 1.2 | 0 | 2.6 | light | R-L2 |
| landscape-sheet-revision | 0 | 112 | 2.0 | 0 | 0.7 | light | R-L2 |
| data-center-site-model | 3 | 6 | 0.0 | 0 | 3.7 | uncertain | （探測一次） |
| cooling-water-flush-plan | 9 | 51 | 20.2 | 0 | 13.4 | heavy | R-H1,H2,H3 |
| data-hall-device-takeoff | 7 | 38 | 37.2 | 0 | 5.7 | heavy | R-H1,H2 |
| data-hall-mep-routing | 0 | 8 | 1.4 | 0 | 5.5 | heavy | R-H4（IFC4 由 script 產出） |
| data-hall-mep-routing-offset | 0 | 8 | 1.4 | 0 | 6.8 | heavy | R-H4 |
| division-26-specifications | 3 | 124 | 21.4 | 0 | 6.9 | heavy | R-H2 |
| eor-review-corrections | 9 | 94 | 18.3 | 0 | 14.0 | heavy | R-H1,H2,H3 |
| foundation-strategy | 8 | 50 | 107.9 | 0 | 13.3 | heavy | R-H1,H2,H3 |
| frame-extension-method | 9 | 35 | 63.4 | 0 | 13.2 | heavy | R-H1,H2,H3＋run 佐證 |
| heat-rejection-life-cycle-cost | 5 | 50 | 78.7 | 0 | 20.9 | heavy | R-H1,H2,H3 |
| lv-cable-sizing | 6 | 32 | 3.6 | 0 | 14.3 | heavy | R-H1,H3 |
| mv-conveyance-study | 4 | 66 | 27.9 | 0 | 10.0 | heavy | R-H1,H2,H3 |
| roof-deck-design | 5 | 31 | 4.3 | 0 | 10.5 | heavy | R-H1,H3 |
| seismic-diaphragm-shear | 6 | 40 | 10.1 | 0 | 6.1 | heavy | R-H1,H2 |
| wind-diaphragm-shear | 6 | 37 | 3.6 | 0 | 8.0 | heavy | R-H1,H3 |

計：light 14（其中 12 為 MCP world-export memo 題）／heavy 14／uncertain 1。

預估成本（strata 單題串行）：light quick 15–45 min／題（build ~1 min＋agent ≤ QUICK_SEC＋judge）；heavy main 2–4 h／題（frame-extension 實測 3 h 58 m）。

建議實驗組合（等同意，見 §1 下一個可執行任務）：EXP-015 quick＝`fire-test-validation-memo`（L2，純檔案）、`emergency-spillway-check`（L1，MCP×8，同時實戰驗證 P1-07）、`engineers-estimate-check`（L1，電機域）＋探測 `data-center-site-model`；EXP-016 main＝`roof-deck-design`＋`eor-review-corrections`（`frame-extension-method` 已有基線 0.3617 充當第三代表，不重跑）。
