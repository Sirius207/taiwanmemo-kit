# 資料放在哪裡

資料放在**資料資料夾**：`config.yaml` 所在的資料夾。程式從目前的資料夾往上找第一個有 `config.yaml` 的資料夾；設了 `TWMEMOKIT_ROOT=<資料夾>` 就用那個。每個檔案的位置都可以在 `config.yaml` 的 `paths:` 改（相對路徑以資料資料夾為準），程式在 `twmemokit/paths.py`。

這些都是你的資料：不要 commit 到公開的 repo，不要貼到 issue 或其他服務。kit 的 `.gitignore` 已排除常見的檔名。

| 位置（預設） | `paths:` 的鍵 | 內容 | 誰寫 | 能不能手改 |
|---|---|---|---|---|
| `config.yaml` | — | 網站名稱、聯絡方式、profile、各檔案位置 | 你 | 可以 |
| `.env` | `env` | 選填的 API key（範例 `examples/env.example`） | 你 | 可以；不要印出來或分享 |
| `posts.jsonl` | `posts` | 匯入的貼文（標準格式，見 `input-format.md`） | 匯入器 | 可以，但建議重新匯入 |
| `attachments/<post_id>/` | — | 貼文圖片、`ocr.json`（圖片文字快取） | 匯入器 | 不用 |
| `classes.jsonl` | `classes` | 每則貼文的標題、摘要、地區與子分類 | `classify` | 可以：在最後加一行同一則貼文的新結果就會蓋掉舊的 |
| `llm_tasks/` | `llm_tasks` | Claude Code 模式的題目（`*.prompt.md`）與答案（`*.response.md`） | 指令寫題目、Claude Code 寫答案 | 只寫答案 |
| `timeline/events/` | `timeline` | 各地區的事件時間軸 | `timeline_build` | 不要；用時間軸頁面的修正功能（寫進 `timeline/手動修正.md`） |
| `timeline/factchecks/` | `timeline` | 查核報告（一個事件一份 JSON）、政策庫 `policies.json` | `factcheck_cli save`、修改工具 | **不要直接改**：用 `twmemokit/tools/` 的工具，它們會檢查並留下修改紀錄 |
| `timeline/facts.json` | `timeline` | 共用的事實（同一件事被多份報告提到時的標準寫法）；`points` 可以是字串或時間軸要點（`twmemokit/fact_points.py`） | `twmemokit/tools/stmt.py` 等工具 | 不要直接改 |
| `timeline/human_checks.jsonl` | `timeline` | 協作者核對單則事實的紀錄，一行一筆：事實 key、化名代號（`reviewer`）、日期、核對當時事實文字的雜湊（`text_sha`）。算進「已經 N 人查核」；事實改寫後雜湊對不上就不算 | 網站自己的匯入工具 | 不用 |
| `timeline/rewrites/` | `timeline` | 修改前後的紀錄 | 修改工具 | 不用 |
| `people.yaml` | `people` | 人物與機構名冊：黨籍、職稱、期間（範例 `examples/people.example.yaml`） | 你；`people roster` 會加草稿 | 可以，黨籍職稱要附來源 |
| `timeline_sources.yaml` | `sources` | 媒體帳號的分級（讓媒體的貼文排在個人貼文前面） | 你 | 可以 |
| `tools/facts/public-hide.txt` | `hide` | 公開版不輸出的事實，一行一個 key，`#` 後寫原因 | 你、`takedown` | 可以 |
| `tools/facts/public-redact.txt` | `redact` | 公開版的姓名替換：`姓名 | 改為 | 前面職稱的 regex` | 你 | 可以 |
| `tools/facts/privacy-ok.txt` | `privacy_ok` | 隱私檢查看過、確定沒問題的例外：`<key>  <規則>  # 原因` | 你 | 可以 |
| `tools/facts/takedown-log.jsonl` | `takedown_log` | 隱藏與下架的紀錄 | `takedown` | 不用 |
| `exports/` | `exports` | 輸出的網頁、`check-list.md` | `facts_export` | 不用（每次重新產生） |
| `kb/<書名>/` | `kb` | 知識庫：`book.json`、`sources.json`、`guides/`、`concepts/`、`index.html`（`docs/kb.md`） | `kb init`、`kb sources`、`kb build`；條目由 Claude Code 或你寫 | 寫條目 |
| `logs/` | `logs_dir` | 執行紀錄 | 程式 | 不用 |

`docs/factcheck-principles.md`（`paths.principles`）：如果你有一份完整的原則要取代 profile 的，放在這裡；沒有的話用 profile 的原則（見 `twmemokit/profile.py`）。

## Profile

`config.yaml` 的 `profile:` 選一組設定（預設 `taiwan_politics`，在 `twmemokit/profiles/`）：來源分級、用字、地區與子分類、選舉日期、查核原則。要改的話：

- 複製整個 profile 資料夾，改 `profile:` 指向它；或
- 用 `profile_overrides: <資料夾>` 只補幾個檔案：YAML 逐鍵合併到 profile 的；那裡的 `principles.md` 會接在 profile 原則的後面，當作你自己的規則。
