# Taiwan Memo Kit

把自己收藏的社群貼文，整理成**事件時間軸、查核報告和事實帳本**的個人工具。

你收藏了很多關於公共事務的貼文：立委說了什麼、預算刪了什麼、哪個縣市出了什麼事。這個工具幫你：

1. **匯入**收藏的貼文（JSONL、CSV，或只有連結）。
2. **分類**到地區（中央、全國、各縣市、兩岸、中國、國際）與子分類（預算與財政、司法與廉政…）。
3. 依地區排成**事件時間軸**，同一件事的多則貼文合成一個事件。
4. 逐一**查核**事件：貼文說的對不對、有哪些來源、來源有多可靠。
5. 把查核過的內容寫成**事實帳本**：一句一件事，每句附來源。
6. **輸出**成靜態網頁：個人版只給自己看；公開版先經隱私檢查，輸出前會先問你。

整個流程可以在 [Claude Code](https://claude.com/claude-code) 裡完成，**不需要任何 API key**：模型的工作由 Claude Code 在對話裡做，不另外付費。有 API key 的話，也可以改用 API 批次跑。

> **這是個人整理工具，不是查核機構。** 產出是 AI 初稿，公開前請自己逐條讀過。查核與寫作的規則在 `twmemokit/profiles/taiwan_politics/principles.md`。

## 安裝

需要 Python 3.13 與 [uv](https://docs.astral.sh/uv/)。

```bash
git clone https://github.com/Sirius207/taiwanmemo-kit.git
cd taiwanmemo-kit
uv sync
```

選用的部分：

| 額外功能 | 安裝 | 用途 |
|---|---|---|
| `web` | `uv sync --extra web` | 本機頁面（時間軸、事實帳本、分類整理）。`uv sync` 預設已裝 |
| `ocr-mac` | `uv sync --extra ocr-mac` | 用 macOS Vision 讀出貼文圖片裡的文字（只在 macOS） |
| `crosscheck` | `uv sync --extra crosscheck` | 用 Gemini／GPT 再核對一次事實與來源（要 key、要付費）。`uv sync` 預設已裝 |

## 用範例跑一次

`examples/` 裡是 12 則**虛構**貼文（人名、帳號、事件都是編的），可以跑完整個流程。

### 1. 開一個資料夾

你的資料放在 `config.yaml` 所在的資料夾。這裡用 repo 裡的 `my-memo/`（已在 `.gitignore`，不會被 commit）：

```bash
mkdir my-memo
cp examples/config.example.yaml my-memo/config.yaml
cp examples/people.example.yaml my-memo/people.yaml
cd my-memo
```

之後的指令都在 `my-memo/` 裡執行。資料夾也可以放在別處，用 `TWMEMOKIT_ROOT=<資料夾>` 指過去。

### 2. 匯入貼文

```bash
uv run python -m twmemokit.importers jsonl ../examples/posts.example.jsonl
uv run python -m twmemokit.importers links ../examples/links.example.txt
```

貼文存進 `posts.jsonl`。只有連結的貼文記為「待補內文」。匯入不連網、不呼叫模型。格式見 `twmemokit/importers.py`；CSV 用 `--map` 對應欄位名稱。

### 3. 分類

```bash
uv run python -m twmemokit.classify --llm claude-code
```

`--llm claude-code` 不呼叫 API：題目寫進 `llm_tasks/`，在 Claude Code 裡請它「回答 llm_tasks 裡的題目」，再跑一次同一個指令就會讀回答案。結果在 `classes.jsonl`。

### 4. 排時間軸

```bash
uv run python -m twmemokit.timeline_build --llm claude-code
```

一樣：題目在 `llm_tasks/`，回答後再跑一次。事件存在 `timeline/events/`。

### 5. 查核

查核在 Claude Code 裡做：它用自己的搜尋與讀網頁工具找來源，再用這個工具存檔。

```bash
uv run python -m twmemokit.factcheck_cli pending --view 台灣/地方/台北   # 還沒查的事件
uv run python -m twmemokit.factcheck_cli rules                         # 查核規則與輸出格式
uv run python -m twmemokit.factcheck_cli prepare <貼文 id>             # 要查的貼文
uv run python -m twmemokit.factcheck_cli save <報告.json>              # 檢查格式後存檔
```

在 Claude Code 裡可以直接說「查核台北的事件」，它會照 `CLAUDE.md` 的規則跑這幾步。查核報告存在 `timeline/factchecks/`。

### 6. 看本機頁面

```bash
uv run python -m twmemokit.web --port 5001
```

打開 <http://127.0.0.1:5001/timeline/>（時間軸）與 <http://127.0.0.1:5001/facts/>（事實帳本）。

### 7. 輸出

```bash
uv run python -m twmemokit.facts_export                 # 個人版：exports/my-memo-private/，只給自己看
uv run python -m twmemokit.facts_export --mode public   # 公開版：exports/my-memo-public/
```

公開版不含貼文連結、帳號與未證實的說法。輸出前會先問你；隱私檢查或連結檢查有問題就停下來，並在 `exports/check-list.md` 列出最需要先讀的事實。

## 資料放哪裡

| 檔案 | 內容 |
|---|---|
| `config.yaml` | 網站名稱、聯絡方式、使用哪一份 profile；範例見 `examples/config.example.yaml` |
| `.env` | 選填的 API key；範例見 `examples/env.example`。沒填的步驟會印「未設定，跳過」 |
| `posts.jsonl`、`classes.jsonl` | 匯入的貼文與分類 |
| `timeline/` | 事件、查核報告、事實 |
| `exports/` | 輸出的網頁 |

這些都是你的資料，`.gitignore` 已經排除，不要 commit 到公開的 repo。

## 文件

- `docs/pipeline.md`：完整流程（每一步的指令、輸入輸出、哪步用模型、哪步要人判斷）
- `docs/input-format.md`：貼文的標準格式與匯入器
- `docs/data-layout.md`：資料檔案在哪、誰寫、能不能手改
- `docs/modes.md`：個人版與公開版
- `docs/report-form.md`：錯誤回報表單
- `.claude/skills/`：給 Claude Code 的 skills（`memo-setup`、`memo-import`、`memo-factcheck`、`memo-export`…），在 Claude Code 裡直接說「開始」「匯入」「查核」「輸出」就會用到

## 改成適合你的設定

- **網站名稱、聯絡方式**：`config.yaml` 的 `site:`。
- **來源分級、用字、地區與子分類、查核原則**：在 `twmemokit/profiles/taiwan_politics/`。要改的話複製整個資料夾，改 `config.yaml` 的 `profile:` 指過去；或用 `profile_overrides:` 只蓋掉其中幾個檔案。
- **自己的頁面與功能**：`site.static_overrides` 指向放自己頁面的資料夾；`extensions:` 列出自己的 Python 模組（見 `twmemokit/ext.py`）。

## 護欄

- **不經同意不公開**：公開版輸出前一定先問；部署、上傳由你自己做。
- **有禮貌地抓網頁**：讀官方網站與來源時先看 robots.txt，同一個網站一次一個請求、至少間隔 3 秒，用誠實的 User-Agent（`twmemokit/polite.py`）。不繞過 CAPTCHA 或 Cloudflare 驗證。
- **不抓社群平台**：這個工具不自動抓 Threads、Instagram 等平台的內容；貼文由你自己匯出、匯入。
- **「找不到」要真的查過**：每則查核都要有查詢紀錄，沒查過的不可標成查無。
- **隱私**：一般人、未成年、自殺細節等規則見查核原則 §9；公開版另有姓名替換與隱藏清單。

## 測試

```bash
uv run pytest -q
```

## 授權

本工具「按現狀提供」，不保證正確。**AI 產生的內容可能有錯，你發布或分享的內容由你負責。**


- 程式：MIT（`LICENSE`）
- 文件與查核原則（`docs/`、`twmemokit/profiles/*/principles.md`）：CC BY-NC 4.0（`docs/LICENSE`）

這個工具從[台灣備忘錄](https://taiwanmemo.tw)的整理流程抽出來。
