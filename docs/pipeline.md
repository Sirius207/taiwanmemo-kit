# 流程

從收藏的貼文到一份可以分享的事實帳本，每一步的輸入、輸出、指令，以及哪一步用模型、哪一步要人判斷。指令都在資料資料夾裡執行（見 `data-layout.md`）。想先看一則貼文怎麼走完全程，讀 [`how-it-works.md`](how-it-works.md)。

「模型」欄：**CC** 表示預設在 Claude Code 對話裡做（`--llm claude-code`，題目寫進 `llm_tasks/`，回答後再跑一次同一個指令；用的是你自己的 Claude 訂閱方案的額度，不另外按用量計費）；**API** 表示也可以用 `ANTHROPIC_API_KEY` 直接呼叫（依用量付費，會先估價）。用量的大概見文末「大概要用多少」。

| 步驟 | 指令 | 輸入 → 輸出 | 模型 | 人要做的事 |
|---|---|---|---|---|
| ① 設定 | 複製 `examples/config.example.yaml` | → `config.yaml` | — | 網站名稱、聯絡方式；選 profile |
| ② 匯入 | `twmemokit.importers jsonl｜csv｜links` | 你的匯出檔 → `posts.jsonl` | — | 補「待補內文」的貼文 |
| ③ 分類 | `twmemokit.classify --llm claude-code` | `posts.jsonl` → `classes.jsonl` | CC／API | 分錯的在 `classes.jsonl` 加一行蓋掉 |
| ④ 時間軸 | `twmemokit.timeline_build --llm claude-code` | 分好類的貼文 → `timeline/events/` | CC／API | 修正事件：在 `timeline/手動修正.md` 寫 move／merge／split／title／date…（時間軸頁可改分道） |
| ⑤ 查核 | `twmemokit.factcheck_cli pending → prepare → save` | 事件的貼文 → `timeline/factchecks/` | CC（搜尋、讀網頁）／API | 選要查的事件；看判定 |
| ⑥ 寫事實 | `twmemokit.tools.findst`、`stmt` | 報告 → 報告裡的事實、`timeline/facts.json` | CC | 確認一句一件事、來源對得上 |
| ⑦ 檢查 | `twmemokit.tools.lint_text [--warn｜--style]`、`privacy_lint` | 報告與事實 → 問題清單 | — | 逐條看提醒 |
| ⑧ 交叉檢查（選用） | `twmemokit.tools.crosscheck prefetch`、`gemini_batch`／`gpt_batch` | 公開版事實＋來源全文 → 報告的 `reviews` | Gemini／GPT（要 key、付費） | 被標記的事實回到來源原文核對 |
| ⑨ 存檔來源（選用） | `twmemokit.tools.archive_sources` | 來源網址 → `archive_url` | — | 決定要不要送出新的存檔 |
| ⑩ 看頁面 | `twmemokit.web --port 5001` | 全部 → 本機頁面 | — | 讀過再輸出 |
| ⑪ 輸出 | `twmemokit.facts_export [--mode public]` | 全部 → `exports/` | — | 公開版：先讀確認提示與 `check-list.md` |
| ⑫ 回報與下架 | `twmemokit.tools.takedown` | 讀者回報 → 隱藏清單、紀錄 | — | 判斷、改寫、重新輸出 |

指令前面都要加 `uv run python -m`。

## 各步驟

**② 匯入**：格式與規則見 `input-format.md`。不連網、不呼叫模型；macOS 裝了 `ocr-mac` 會順便辨識圖片文字。

**③ 分類**：每則貼文得到一個短標題、一句摘要，以及 0–3 組 [地區, 子分類]（profile 的 `taxonomy.yaml`）。與公共事務無關的貼文不分類。

**④ 時間軸**：每個地區一條時間軸（中央、全國、各縣市、兩岸、中國、國際），同一件事的貼文合成一個事件。新貼文會排進既有的事件，`--rebuild` 才全部重排。

**⑤ 查核**：一個事件的所有貼文一起查，產出一份報告。Claude Code 模式：

```bash
uv run python -m twmemokit.factcheck_cli pending --view 台灣/地方/台北   # 還沒查的事件
uv run python -m twmemokit.factcheck_cli rules                         # 查核原則與報告格式（AI 讀的全文）
uv run python -m twmemokit.factcheck_cli prepare <post_id> …           # 要查的貼文與圖片
uv run python -m twmemokit.factcheck_cli save report.json             # 檢查格式後存檔
```

API 模式：`factcheck_cli check --view <地區> --max-events 10`（先估價、問過才送）。查核的規則在 profile 的 `principles.md`：只查事實不查意見、同一把尺、查不到不等於假、提案不等於通過、每個「找不到」都有查詢紀錄。

**⑥ 寫事實**：報告判的是「貼文說得對不對」；事實寫的是「查證後實際發生了什麼」，一句一件事，每句附來源。先用 `findst` 找有沒有已經寫過的同一件事，再用 `stmt` 寫入（規則在 `twmemokit/tools/stmt.py` 開頭與原則 §8）。

一則事實的要點（`points`）可以是一句話，也可以寫成時間軸：`{"date": "09-09", "role": "校方", "actors": ["名冊裡的名字"], "text": "…"}`。`role` 是發言的一方（校方、家長、主管機關、議員…），`actors` 是 `people.yaml` 裡的人或機構。只要有一個要點是這種寫法，事實頁就把要點依日期排成時間軸，每點一張卡片：第一行是發言方與人名（滑過或點人名會顯示職稱），第二行是內容，下面是這點的來源。`side` 寫 `支持方` 的卡片靠左、`質疑方` 靠右，兩方都不是的（法院、媒體報導、背景）不寫，標成「其他」；只有一方時不分左右。公開版只顯示公眾人物與機構的名字；一般人的標籤拿掉，內文裡的名字換成發言方。公眾人物的判斷看 `people.yaml` 有沒有職稱：要點稱某人「立委」「議員」「局長」「參選人」…但他在名冊裡還沒有職稱時，`lint_text --warn` 列出「隱私：可能是公眾人物，公開版卻不顯示」，`points apply` 也會印出 `NOTE not public`，在名冊補上職稱即可。新增要點（沒有要點的事實、後續發展）用 `{"key", "add": [...]}`，修改紀錄寫「補充」，不列入更正紀錄。已寫好的要點用 `points` 工具轉換：

```bash
uv run python -m twmemokit.tools.points show <事實 key>      # 列出要點與編號，並建議拆出開頭的日期
uv run python -m twmemokit.tools.points apply edits.json     # [{"key", "i", "date", "actors", "role", "text", "why"}]；一句拆成多句用 "split": [...]
```

哪些事實該寫成時間軸見原則 §8.3 第 8 點；`lint_text.py --warn` 的「寫法：適合寫成時間軸」列出還沒寫成時間軸、但內文與要點有 3 個以上日期（前後至少 7 天）或多方說法的事實（`fact_points.timeline_hint`）。只改哪一點屬於哪一方用 `{"key", "set_sides": {"<編號>": "支持方" | "質疑方" | ""}, "why"}`，算改格式。工具會檢查數字沒少、`role` 不是空的、`actors` 都在名冊裡，修改前後記在 `timeline/rewrites/points.jsonl`。只把日期移出來、文字沒改時算改格式，不算更正。

**⑦ 檢查**：`lint_text` 要零（會擋輸出的問題）；`--warn` 是要人看的提醒；`--style` 是寫法提醒；`privacy_lint` 是公開版的隱私關卡。改報告一律用 `twmemokit/tools/` 的工具（`report_edit`、`rejudge`、`fix_wording`、`rewrite_sources`、`addev`…），不要直接改 JSON：工具會檢查數字沒少、引號是原文、改判有查詢紀錄，寫入前也跑會擋輸出的檢查（含要看整個事實頁的 4 條升級提醒），並留下修改前後；每份報告有修改次數上限（`edit_cap`），到了要人核准。

**⑧ 交叉檢查**：讓另一個模型只依來源全文逐句比對事實。結果只記在報告，不改判定；被標記的由 Claude Code 回到來源原文核對，確定有錯才用工具改。沒有 key 時印「未設定，跳過」。

**⑨ 存檔來源**：查 archive.org 有沒有每個來源的存檔，寫回 `archive_url`；`config.yaml` 的 `archive.submit: true` 才會送出新的存檔請求。

**⑪ 輸出**：兩種版本的差別與公開版的關卡見 `modes.md`。

**⑫ 回報與下架**：見 `report-form.md` 與原則 §9.7。

## 大概要用多少

模型的工作量差很多，最重的是查核：

- **分類、排時間軸**：每則貼文的題目與答案都很短，大約幾百到一千多個 token。
- **查核**：以**事件**為單位，不是以貼文為單位；一個事件有一則還是三則貼文，用量差不多。差別在要搜尋、閱讀多少來源：單純的事件幾次搜尋就夠，有爭議或牽涉很多面向的事件要讀很多頁。一個事件的用量是分類一則貼文的好幾百倍。
- **寫事實、檢查**：介於兩者之間，主要看報告的長短。

**Claude Code 模式**用的是你自己的訂閱方案的額度，沒辦法事先算準：除了上面這些，Claude Code 讀檔、跑指令、對話越來越長也會用掉額度。實際的做法是分批：一次查幾十個事件，看額度再決定下一批。

**API 模式**可以參考實際跑過的數字（Sonnet，effort medium，30 多個事件）：一個事件中位數約 40 萬 token，其中八成以上是重複送出的查核原則與先前的對話（有快取，計價便宜）；新產生的內容約一萬多 token；搜尋 4–10 次、讀 0–5 頁；費用中位數約 US$0.4（大約 US$0.2–0.7）。100 個事件大約 US$40。執行 `factcheck_cli check` 前會先估價、問過才送出。

## 用 Claude Code 跑

在 kit 的資料夾開 Claude Code，它會讀 `CLAUDE.md`。常用的說法：「匯入這個檔案」「跑分類」「更新時間軸」「查核台北的事件」「把報告寫成事實」「檢查」「輸出個人版」「我要公開」。輸出公開版、送出付費的 API、送出存檔前，它會先問你。

## 不在 kit 裡的步驟

這個 kit 從台灣備忘錄的整理流程抽出來；台灣備忘錄另有自己的資料收集、協作審閱與部署流程，不在 kit 裡。
