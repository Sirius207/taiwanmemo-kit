---
name: memo-llm-tasks
description: Answer the Claude Code tasks waiting in llm_tasks/ (classification, timeline grouping) and re-run the command so the answers are applied — the no-API way to run the kit's model steps. Use when the user says "跑分類", "更新時間軸", "回答任務", "answer the tasks", or a command printed "Claude Code task(s) waiting in llm_tasks/".
---

# 回答 llm_tasks

## 怎麼運作
`--llm claude-code` 的指令不呼叫 API：每個題目寫成 `llm_tasks/<id>.prompt.md`，指令停下來。你把答案寫進同一個 id 的 `<id>.response.md`，再跑一次同一個指令，它就讀到答案往下走（可能又產生新的題目，重複到沒有為止）。

## 步驟
1. 跑指令（使用者要的那一步）：
   ```bash
   uv run python -m twmemokit.classify --llm claude-code
   uv run python -m twmemokit.timeline_build --llm claude-code
   ```
2. 列出還沒有答案的題目：`ls llm_tasks/*.prompt.md`，對照有沒有同名的 `.response.md`。
3. 每一題：讀 `.prompt.md`，**照題目要求的格式**回答（通常是 JSON），寫進 `<id>.response.md`。
   - 只依題目給的貼文內容回答；不確定的照實寫，不要編。
   - 用語照題目裡的規定（例如一律寫「中配」）。
4. 再跑一次同一個指令。重複 2–4，直到指令不再說有題目在等。
5. 題目很多時，每回答 10–20 題就跑一次指令，讓進度存下來。

## 護欄
- 不要改 `.prompt.md`，不要刪別人的答案。
- 答案格式錯時指令會報錯：照錯誤訊息改那一題的答案。

## 完成時回報
回答了幾題、指令的結果（分類了幾則、時間軸新增幾個事件），有沒有拿不準的。
