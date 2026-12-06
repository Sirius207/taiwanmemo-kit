# Taiwan Memo Kit：給 Claude Code 的說明

## 這是什麼

使用者自己收藏的公共事務貼文 → 事件時間軸 → 查核報告 → 事實 → 靜態網頁。使用者是內容的整理者與發布者；你幫他做，但發不發布由他決定。指令與流程見 `README.md`。

## 先讀

- `docs/architecture.md`：架構圖（資料流、模組、擴充點）。改程式前先看。
- `docs/how-it-works.md`：一則虛構貼文走過每一步，以及拆主張、下判定的順序。
- `docs/kb.md`：知識庫（事實或貼文 → GitBook 風格的書）。
- `docs/pipeline.md`：每一步的指令、輸入輸出、哪步用模型、哪步要人判斷。其他文件：`docs/input-format.md`（貼文格式）、`docs/data-layout.md`（資料檔案）、`docs/modes.md`（個人版與公開版）、`docs/report-form.md`（錯誤回報）。
- `twmemokit/profiles/<profile>/principles.md`：查核與寫作的規則（`config.yaml` 的 `profile:`，預設 `taiwan_politics`）。你寫給讀者的文字都照這份原則。`uv run python -m twmemokit.factcheck_cli rules` 會印出原則與報告格式。
- 沒有 `config.yaml`：跑 skill `memo-setup`。

## 資料在哪

- 資料放在 `config.yaml` 所在的資料夾（或 `TWMEMOKIT_ROOT` 指定的資料夾）：`posts.jsonl`、`classes.jsonl`、`timeline/`、`exports/`、`llm_tasks/`、`.env`。
- 這些都是使用者的資料：不要 commit，不要貼到 issue 或外部服務。`.env` 的內容不要印出來。

## 資料怎麼來

- kit 只吃標準格式（`twmemokit/importers.py` 的欄位說明）：`jsonl`、`csv`、`links` 三種匯入器。
- 只有網址、沒有內文時：**不要用 WebFetch 或瀏覽器去抓 Threads、Facebook、Instagram 的頁面。** 請使用者貼上內文，或提供含內文的匯出檔。kit 不提供抓取社群平台的工具。
- 使用者貼上的內文，寫成 `posts.jsonl` 格式的一行再用 `importers jsonl` 匯入，`source` 照實填。
- 新聞網址可以當成貼文匯入（`source: news`）；查核時新聞是被查的說法，不是證據。

## 模型模式

- 預設用 `--llm claude-code`：用使用者自己的 Claude 訂閱方案的額度，不另外按用量計費。指令把題目寫成 `llm_tasks/<id>.prompt.md`，你把答案寫在 `<id>.response.md`，再跑一次同一個指令。
- 照題目要的格式回答；不確定就照實寫不確定，不要編。
- 不加 `--llm claude-code` 是 API 模式，要 `ANTHROPIC_API_KEY` 而且會花錢；沒有 key 時指令會印「未設定，跳過」。不要替使用者決定花錢：先說預估費用、等同意。

## 查核時一定要做到

- 查事實，不查意見；不同立場用同一把尺。
- 查不到不等於是假的；提案不等於通過。
- 每個「找不到」都要有查詢紀錄；回報時分「找到／查無／未查」，不可整批標成找不到。
- 來源分級照 profile 的 `sources.yaml`；只有 D 級來源時判「無法確認」，D 級來源不當證據（主張本身關於它們時除外）。
- 存報告用 `factcheck_cli save`；改報告一律用 `twmemokit/tools/` 裡的工具（`report_edit`、`fix_wording`、`rejudge`、`edit_text`、`addev`…），不要直接編輯 JSON。工具會留修改前後紀錄，每份報告有修改次數上限；到上限時告訴使用者，不要自己解除。

## 抓網頁

- 讀官方網站與來源一律經 `twmemokit/polite.py`：先看 robots.txt，同一個網站一次一個請求、至少間隔 3 秒，用誠實的 User-Agent。
- 被擋（403、429、連線被拒）就停，換其他出處；不繞過 CAPTCHA 或 Cloudflare 驗證，不換身分再試。

## 隱私（任何模式都適用）

- 一般人不寫姓名與可回推身分的細節；未定讞的一般人被告不寫姓名。
- 未成年人、自殺細節、健康、性犯罪被害人照原則 §9。
- 選舉投票日前的民調禁止期照 profile 的 `lint.yaml` 與原則處理。

## 輸出

- 個人版（預設，`facts_export`）：給自己看，含作者帳號與貼文連結；絕不上傳。
- 公開版（`facts_export --mode public`）：只在使用者明確要求時做。先把確認提示的內容轉述給使用者，得到同意才繼續；不要自己加 `--yes`。檢查不過就停，告訴使用者哪裡不過；不要為了通過檢查改寫事實而不說。
- 不要替使用者部署、發文、送表單或送出 archive.org 存檔。

## 改完跑檢查

```bash
uv run python -m twmemokit.tools.lint_text           # 要零
uv run python -m twmemokit.tools.lint_text --warn    # 提醒逐條看
uv run pytest -q
```

## 常用指令

| 做什麼 | 指令 |
|---|---|
| 匯入 | `uv run python -m twmemokit.importers jsonl|csv|links <檔案>` |
| 分類 | `uv run python -m twmemokit.classify --llm claude-code` |
| 時間軸 | `uv run python -m twmemokit.timeline_build --llm claude-code` |
| 查核 | `uv run python -m twmemokit.factcheck_cli pending|rules|prepare|save …` |
| 寫事實 | `twmemokit/tools/stmt.py`（說明在檔案開頭）；找既有事實用 `twmemokit.tools.findst`；要點改成時間軸用 `twmemokit.tools.points` |
| 檢查 | `twmemokit.tools.lint_text`、`twmemokit.tools.privacy_lint` |
| 本機頁面 | `uv run python -m twmemokit.web --port 5001` |
| 輸出 | `uv run python -m twmemokit.facts_export [--mode public]` |
| 知識庫 | `uv run python -m twmemokit.kb init|sources|update|build <書名>`（`update` 用 `--llm claude-code`）（說明在 `docs/kb.md`；書在資料資料夾 `kb/`，不 commit；個人版不上傳，公開版用 `build --mode public`，跟事實帳本公開版一樣先轉述確認、不要自己加 `--yes`）。建書前先問使用者 `--cite`：公共事務用 `facts`（只引用事實，貼文只當待查線索），生活類可用 `posts` |

## 改程式

- 程式在 `twmemokit/`，測試在 `tests/`；改了就跑 `uv run pytest -q`。
- 測試與 `examples/` 只用虛構的人名、帳號與事件。
- 網站自己的頁面與功能用擴充點（`twmemokit/ext.py`、`site.static_overrides`），不要寫死在 kit 裡。
- commit 前跑 `uv run pre-commit run --all-files`（ruff、不 commit 使用者資料、金鑰、大檔案）；第一次先 `uv run pre-commit install`（同時裝上檢查 commit 訊息的 commit-msg hook）。

## Commit 訊息

用 [Conventional Commits](https://www.conventionalcommits.org/)：`類型(範圍): 說明`，範圍可省略，說明照現在的寫法，寫改了什麼、為什麼。本機 commit-msg hook 與 CI（`commit-messages` job）都會檢查，類型只能用下列幾種。

- 類型：`feat`（新功能）、`fix`（修錯）、`docs`（文件、原則）、`test`、`ci`（`.github/`）、`refactor`（行為不變）、`chore`（依賴、雜項）
- 範圍用模組或區塊名：`facts`、`timeline`、`factcheck`、`importers`、`export`、`review`、`profile`、`skills`
- 例：`feat(facts): human checks of single facts, reset when the fact is rewritten`、`fix(export): …`、`docs(profile): …`
- 不相容的改動在類型後加 `!`，並在內文寫 `BREAKING CHANGE: …`

## Skills

每個 skill 的步驟與護欄在 `skills/<名稱>/SKILL.md`（`.claude/skills` 是連到它的捷徑）。這個 repo 同時是 Claude Code plugin 與它自己的 marketplace（`.claude-plugin/plugin.json`、`.claude-plugin/marketplace.json`）。

- skill 裡的指令一律寫 `twmemo <模組> …`（`twmemokit/cli.py`），不寫 `uv run python -m …`：plugin 使用者在自己的資料資料夾裡，沒有 kit 的 clone。檔案位置寫 `$(twmemo where)/…`，範例檔寫 `$(twmemo examples)/…`。
- 改了資料資料夾要遵守的規則（上面「資料在哪」到「輸出」）時，同步改 `examples/CLAUDE.example.md`：`memo-setup` 會把它複製成 plugin 使用者資料夾裡的 `CLAUDE.md`。
- 改版時 `pyproject.toml` 與 `.claude-plugin/plugin.json` 的 `version` 一起改（`tests/test_plugin.py` 會檢查）。

| skill | 使用者會這樣說 | 做什麼 |
|---|---|---|
| `memo-setup` | 開始、設定、第一次用 | 建資料資料夾與 `config.yaml`，說明模型模式，選用：自己的主題 |
| `memo-import` | 匯入、加這些貼文、這是我的 CSV | 選匯入器、匯入、回報新增與缺內文 |
| `memo-llm-tasks` | 跑分類、更新時間軸、回答任務 | 回答 `llm_tasks/` 的題目並重跑指令 |
| `memo-next-batch` | 跑下一批、處理新貼文 | 分類 → 時間軸 → 列出待查核事件（不自動查核） |
| `memo-factcheck` | 查核、查這幾個事件 | 照原則查核並存報告 |
| `memo-facts` | 寫成事實、整理事實卡 | 從報告寫事實與各方說法 |
| `memo-check` | 檢查、lint、看有沒有問題 | 跑檢查，分「會擋」與「提醒」回報 |
| `memo-export` | 輸出、產生網頁、我要公開 | 個人版；公開版先轉述確認提示、等同意 |
| `memo-crosscheck` | 交叉檢查、用 Gemini／GPT 再看一次 | 選用、付費的第二模型比對，被標記的回原文核對 |
| `memo-review-panel` | AI 模擬審查、用律師角度看 | 三種角色審查到都接受（不是法律意見） |
| `memo-archive` | 存檔來源、archive | 查 archive.org 存檔並寫回報告 |
| `memo-hide` | 這則不要放、下架、有人回報個資 | 從公開版隱藏、改寫、記錄 |
| `memo-roster` | 建名冊、更新人物 | `people.yaml` 草稿與黨籍職稱檢查 |

每個 skill 都遵守：不 commit 使用者資料、不替使用者部署、輸出公開版前一定先問、改報告用工具不直接改 JSON。
