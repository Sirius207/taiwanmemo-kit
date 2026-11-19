# 架構

Taiwan Memo Kit 怎麼組成：資料怎麼流、程式分成哪幾塊、網站怎麼加上自己的部分。每一步的指令見 [`pipeline.md`](pipeline.md)；一則貼文走一遍見 [`how-it-works.md`](how-it-works.md)。

kit 只用檔案，不用資料庫：所有資料都是資料資料夾裡的 JSON、JSONL、YAML 與 Markdown（見 [`data-layout.md`](data-layout.md)）。

## 資料怎麼流

```mermaid
flowchart LR
    export[你的匯出檔<br/>JSONL／CSV／連結] --> imp[匯入<br/>importers]
    imp --> posts[(posts.jsonl<br/>attachments/)]
    posts --> cls[分類<br/>classify]
    cls --> classes[(classes.jsonl)]
    posts --> tl[排時間軸<br/>timeline_build]
    classes --> tl
    tl --> events[(timeline/events/)]
    events --> fc[查核<br/>factcheck_cli]
    posts --> fc
    fc --> reports[(timeline/factchecks/)]
    reports --> st[寫事實<br/>tools.stmt]
    st --> reports
    st --> facts[(timeline/facts.json)]
    reports --> chk[檢查<br/>lint_text／privacy_lint]
    facts --> chk
    reports --> web[本機頁面<br/>web]
    facts --> web
    events --> web
    reports --> out[輸出<br/>facts_export]
    facts --> out
    events --> out
    out --> site[(exports/<br/>個人版／公開版)]

    cls -. 題目與答案 .- tasks[(llm_tasks/)]
    tl -. 題目與答案 .- tasks

    classDef model fill:#e9eefe,stroke:#2f5bea
    classDef human fill:#fdf3d7,stroke:#9a6a00
    class cls,tl,fc,st model
    class out human
```

- 藍色框用到模型：預設在 Claude Code 對話裡做（題目寫進 `llm_tasks/`），也可以改用 API。查核時 Claude Code 自己搜尋、讀網頁。
- 黃色框要人決定：公開版輸出前一定先問。
- 其他步驟只有程式，不連網、不呼叫模型（查核與交叉檢查例外，見下）。
- 選用的步驟沒畫在圖上：交叉檢查（`tools.crosscheck`、`gemini_batch`、`gpt_batch`，要 key）、來源存檔（`tools.archive_sources`）、下架（`tools.takedown`）。

## 程式分成哪幾塊

```mermaid
flowchart LR
    subgraph input[輸入]
        direction TB
        importers --- posts_mod[posts<br/>讀貼文] --- urls[urls<br/>貼文 id] --- ocr[ocr、attachments<br/>圖片與圖片文字]
    end
    subgraph model[模型的工作]
        direction TB
        llm_tasks[llm_tasks<br/>Claude Code 模式] --- keys[keys<br/>選填的 API key] --- classify --- timeline[timeline_build<br/>與 timeline_*]
    end
    subgraph check[查核]
        direction TB
        factcheck[factcheck<br/>factcheck_cli] --- evidence[evidence_tiers<br/>來源分級] --- polite[polite<br/>有禮貌地抓網頁]
    end
    subgraph factsg[事實]
        direction TB
        tools[tools/<br/>stmt、report_edit…] --- facts_data[facts_data<br/>事實頁的資料] --- people[people、sensitivity<br/>名冊、敏感度]
    end
    subgraph gate[檢查]
        direction TB
        facts_lint[facts_lint<br/>lint_text、privacy_lint] --- terminology
    end
    subgraph output[輸出]
        direction TB
        web[web<br/>本機頁面] --- facts_export[facts_export<br/>timeline_export] --- site_pages[site_pages、static/]
    end
    subgraph base[設定（每一塊都會用到）]
        direction TB
        paths[paths<br/>資料在哪] --- settings[settings<br/>config.yaml] --- profile[profile、taxonomy、topics<br/>在地設定] --- ext[ext<br/>擴充點]
    end
    input --> model --> check --> factsg --> gate --> output
    linkStyle 0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15 stroke:transparent
```

| 模組 | 做什麼 |
|---|---|
| `importers` | 把 JSONL、CSV、連結清單轉成標準格式，存進 `posts.jsonl` |
| `posts` | 讀貼文：預設 `posts.jsonl`，網站可以換成自己的來源（`post_store`） |
| `urls` | 從網址算出貼文 id |
| `ocr`、`attachments` | 貼文圖片的位置與圖片文字（macOS Vision，選用） |
| `llm_tasks` | Claude Code 模式：模型呼叫變成 `llm_tasks/` 裡的題目 |
| `classify` | 每則貼文的標題、摘要與 [地區, 子分類] |
| `timeline_build` 與 `timeline_*` | 依地區把貼文分成事件；`timeline_corrections` 套用人工修正 |
| `factcheck`、`factcheck_cli` | 查核一個事件、存報告；Claude Code 模式與 API 模式共用同一套存檔 |
| `evidence_tiers` | 依網域決定來源等級（A／B／C／D／中國官方） |
| `polite` | 讀官方網站：robots.txt、一次一個請求、間隔 3 秒、誠實的 User-Agent |
| `tools/` | 寫事實與修改報告的工具（會檢查、留下修改紀錄、有修改上限） |
| `facts_data` | 組成事實頁的資料（內部版與公開版） |
| `people`、`sensitivity` | 名冊與每則事實的敏感度 |
| `facts_lint`、`terminology` | 文字、隱私、用字的檢查規則 |
| `web` | 本機頁面：`/timeline/`、`/facts/`，以及查核用的 API |
| `facts_export`、`timeline_export` | 輸出靜態網頁（個人版、公開版） |
| `site_pages` | kit 的頁面加上網站自己的頁面 |
| `paths`、`config`、`settings`、`profile`、`taxonomy`、`topics` | 資料位置、設定、在地設定（來源分級、用字、地區與子分類、原則） |
| `timeline_sources` | 媒體帳號的分級（讓媒體的貼文排在個人貼文前面） |
| `models`、`locks`、`logs` | 共用的資料型別、一次只讓一個工具寫報告、執行紀錄 |
| `ext` | 擴充點（見下） |

另有幾個給網站自己的輸入用的輔助模組（`notes_reader`、`csv_source`、`enrich`）；kit 的主流程只用到 `enrich` 裡解析模型回答的一個小函式。

## 網站怎麼加上自己的部分

kit 不需要改程式，網站用設定與擴充點加上自己的東西：

```mermaid
flowchart LR
    subgraph site[你的網站（另一個 repo 或資料夾）]
        cfg[config.yaml]
        inc[include:<br/>settings.yaml]
        pages[自己的頁面<br/>static_overrides]
        over[profile_overrides<br/>別名、自己的原則]
        mod[自己的 Python 模組<br/>extensions:]
    end
    subgraph kit[Taiwan Memo Kit]
        settings[settings]
        site_pages[site_pages]
        profile[profile]
        ext[ext]
        hooks{{hooks:<br/>post_store、inputs、views、<br/>timeline_tags、web}}
    end
    cfg --> settings
    inc --> settings
    pages --> site_pages
    over --> profile
    mod -- register(reg) --> ext --> hooks
```

| 擴充點 | 用途 |
|---|---|
| `include:` | 把網站的設定放在可以 commit 的檔案，`config.yaml` 只放本機的東西 |
| `site.static_overrides` | 同名檔案取代 kit 的頁面（首頁、關於、更正紀錄、查核原則、404），也可以加上 kit 沒有的頁面（例如使用條款） |
| `profile_overrides` | 逐鍵補充 profile 的 YAML；`principles.md` 接在原則後面 |
| `extensions:` 的 `post_store` | 貼文從網站自己的地方讀（例如自己的索引） |
| `inputs`、`views` | 時間軸的輸入與時間軸清單換成網站自己的 |
| `timeline_tags` | 時間軸上加網站自己的分道 |
| `web` | 本機伺服器加上網站自己的頁面與 API |
