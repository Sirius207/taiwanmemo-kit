---
name: memo-roster
description: Build or update people.yaml (who is who: party and role over time) from the names in the reports — new names come in as drafts for the user to confirm. Use when the user says "建名冊", "更新人物", "roster", "黨籍職稱", or titles_check reports people missing from people.yaml.
---

# 名冊（people.yaml）

## 步驟
1. 把報告裡新出現的人名加成草稿：`uv run python -m twmemokit.people roster`（新的條目標 `needs_review`）。
2. 逐筆補資料：
   - **只收公眾人物與機構**（民選公職、官員、政黨、媒體、公司…）；一般人不進名冊（原則 §9.1）。
   - 黨籍、職稱、期間**只依查得到的來源填**，附 `source`；不憑記憶。
   - 機構寫 `kind: 機構`，人寫 `kind: 人物`；同名不同人拆成兩筆。
   - 範例格式見 `examples/people.example.yaml`。
3. 檢查事實裡的「黨＋職稱＋人名」跟名冊對不對：`uv run python -m twmemokit.tools.titles_check`（`--missing` 列出不在名冊裡的人）。

## 護欄
- 不把查不到來源的黨籍或職稱寫進去；拿不準的留 `needs_review`。

## 完成時回報
新增草稿幾筆、補完幾筆、還有幾筆 `needs_review` 要使用者確認、`titles_check` 的結果。
