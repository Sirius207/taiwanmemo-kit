---
name: memo-review-panel
description: AI mock review before going public — three reviewer roles (a Taiwanese lawyer, politicians' offices of every party, a senior fact-checker) read a batch of reports and facts, the session fixes what they find, and the loop repeats until all three accept. Not legal advice. Use when the user says "AI 模擬審查", "用律師／查核者角度看", "審查小組", "review panel", or before a first public export.
---

# AI 模擬審查（三種角色）

**先跟使用者說清楚：這是 AI 模擬的審查，不是法律意見，不能取代律師。**

## 0. 範圍
- 這一批是哪些報告與事實（例如 `exports/check-list.md` 列的敏感度 5、4 分，或剛改過的一批）。
- 紀錄放在資料資料夾的 `reviews/<主題>.md`（不是 kit 的 repo）。

## 1. 準備材料
在暫存資料夾寫一份材料（繁體中文）：每份報告的 id、總判定、摘要、每個主張（判定、說明、來源與等級）、每則貼文的判定與「貼文稱」、事實的文字。可以用：
`uv run python -m twmemokit.tools.dump_report <報告 id> --posts`
材料含貼文內容，只放暫存資料夾，不放進任何 repo。

## 2. 三個審查者（平行、只讀）
各開一個 subagent，給材料與原則（`uv run python -m twmemokit.factcheck_cli rules`），並說「**不要修改任何檔案**」，只回報真正的問題（嚴重的在前）：報告 id、原文片段、為什麼、建議改法。
- **律師**：誹謗與名譽（指控寫成事實、罪名沒寫案件階段、未定讞寫成定論）、隱私（一般人、未成年、被害人、未定讞被告）、選舉法規（選前民調、對候選人的不實內容）。
- **各黨派的政治人物辦公室**：同一把尺嗎？指控是否寫成本站的判斷？對方的回應有沒有寫？
- **資深查核編輯**：轉述是否忠於貼文、判定是否合適、來源是否支持、同一件事是否一致。
原則是最低標準；請他們依自己的專業提出原則沒涵蓋的問題。

## 3. 修正
你來改（審查者不改）：一律用 `twmemokit/tools/` 的工具。反映規則的問題，告訴使用者（之後可以補進原則或檢查程式）。三方意見不同時，寫下各方說法，**交給使用者決定**，不要自己裁定。

## 4. 重複
把修改後的內容與修改說明給同樣的三個審查者（繼續同一個 subagent），直到三方都表示可以接受。每一輪記在紀錄檔。

## 完成時回報
幾輪、每輪的問題數與類型、改了什麼、使用者要決定的事、剩下的已知風險。
