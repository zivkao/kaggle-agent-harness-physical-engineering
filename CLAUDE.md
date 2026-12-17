# PLE Solo Harness — Claude Code 工作分工

專案背景見 [README.md](README.md)、[DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md)、[progress.md](progress.md)。

## 語言

- 所有給使用者看的輸出一律用繁體中文：回覆、狀態回報、進度摘要、工作結束時的摘要框、提問與選項，以及子 agent 的回報。
- 程式碼、指令、檔名、log 原文、英文專有名詞照原樣，不翻譯。
- 程式內的註解、docstring、commit message 維持現有慣例（英文）。

## 角色

| 角色 | 位置 | 模型 / 強度 | 職責 |
|---|---|---|---|
| session | 主對話（`.claude/settings.json`） | opus / high | 彙整、主管：拆任務、分派、整合結果、與使用者確認、git 提交 |
| planner | `.claude/agents/planner.md` | opus / high | 分析、規劃；唯讀 |
| writer | `.claude/agents/writer.md` | sonnet / medium | 依計畫撰寫程式、測試、文件；不提交 |
| reviewer | `.claude/agents/reviewer.md` | opus / high | 審核 diff、自行跑測試；唯讀 |

## 主 session 工作流程

1. 小事（單一檔案的小修、查一個問題）直接處理，不必分派。
2. 中大型任務：planner 出計畫 → session 確認取捨（必要時問使用者）→ writer 實作 → reviewer 審核 → 需修改則回 writer → session 彙整並提交。
3. 子 agent 的回報是報告不是證據：提交前 session 自己看 diff 與測試結果。
4. 只有 session 可以 `git commit`；身分使用全域 git 設定。
