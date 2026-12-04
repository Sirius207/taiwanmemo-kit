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
- 貼文 id：Threads、Instagram、X、Facebook 的貼文用平台自己的編號；其他網址（新聞、政府網站、Facebook 的 `permalink.php`）改用整個網址算出的代號，不再因為網址最後一段相同（`permalink.php`、`News_Content.aspx`、日期）而被當成同一則。
- 特定收藏工具專用的輸入（筆記 App、特定 App 的 CSV、筆記軟體的摘要與標籤：`notes_reader`、`csv_source`、`enrich`）移出 kit，也不再需要 `beautifulsoup4`；一般的匯入用 `importers`。
- kit 只用檔案，不用資料庫：舊的政治分類樹（`politics_index`）、手動分類頁（`/sort/`）、新貼文清單與連結去重（`new_posts`、`dedup`）移出 kit。
- `docs/architecture.md`：資料流、模組與擴充點的架構圖（Mermaid）。
- 協作者的核對紀錄 `timeline/human_checks.jsonl`：一則事實一筆，算進「已經 N 人查核」，事實改寫後不再算；`facts_export --review` 的副本另附每則事實的核對者化名代號（`reviewers`），讓協作者找到自己核對過的。
- 事實的要點可以寫成時間軸（日期、發言方、相關的人與機構、內容、支持方或質疑方、這點的來源）：事實頁依日期排成卡片，支持方靠左、質疑方靠右、兩方都不是的（法院、報導、背景）標「其他」，另一年的日期年份另起一行，沒有日期的放在「未標日期」之後；人名可看當時職稱，公開版只顯示公眾人物與機構。舊的一句話要點照舊，可以用 `tools/points` 轉換。
- `tools/points`：可改報告裡的事實陳述（`<報告>#<陳述>`）；只把日期移出來算改格式、改錯日期用 `date_fix`、只補來源記為「補來源」；`set_sides` 改支持方／質疑方；`add` 新增要點（沒有要點的事實、後續發展），修改紀錄寫「補充」，不列入更正紀錄。
- `lint_text --warn` 提醒「寫法：適合寫成時間軸」（內文與要點有 3 個以上日期且前後至少 7 天，或多方在 2 個以上日期各有說法；原則 §8.3 第 8 點），以及「隱私：可能是公眾人物，公開版卻不顯示」（要點稱某人立委、議員、局長…但人物表沒有職稱）。
- `report_edit` 的 `link_key`：把說同一件事的事實陳述連到同一則事實（§8.5），不必手改報告。
- 開發：ruff（只開會出錯的規則）與 pre-commit（ruff、不 commit 使用者資料、金鑰、大檔案），CI 也跑；commit 訊息改用 Conventional Commits（`CLAUDE.md`）。
- GitHub：每個 PR 自動跑測試（`.github/workflows/test.yml`）、Dependabot 每月檢查套件更新、`SECURITY.md`（安全與隱私問題私下回報）。
- `CONTRIBUTING.md`：怎麼回報問題、送 PR，哪些貢獻不收（爬蟲、真實案例、特定網站專屬功能）。
- 英文 README（`README.en.md`）、`docs/how-it-works.md`、README 的版面示意圖（`docs/images/`，用 `docs/images/render.py` 重新產生）。
