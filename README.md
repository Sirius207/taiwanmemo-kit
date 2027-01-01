# Taiwan Memo Kit

中文 | [English](README.en.md)

[![Tests](https://github.com/Sirius207/taiwanmemo-kit/actions/workflows/test.yml/badge.svg)](https://github.com/Sirius207/taiwanmemo-kit/actions/workflows/test.yml)
[![Python 3.13](https://img.shields.io/badge/python-3.13-blue.svg)](https://www.python.org/downloads/)
[![Code: MIT](https://img.shields.io/badge/code-MIT-green.svg)](LICENSE)
[![Docs: CC BY-SA 4.0](https://img.shields.io/badge/docs-CC%20BY--SA%204.0-lightgrey.svg)](docs/LICENSE)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![pre-commit](https://img.shields.io/badge/pre--commit-enabled-brightgreen?logo=pre-commit)](https://github.com/pre-commit/pre-commit)
[![Conventional Commits](https://img.shields.io/badge/Conventional%20Commits-1.0.0-yellow.svg)](https://conventionalcommits.org)

把收藏的社群貼文，整理成**事件時間軸、查核報告和事實帳本**的個人工具。

**事實帳本**

![事實帳本的版面示意：上方一列月份，左邊依時間列出事實，右邊是一則事實的時間軸，以及引用它的貼文各自的查核結果](docs/images/facts-preview.png)

**時間軸**

![時間軸的版面示意：左邊是地區，中間依子分類分欄排出事件，右邊是彙整貼文](docs/images/timeline-preview.png)

**知識庫**

![知識庫的版面示意：左邊是指南、依子分類分組的條目與維護頁，中間是一個條目的結論、經過、各家說法與出處，下方是連到這頁的其他條目](docs/images/kb-preview.png)

<sub>版面示意，內容以灰色線條代替。</sub>

社群上每天都有大量關於公共事務的貼文：公眾人物說了什麼、做過什麼，各縣市發生了什麼。這個工具把收藏下來的貼文整理成查得到來源、之後找得回來的紀錄：

1. **匯入**收藏的貼文（JSONL、CSV，或只有連結）。
2. **分類**到地區與子分類：
   - 地區：中央、全國、各縣市、兩岸、中國、國際。
   - 台灣（中央、全國、各縣市）的子分類：選舉與政黨；國會與議會；政府運作與憲政；預算與財政；司法與廉政；國防、外交與國安；治安與公共安全；防災與水利；交通與建設；環境與綠地；經濟與產業；能源；勞動與年金；醫療與防疫；食安；社福；兒少與托育；教育；文化、媒體與體育；轉型正義與歷史；網路輿論與假訊息。
   - 兩岸：中配與移民；政黨與兩岸往來；滲透、共諜與介選；軍事威脅；人身安全與跨境鎮壓；國家認同與國際地位；網路輿論與假訊息。
   - 中國：人權迫害；審查與監控；政治體制與歷史；社會民生。
   - 國際：依國家或地區（美國、日本、韓國、歐洲、烏俄、中東、其他）。
   - 分類可以換成自己的（見「改成適合你的設定」）。
3. 依地區排成**事件時間軸**，同一件事的多則貼文合成一個事件。
4. 逐一**查核**事件：貼文說的對不對、有哪些來源、來源有多可靠。
5. 把查核過的內容寫成**事實帳本**：一句一件事，每句附來源。
6. **輸出**成靜態網頁：個人版只給自己看；公開版先經隱私檢查，輸出前會先問過你。

整個流程可以在 [Claude Code](https://claude.com/claude-code) 裡完成，**不需要任何 API key**：分類、排時間軸、查核這些模型的工作，由 Claude Code 在對話裡做，用的是你自己的 Claude 訂閱方案的額度，不另外按用量計費。資料量大時會用掉較多額度，可以分批跑（大概的用量見 `docs/pipeline.md`「大概要用多少」）。有 API key 的話，也可以改用 API 批次跑（依用量付費，執行前會先估價）。

> **這是個人整理工具，不是查核機構。** 產出是 AI 初稿，公開前請自己逐條讀過。查核與寫作的規則在 `twmemokit/profiles/taiwan_politics/principles.md`。

> **不含爬蟲。** 這個工具不會抓 Threads、Facebook、Instagram 等社群平台的內容。貼文請自行取得：用平台或收藏工具的匯出功能，或自己複製內文，存成 [`examples/posts.example.jsonl`](examples/posts.example.jsonl) 的格式（欄位說明見 [`docs/input-format.md`](docs/input-format.md)）再匯入。

## 安裝

需要 Python 3.13 與 [uv](https://docs.astral.sh/uv/)。

### 用 Claude Code plugin（不用 clone）

在 Claude Code 裡：

```
/plugin marketplace add Sirius207/taiwanmemo-kit
/plugin install taiwanmemo-kit@taiwanmemo-kit
```

然後開一個空資料夾當資料夾，在那裡開 Claude Code，說「開始」（或 `/taiwanmemo-kit:memo-setup`）：它會裝好 `twmemo` 指令、複製設定範例和資料夾的 `CLAUDE.md`。之後的步驟都用說的（「匯入」「跑下一批」「查核」「輸出」），指令是 `twmemo <模組> …`，例如 `twmemo factcheck_cli pending`。plugin 更新後再說一次「設定」，讓 `twmemo` 跟著更新。

### 從原始碼

```bash
git clone https://github.com/Sirius207/taiwanmemo-kit.git
cd taiwanmemo-kit
uv sync
```

選用的部分：

| 額外功能 | 安裝 | 用途 |
|---|---|---|
| `web` | `uv sync --extra web` | 本機頁面（時間軸、事實帳本）。`uv sync` 預設已裝 |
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

**範例的事件是編的**，所以查核這步會照常搜尋，但多半查不到，判「無法確認」並記下查過哪裡——這是正確的結果（查不到不等於是假的）。想直接看完整的報告與事實卡長什麼樣子，載入一份**虛構的示範報告**（`EX02BUDGET`；提案、數字和所有來源都是編的，連結指向示範網域）：

```bash
uv run python ../examples/load_demo.py
```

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

### 8. 整理成知識庫（選用）

```bash
uv run python -m twmemokit.kb init 台北 --region 台北              # 引用已查核的事實；還沒查核的事件列為「待查線索」
uv run python -m twmemokit.kb update 台北 --llm claude-code        # 把事實分到條目、一頁一頁改寫；回答 llm_tasks/ 的題目再跑一次
uv run python -m twmemokit.kb build 台北                           # 檢查出處與連結，寫出 kb/台北/index.html
```

一個條目寫一件持續發展的事，各條目互相連結、每句附出處。生活類的主題可以用 `--cite posts` 直接引用貼文。說明在 `docs/kb.md`。

## 資料放哪裡

| 檔案 | 內容 |
|---|---|
| `config.yaml` | 網站名稱、聯絡方式、使用哪一份 profile；範例見 `examples/config.example.yaml` |
| `.env` | 選填的 API key；範例見 `examples/env.example`。沒填的步驟會印「未設定，跳過」 |
| `posts.jsonl`、`classes.jsonl` | 匯入的貼文與分類 |
| `timeline/` | 事件、查核報告、事實 |
| `exports/` | 輸出的網頁 |
| `kb/` | 知識庫的書 |

這些都是你的資料，`.gitignore` 已經排除，不要 commit 到公開的 repo。

## 文件

- `docs/architecture.md`：架構圖——資料怎麼流、程式分成哪幾塊、網站怎麼加上自己的部分
- `docs/how-it-works.md`：一則貼文怎麼變成一則事實——跟著一則虛構貼文走過每一步，以及拆主張、下判定、來源分級、公開前的關卡
- `docs/pipeline.md`：完整流程（每一步的指令、輸入輸出、哪步用模型、哪步要人判斷）
- `docs/input-format.md`：貼文的標準格式與匯入器
- `docs/data-layout.md`：資料檔案在哪、誰寫、能不能手改
- `docs/modes.md`：個人版與公開版
- `docs/kb.md`：知識庫（事實或貼文 → 互相連結的條目）
- `docs/report-form.md`：錯誤回報表單
- `skills/`：給 Claude Code 的 skills（也是 plugin，見「安裝」）（`memo-setup`、`memo-import`、`memo-factcheck`、`memo-export`…），在 Claude Code 裡直接說「開始」「匯入」「查核」「輸出」就會用到

## 參與貢獻

歡迎回報問題、改文件、補測試。怎麼開始、哪些東西不收（爬蟲、真實案例），見 [`CONTRIBUTING.md`](CONTRIBUTING.md)。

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
- 文件與查核原則（`docs/`、`twmemokit/profiles/*/principles.md`）：CC BY-SA 4.0（`docs/LICENSE`），和 Cofacts 的查核內容相同
- 用 kit 整理出來的報告與事實是你自己的內容，不受上面兩份授權限制，用什麼授權發布由你決定

這個工具從[台灣備忘錄](https://taiwanmemo.tw)的整理流程抽出來。
