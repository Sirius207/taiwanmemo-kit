# Changelog

每一類由新到舊排列，日期是改動進到 main 的日期。分類：新增、變更、修正、移除、文件、開發。

## 0.1.0（未發布）

第一版，從台灣備忘錄的整理流程抽出（2026-11-03）。

### 新增

- 2026-12-09 `report_edit` 新增 `source_date` op：替沒有日期的來源補上發布日期（只填空白的日期，`YYYY[-MM[-DD]]` 或「日期不明」），算查核紀錄、不計入改寫上限、不撤回人工確認。
- 2026-12-09 新檢查（§6.3）：摘要標「確實說過」但沒有一項主張判確實說過，擋下（列入基準線管理的提醒）；主張轉述某人的話（「（截圖）某某：」「某某：「…」」「某某稱／表示…」）卻判正確或大致屬實，列為提醒（「貼文稱」「截圖稱」這類貼文本身的主張不算）。
- 2026-12-08 新加的來源要有標題：`points` 與 `report_edit fact_text` 新增來源時，網址的標題要已知（報告主張引用過，或在 `source_meta.json`），否則用 `"titles": {網址: 標題}` 給，會寫進 `source_meta.json`；避免公開版匯出時才發現「來源沒有標題」。
- 2026-12-08 同一件事只有一則（原則 §8.5）：`twmemokit/fact_match.py` 比對事實是否同一件事（同來源、用字幾乎相同、同一人物在幾天內、同一主題），地點、人物、案號不同或日期相差超過 3 天且沒有共同來源的不算。`factcheck_cli save` 與 `stmt.write` 拒絕和既有事實重複的陳述（加 key 或寫 `new_matter`）；`points add` 拒絕幾乎重複的要點（`allow_similar` 例外）；`tools/merge_candidates` 列出可能重複的事實，`not-same` 記錄整理者判定不同的組合，之後不再列出。
- 2026-12-08 `report_edit` 的 `differ` op：把一則說法有出入寫成「貼文寫／查到的事實」兩欄（數字不能少），或刪除重複的一則。
- 2026-12-08 寫入時檢查（`twmemokit/report_io.py`）：`factcheck_cli save` 有擋下的問題就不存；改報告的工具（`report_edit`、`rejudge`、`fix_wording`、`rewrite_sources`、`rewrite_facts`、`points`、`merge_reports`、`judicial_a`、`edit_text`、`addev`）拒絕會讓報告多出擋下問題的那次修改，報告原本就有的問題不擋無關的修改；新的提醒直接印出。工具的 `why` 不能空白、一個字或「同上」。
- 2026-12-08 提醒升級為擋下（`twmemokit/lint_baseline.py`）：正確沒有 A／B 級來源、司法沒有 A 級來源（未查）、點名了沒附上的來源、貼文稱列空白、同一則貼文判定不一致、只有一般媒體沒寫「據〇〇報導」、判定比查證寬、無法確認沒有查詢紀錄、寫了內部資料名稱。基準線（`timeline/lint-baseline.json`）裡的舊件列為待辦，新的在 `lint_text`、公開版匯出與改報告的工具擋下；`lint_text --baseline`（整理者）建立，`--baseline --prune` 拿掉已修好的。
- 2026-12-08 `lint_text --warn` 新提醒：判定比查證寬、無法確認沒有查詢紀錄、無法確認沒寫還缺什麼、錯誤沒有反駁的來源、不起訴／簽結當成證實清白、確實說過只代表說過、寫了認罪而主張與來源都沒有、標題把未證實的主張寫成事件、彙整未查的罪名指控總判定卻是屬實類、來源沒有日期、狀態沒寫截至何時、轉載平台沒標原始媒體、詐騙手法寫在公司旁、寫了內部資料名稱（含修改紀錄）。評價字眼加「改口、親藍、親綠、脫產、喬事、等同官方確認、問 A 答 B」。擋下規則加「陸姓」（§9.1）。
- 2026-12-08 隱私檢查「性犯罪被害人寫了年齡」（原則 §9.1）：事實、要點、主張、說明與來源標題裡，兒童或被害人的年齡和性犯罪字詞寫在同一句時，輸出前擋下；成年的被告（「60 歲男子涉嫌猥褻」）不算。來源標題寫了年齡時，用公開版替換清單改寫。可用 privacy-ok 放行看過的。
- 2026-12-07 `merge_reports KEEP DROP --why`：合併同一事件的兩份報告（貼文、判定、主張、事實陳述、查詢），被合併的移到 `superseded/`；`--same-claim`／`--same-statement` 處理寫法不同的重複項。
- 2026-12-07 `panel_log`：記錄每份報告的角色審查狀態（審查中、通過），事實頁內部版可依此篩選。
- 2026-12-07 `report_edit` 新增 op：`verdict`（和文字修改同一次執行改判，沿用 rejudge 的檢查）、`drop_unchecked`（「未查證項目」移出主張列表，寫進摘要的「本次未查」）、`confidence`、`trail`、`sync_verdict`、`drop_duplicate_claims`；`event_title` 會同步寫一行時間軸的手動修正。
- 2026-12-07 `lint_text --warn` 提醒「指控沒寫被指控方的回應」（原則 §8）與「未查證項目寫成主張」。
- 2026-12-06 Claude Code plugin：repo 同時是 plugin 與它自己的 marketplace（`.claude-plugin/`），`/plugin marketplace add Sirius207/taiwanmemo-kit` 後就能在任何資料夾用，不用 clone。skills 從 `.claude/skills/` 搬到 `skills/`（`.claude/skills` 留一個連過去的捷徑）。
  - `twmemo` 指令（`twmemokit/cli.py`）：`twmemo <模組> …` 跑任何 kit 模組，另有 `where`、`examples`、`python`、`list`、`version`；skills 都改用它，不再假設目前資料夾是 kit 的 clone。
  - `memo-setup` 會安裝 `twmemo`（`uv tool install`，plugin 更新後比對版本重裝），並把 `examples/CLAUDE.example.md` 複製成資料夾的 `CLAUDE.md`，讓資料、隱私、查核、輸出的規則在 plugin 使用者的資料夾也會被讀到。範例檔一起打包進 wheel。
- 2026-12-06 `archive_sources --status <結果檔>`：跑存檔時可隨時查進度與 archive.org 的錯誤（HTTP 5xx、520、429、逾時各幾次、最近 20 筆），工具邊跑邊寫 `<結果檔>.status.json`，每個 5xx 也當下印出。
- 2026-12-05 知識庫（`twmemokit.kb`）：把事實或貼文整理成 GitBook 風格的書，一個條目寫一件事、互相連結、每句附出處（`docs/kb.md`）。
  - `init`／`sources`／`build`：檢查引用與連結，自動產生分類索引、待整理、待寫條目、說法不一致、有時效的資訊、最近更新、所有來源。
  - 建書時選引用方式 `--cite`：`facts` 只引用已查核的事實，還沒查核的時間軸事件列在「待查線索」、不能引用；`posts` 直接引用貼文，每頁標示是貼文的說法。
  - `update`（模型步驟，Claude Code 模式或 API 模式）：待整理的來源先分配到條目，再一頁一頁改寫；寫入前檢查沒拿掉原本的出處、新來源都有引用、沒引用線索；舊版存 `.history/`、紀錄在 `updates.jsonl`。
  - 公開版 `build --mode public`：只給 `cite=facts` 的書，以事實帳本公開版的 `facts.json` 為準；引用到隱藏事實的條目擋下（或用 `public_exclude` 排除），套用公開版遮蔽、一般人姓名與帳號處理，引用連到事實帳本，跑隱私檢查；`--check` 只檢查不寫檔。
  - 2026-12-06 一本書可以有好幾個地區（`--region` 給好幾次）：事實很少的縣市合成一本，分類是縣市；給模型的每則事實標出「地區／子分類」。
  - 書放在資料資料夾的 `kb/`，`.gitignore` 與 pre-commit 都會擋。
- 2026-12-05 `tools/points`：可改報告裡的事實陳述（`<報告>#<陳述>`）；只把日期移出來算改格式、改錯日期用 `date_fix`、只補來源記為「補來源」；`set_sides` 改支持方／質疑方；`add` 新增要點（沒有要點的事實、後續發展），修改紀錄寫「補充」，不列入更正紀錄。
- 2026-12-05 `report_edit` 的 `link_key`：把說同一件事的事實陳述連到同一則事實（§8.5），不必手改報告。
- 2026-12-05 `lint_text --warn` 提醒「寫法：適合寫成時間軸」（內文與要點有 3 個以上日期且前後至少 7 天，或多方在 2 個以上日期各有說法；原則 §8.3 第 8 點），以及「隱私：可能是公眾人物，公開版卻不顯示」（要點稱某人立委、議員、局長…但人物表沒有職稱）。
- 2026-12-04 事實的要點可以寫成時間軸（日期、發言方、相關的人與機構、內容、支持方或質疑方、這點的來源）：事實頁依日期排成卡片，支持方靠左、質疑方靠右、兩方都不是的（法院、報導、背景）標「其他」，另一年的日期年份另起一行，沒有日期的放在「未標日期」之後；人名可看當時職稱，公開版只顯示公眾人物與機構。舊的一句話要點照舊，可以用 `tools/points` 轉換。
- 2026-12-01 協作者的核對紀錄 `timeline/human_checks.jsonl`：一則事實一筆，算進「已經 N 人查核」，事實改寫後不再算；`facts_export --review` 的副本另附每則事實的核對者化名代號（`reviewers`），讓協作者找到自己核對過的。
- 2026-11-21 `report_edit` 的 `event_title`：用中立的寫法改報告的事件標題，算用字修改；新標題仍不符標題規則或沒有改變時拒絕。
- 2026-11-03 匯入：`jsonl`、`csv`、`links` 三種匯入器，轉成標準格式 `posts.jsonl`；不連網、不呼叫模型。
- 2026-11-03 分類：貼文分到地區（中央、全國、各縣市、兩岸、中國、國際）與子分類（profile 的 `taxonomy.yaml`）。
- 2026-11-03 時間軸：依地區把貼文合成事件。
- 2026-11-03 查核：Claude Code 模式（`factcheck_cli`）與 API 模式；報告格式檢查、修改工具與修改紀錄。
- 2026-11-03 事實帳本：從報告寫成一句一件事的事實，附來源與來源分級。
- 2026-11-03 輸出：個人版與公開版；公開版先確認，並跑隱私檢查與連結檢查。
- 2026-11-03 交叉檢查：選用的 Gemini／GPT Batch，沒有 key 就跳過。
- 2026-11-03 Profile `taiwan_politics`：來源分級、用字、地區與子分類、查核原則。
- 2026-11-03 網站可以在 `profile_overrides` 放自己的 `principles.md`，接在 profile 原則後面。
- 2026-11-03 範例：12 則虛構貼文，可以跑完整個流程；API key 全部選填，整個流程可以只在 Claude Code 裡完成。
- 2026-11-03 Claude Code skills：`memo-setup`、`memo-import`、`memo-llm-tasks`、`memo-next-batch`、`memo-factcheck`、`memo-facts`、`memo-check`、`memo-export`、`memo-crosscheck`、`memo-review-panel`、`memo-archive`、`memo-hide`、`memo-roster`。

### 變更

- 2026-12-09 提醒「不起訴／簽結當成證實清白」：`大致屬實`（§4 允許的上限，說明寫出司法結論）不再提醒；引號內的貼文用字、「證實重要」這類非清白的「證實」、「未查到起訴或不起訴」不算。「彙整未查的罪名指控」：「詐騙園區」「檢舉賄選獎金」這類沒有指控對象的詞不算。
- 2026-12-08 「標題用語」與「網傳列攻擊用語」的放行條件收緊：「指」「稱」「批」「說」只在當動詞時算是寫出誰說的（指揮、指標、稱號、名稱、批發、一批、小說等不算）；網傳列的說話者要在同一句裡、攻擊字之前，連續的引號算同一個人說的；「轟」「嗆」「罵」「批評」「怒」也算說話者動詞。「判定比查證寬」不算「未核對逐字稿」。
- 2026-12-08 `edit_text` 算一次修改（受改寫上限管）、數字不能少（`numbers_dropped=True` 例外）、撤回人工確認，修改紀錄寫「更正事實：…」；`addev` 也受改寫上限管、撤回人工確認，修改紀錄寫「補來源：…」，來源已經在的報告不再多一行紀錄。
- 2026-12-08 「判定：正確沒有 A／B 級來源」依媒體表判斷來源等級（`tier_for`），不再直接讀 `tier` 欄位。「司法沒有 A 級來源」查過查無的改稱「司法查無 A 級來源（已查）」。
- 2026-12-07 修改次數上限由 5 次改為 8 次；只改紀錄的修改（查詢紀錄、信心、存檔連結）不算次數；`edit_cap approve --round 名稱 --file ids.txt` 一次核可整輪審查。
- 2026-12-07 `people roster` 不再把主張對象裡的描述詞（替換詞、「一名男子」「某某父親」）當成人名。
- 2026-12-01 事實更正先隱藏；公開版的標籤顯示已有幾人查核。
- 2026-12-01 文件與原則的授權由 CC BY-NC 4.0 改為 CC BY-SA 4.0（與 Cofacts 相同）。
- 2026-11-19 貼文 id：Threads、Instagram、X、Facebook 的貼文用平台自己的編號；其他網址（新聞、政府網站、Facebook 的 `permalink.php`）改用整個網址算出的代號，不再因為網址最後一段相同（`permalink.php`、`News_Content.aspx`、日期）而被當成同一則。
- 2026-11-19 查核不讀社群平台的頁面（`web_fetch` 的 `blocked_domains`）；時間軸頁與查核提示不再帶某個網站自己的設定。
- 2026-11-19 原則：D 級改稱政黨、政治人物或其團隊經營的粉專（附可查的連結），不再用沒有定義的「側翼」；其他粉專也是 D 級。
- 2026-11-17 時間軸：兩個重疊的視圖把完全相同的貼文分成同一件事件時，地區欄只顯示一次；只共用部分貼文的事件兩邊都顯示。

### 修正

- 2026-12-08 事實頁同一則事實下，不同報告寫了一字不差的說法有出入時只列一次。
- 2026-12-07 `report_edit` 的 `fact_text` 與 `verdict` 遇到沒有改變的內容會拒絕，同一份修改檔誤跑兩次不會留下重複的修改紀錄。
- 2026-12-07 只用 key 連到別的事實的陳述，不再讓那則事實的內文變成空白。
- 2026-12-06 知識庫 `update`：同一輪答好的多頁改寫，每次只寫進一頁，其他頁的題目因為「新條目」清單變了而重出；現在整輪用同一份清單，一次全部寫進。
- 2026-12-05 知識庫公開版：從一本書回到所有書的清單沒有連結；`--shelf-url` 在頁首加「所有知識庫」。
- 2026-12-05 知識庫的頁面在嚴格的 Content-Security-Policy（`script-src 'self'`）下打不開：Markdown 套件不再從 CDN 載入（改附在 kit，marked 12.0.2，MIT），頁面程式與資料改成同站的 `kb.js`、`data.js`，`index.html` 不再有內嵌 script。
- 2026-12-05 一則通訊社稿件被另一家媒體轉載時，兩家都寫出來。
- 2026-12-04 查核報告：保留貼文判定 `said`、接受物件格式的 `post_verdicts`、拒絕不合格的主要標籤。
- 2026-12-04 只把談維基百科頁面本身的文字當成維基來源，引用它的文字不算。
- 2026-12-04 「正確」以真實的顏色顯示，不再歸到灰色的「無法判定／意見」。
- 2026-12-03 D 級來源上的「被查核對象」保留：主張談的就是該 D 級媒體自己的頁面時，不算只有 D 級支持。
- 2026-11-22 事實頁也套用時間軸 `手動修正.md` 裡人工改過的事件標題。
- 2026-11-19 沒有 `timeline/facts.json` 的新資料資料夾裡，工具把它當成空的（`lint_text`、`addev`、`report_edit`、`rewrite_facts`、`judicial_a`）。

### 移除

- 2026-11-19 特定收藏工具專用的輸入（筆記 App、特定 App 的 CSV、筆記軟體的摘要與標籤：`notes_reader`、`csv_source`、`enrich`）移出 kit，也不再需要 `beautifulsoup4`；一般的匯入用 `importers`。
- 2026-11-19 kit 只用檔案，不用資料庫：舊的政治分類樹（`politics_index`）、手動分類頁（`/sort/`）、新貼文清單與連結去重（`new_posts`、`dedup`）移出 kit。

### 文件

- 2026-12-08 原則 §9.7 與 `docs/report-form.md`：附佐證要先隱藏時，佐證要能公開查證，查不到出處的先查證；當事人、代理人或公司機關的請求，先回信到留下的 email 確認身分（機構再從公開聯絡管道確認）；隱私類不等身分確認，公眾人物要求撤下自己的內容照名譽申訴；短時間內多筆相似回報先查證，不因數量隱藏。表單建議加「當事人或代理人」選項，選了才出現身分題與必填 email。
- 2026-12-08 原則 §6.4 寫明寫入時的檢查與升級為擋下的提醒；§6.0 標題、§6.3 彙整未查罪名原本寫「程式檢查：擋下」，改為實際的提醒。
- 2026-12-05 `docs/kb.md` 與 README 的知識庫版面示意圖（`docs/images/kb-preview.png`）。
- 2026-12-01 `CONTRIBUTING.md`：怎麼回報問題、送 PR，哪些貢獻不收（爬蟲、真實案例、特定網站專屬功能）；issue 表單與 PR 範本。
- 2026-12-01 `SECURITY.md`：安全與隱私問題私下回報。
- 2026-11-19 `docs/architecture.md`：資料流、模組與擴充點的架構圖（Mermaid）。
- 2026-11-19 英文 README（`README.en.md`）、`docs/how-it-works.md`、README 的版面示意圖（`docs/images/`，用 `docs/images/render.py` 重新產生）。
- 2026-11-19 模型的工作用使用者自己的 Claude 訂閱方案（不按用量計費）；`pipeline.md` 列出每一步的大約用量。
- 2026-11-03 `docs/pipeline.md`、`input-format.md`、`data-layout.md`、`modes.md`、`report-form.md`。

### 開發

- 2026-12-08 CI 檢查 PR 說明照 `.github/pull_request_template.md` 寫（兩個段落與 6 項檢查清單），以及改了 `twmemokit/` 或 `skills/` 時要有 `CHANGELOG.md`（真的沒有要記的加 `no-changelog` 標籤）；改說明或標籤也會重跑。
- 2026-12-07 commit 標題的規則集中在 `scripts/commit_subject.sh`，本機 commit-msg hook 與 CI 用同一條（範圍不能有逗號）。
- 2026-12-04 commit 訊息用 Conventional Commits，本機 commit-msg hook 與 CI 都檢查（`CLAUDE.md`）。
- 2026-12-02 ruff（只開會出錯的規則）與 pre-commit（ruff、不 commit 使用者資料、金鑰、大檔案），CI 也跑。
- 2026-12-02 Claude Code 的 PR 審查與助理 workflow；Dependabot 與 fork 的 PR 不跑審查。
- 2026-12-01 每個 PR 自動跑測試（`.github/workflows/test.yml`）、Dependabot 每月檢查套件更新。
