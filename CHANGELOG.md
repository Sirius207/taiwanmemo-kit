# Changelog

## 0.1.0（未發布）

第一版，從台灣備忘錄的整理流程抽出。

- 匯入：`jsonl`、`csv`、`links` 三種匯入器，轉成標準格式 `posts.jsonl`；不連網、不呼叫模型。
- 分類：貼文分到地區（中央、全國、各縣市、兩岸、中國、國際）與子分類（profile 的 `taxonomy.yaml`）。
- 時間軸：依地區把貼文合成事件。
- 查核：Claude Code 模式（`factcheck_cli`）與 API 模式；報告格式檢查、修改工具與修改紀錄。
- 事實帳本：從報告寫成一句一件事的事實，附來源與來源分級。
- 輸出：個人版與公開版；公開版先確認，並跑隱私檢查與連結檢查。
- 交叉檢查：選用的 Gemini／GPT Batch，沒有 key 就跳過。
- Profile `taiwan_politics`：來源分級、用字、地區與子分類、查核原則。
- 範例：12 則虛構貼文，可以跑完整個流程。
- API key 全部選填；整個流程可以只在 Claude Code 裡完成。
- 文件：`docs/pipeline.md`、`input-format.md`、`data-layout.md`、`modes.md`、`report-form.md`。
- Claude Code skills：`memo-setup`、`memo-import`、`memo-llm-tasks`、`memo-next-batch`、`memo-factcheck`、`memo-facts`、`memo-check`、`memo-export`、`memo-crosscheck`、`memo-review-panel`、`memo-archive`、`memo-hide`、`memo-roster`。
- 網站可以在 `profile_overrides` 放自己的 `principles.md`，接在 profile 原則後面。
- 英文 README（`README.en.md`）、`docs/how-it-works.md`、README 的版面示意圖（`docs/images/`，用 `docs/images/render.py` 重新產生）。
