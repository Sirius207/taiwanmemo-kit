# Taiwan Memo Kit：給 Claude Code 的說明

## 這是什麼

使用者自己收藏的公共事務貼文 → 事件時間軸 → 查核報告 → 事實 → 靜態網頁。使用者是內容的整理者與發布者；你幫他做，但發不發布由他決定。指令與流程見 `README.md`。

## 先讀

- `twmemokit/profiles/<profile>/principles.md`：查核與寫作的規則（`config.yaml` 的 `profile:`，預設 `taiwan_politics`）。你寫給讀者的文字都照這份原則。`uv run python -m twmemokit.factcheck_cli rules` 會印出原則與報告格式。
- 沒有 `config.yaml`：照 `README.md`「用範例跑一次」第 1 步，從 `examples/config.example.yaml` 複製一份，問使用者網站名稱再填。

## 資料在哪

- 資料放在 `config.yaml` 所在的資料夾（或 `TWMEMOKIT_ROOT` 指定的資料夾）：`posts.jsonl`、`classes.jsonl`、`timeline/`、`exports/`、`llm_tasks/`、`.env`。
- 這些都是使用者的資料：不要 commit，不要貼到 issue 或外部服務。`.env` 的內容不要印出來。

## 資料怎麼來

- kit 只吃標準格式（`twmemokit/importers.py` 的欄位說明）：`jsonl`、`csv`、`links` 三種匯入器。
- 只有網址、沒有內文時：**不要用 WebFetch 或瀏覽器去抓 Threads、Facebook、Instagram 的頁面。** 請使用者貼上內文，或提供含內文的匯出檔。kit 不提供抓取社群平台的工具。
- 使用者貼上的內文，寫成 `posts.jsonl` 格式的一行再用 `importers jsonl` 匯入，`source` 照實填。
- 新聞網址可以當成貼文匯入（`source: news`）；查核時新聞是被查的說法，不是證據。

## 模型模式

- 預設用 `--llm claude-code`：指令把題目寫成 `llm_tasks/<id>.prompt.md`，你把答案寫在 `<id>.response.md`，再跑一次同一個指令。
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
| 寫事實 | `twmemokit/tools/stmt.py`（說明在檔案開頭）；找既有事實用 `twmemokit.tools.findst` |
| 檢查 | `twmemokit.tools.lint_text`、`twmemokit.tools.privacy_lint` |
| 本機頁面 | `uv run python -m twmemokit.web --port 5001` |
| 輸出 | `uv run python -m twmemokit.facts_export [--mode public]` |

## 改程式

- 程式在 `twmemokit/`，測試在 `tests/`；改了就跑 `uv run pytest -q`。
- 測試與 `examples/` 只用虛構的人名、帳號與事件。
- 網站自己的頁面與功能用擴充點（`twmemokit/ext.py`、`site.static_overrides`），不要寫死在 kit 裡。
