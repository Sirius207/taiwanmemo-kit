---
name: memo-facts
description: Turn checked reports into fact statements for the facts page — one statement per real-world matter, each with its sources. Use when the user says "寫成事實", "整理事實卡", "write the facts", or after a batch of fact-checks.
---

# 從報告寫事實

規則：原則 §8（`uv run python -m twmemokit.factcheck_cli rules` 的後半）與 `twmemokit/tools/stmt.py` 開頭的說明。

## 步驟
1. 找還沒寫事實的報告（一次 20 份；判定為意見的報告不寫）：
   `uv run python -m twmemokit.tools.dumpq 0 20 事件屬實,確實說過,政策屬實,數據正確,大致屬實,部分錯誤,缺乏脈絡,錯誤,事實釐清`
2. 每一件事先查有沒有寫過：`uv run python -m twmemokit.tools.findst <關鍵詞> …`。有的話用同一個 `key`，只補這份報告自己的差異註記。
3. 寫入：
   ```bash
   uv run python -c "from twmemokit.tools.stmt import S, P, write; write({'<報告 id>': ([S(...)], [P(...)])})"
   ```
   - 一句講一件事；寫出是哪一筆預算、哪個法案、哪個人（原則 §8.3）。
   - 每句附來源；只有一般媒體（C 級）時，句子寫成「據〇〇報導，……」。
   - 每句帶 `rt=[[地區, 子分類]]`，子分類只能用固定名單（`twmemokit/topics.py`）。
   - 影響、動機、評價不寫進事實，放「各方說法」（P），寫明是誰說的。
4. 補第二個來源：`twmemokit.tools.addev`。
5. 跑 `uv run python -m twmemokit.tools.lint_text`，要零；`--warn` 的提醒逐條看。

## 護欄
- 沒有來源的不寫成事實。不替人貼標籤（「親中」「側翼」），只寫誰這樣指稱。
- 一般人不寫姓名；未定讞的一般人被告不寫姓名（原則 §9）。

## 完成時回報
寫了幾則事實（新的幾則、併入既有 key 幾則）、只有 C 級來源待補的幾則、lint 的結果。
