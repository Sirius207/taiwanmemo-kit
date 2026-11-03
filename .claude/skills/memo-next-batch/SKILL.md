---
name: memo-next-batch
description: Carry newly imported posts through classification and the region timelines, then list the events waiting to be fact-checked — without checking them. Use when the user says "跑下一批", "處理新貼文", "next batch", "更新", after an import.
---

# 處理新匯入的貼文

## 步驟
1. 分類：`uv run python -m twmemokit.classify --llm claude-code`，題目照 `memo-llm-tasks` 回答，跑到沒有題目。
2. 時間軸：`uv run python -m twmemokit.timeline_build --llm claude-code`，同樣回答到沒有題目。
3. 列出待查核的事件，各地區分別看：
   ```bash
   uv run python -m twmemokit.factcheck_cli pending --view 台灣/中央
   uv run python -m twmemokit.factcheck_cli pending --view 台灣/地方/<縣市>
   ```
   （地區清單見 `twmemokit/profiles/taiwan_politics/taxonomy.yaml`；兩岸、中國、國際的 view 就是名稱本身。）
4. **不要自動開始查核**：把待查的事件（地區、標題、貼文數）列給使用者，問要查哪些，再用 `memo-factcheck`。

## 完成時回報
新分類幾則（其中與公共事務無關幾則）、時間軸新增或更新幾個事件、各地區待查核幾個事件。
