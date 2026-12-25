---
name: memo-factcheck
description: Fact-check timeline events in this Claude Code session (own web search, on the user's Claude subscription instead of per-use API billing) and save the reports. Use when the user says "查核", "查這幾個事件", "幫我查 <貼文>", "fact-check", or picks events after memo-next-batch.
---

# 查核事件

## 前置檢查
- 每個 session 先讀一次規則（原則＋報告格式），之後都照它：
  `twmemo factcheck_cli rules`
- 搜尋次數上限：這個 session 最多約 200 次搜尋；快到時停下來回報，不要繼續。

## 每個事件
1. `twmemo factcheck_cli prepare <post_id> …`：事件裡所有貼文的內文、圖片文字、圖片檔、政策庫。圖片文字很短或沒有時才打開圖片看。
2. 拆主張：**只從貼文本身拆**（內文、圖片），不拿時間軸的 AI 標題或摘要當主張；修辭與意見不判對錯（原則 §1）。
3. 查：WebSearch 約 3–8 次（繁體中文；國外的事加英文），WebFetch 讀最重要的 1–3 頁。
   - 先搜台灣事實查核中心、MyGoPen、全民查假會社有沒有查過同一件事；有的話順著它引用的一手資料自己核對（原則 §2.3）。
   - 數字型主張（人數、金額、比例）先去主管機關的統計頁或成果頁找最新數字，新聞稿常只有較舊的時間點；找不到才判無法確認，查詢紀錄寫查過哪些統計頁。
   - 先找一手資料（議事紀錄、法規、政府新聞稿、判決），再找中央社、公視等 B 級媒體。
   - 抓官方網站要有禮貌（原則 §2.4）：用 kit 的 `polite`（`twmemo python -c "from twmemokit import polite; …"` 的 `get`、`download`）；要用 WebFetch 讀官方網站的單一頁面前，先用 `polite._allowed(url)` 確認 robots.txt 允許（例如立法院議事系統 ppg.ly.gov.tw 不允許，只附連結）。同一個網站一次一個請求、間隔 3 秒；被擋就停，換別的出處，不換工具或身分再試。
   - 不要用 WebFetch 或瀏覽器打開 Threads、Facebook、Instagram、X 等社群平台的頁面；貼文內容以 `prepare` 給的為準。
   - D 級來源不當證據；查不到不等於是假的，寫「無法確認」並記下查過哪裡。
4. 照報告格式寫 JSON（另加 `post_ids`、`event_title`、`searches`、`fetches`、`images_checked`），存在暫存資料夾，再：
   `twmemo factcheck_cli save <檔案>`
   存檔前重讀一次：摘要和主張說的是同一件事（誰、哪天、數字），總判定跟著核心主張。
5. 存檔後跑 `twmemo lint_text <報告 id>`，要零。

## 護欄
- 報告存好後可以再寫「重點」（列點版，寫法見原則 §6.3）：`twmemo tools.brief apply <檔案>`。
- 不直接改已存的報告 JSON；要改用 kit 的修改工具（`twmemo <工具>`：`report_edit`、`rejudge`、`fix_wording`…）。
- 每個「找不到」都要有查詢紀錄；不可以把沒查的標成查無。
- 司法案件（起訴、判決…）：確定的判定要附判決書或檢察署新聞稿；只有媒體報導判「證據不足」（原則 §3.5）。
- 一般人不寫姓名；未成年、自殺、性犯罪被害人照原則 §9。

## 完成時回報
每約 10 個事件回報一次：查完幾個、還剩幾個、判定分布、拿不準要使用者看的。下一步：寫成事實（`memo-facts`）。
