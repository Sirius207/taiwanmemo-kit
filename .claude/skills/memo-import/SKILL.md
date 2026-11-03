---
name: memo-import
description: Import the user's saved posts into posts.jsonl with the right importer (jsonl, csv, links) and report what came in. Use when the user says "匯入", "加這些貼文", "這是我的 CSV", "import", gives a file of posts or a list of links, or pastes post text.
---

# 匯入貼文

格式與規則：`docs/input-format.md`。

## 前置檢查
- 有 `config.yaml` 嗎？沒有先跑 `memo-setup`。
- 看一下檔案的前幾行，判斷格式：
  - 每行一個 JSON、有 `url`／`author`／`text`／`created_at` → `jsonl`
  - CSV → `csv`，先列出欄名，和使用者確認哪一欄對應 `url`、`text`、`created_at`、`author`
  - 只有網址 → `links`

## 步驟
1. 執行：
   ```bash
   uv run python -m twmemokit.importers jsonl <檔案>
   uv run python -m twmemokit.importers csv <檔案> --map url=<欄> text=<欄> created_at=<欄> author=<欄>
   uv run python -m twmemokit.importers links <檔案>
   ```
2. 被擋下的行：照訊息說缺什麼，請使用者補，不要自己編內容或日期。
3. 使用者直接貼內文時：寫成 jsonl 的一行（`url`、`author`、`text`、`created_at`、`source` 照實填）存成暫存檔再匯入。

## 只有網址、沒有內文
**不要用 WebFetch 或瀏覽器去抓 Threads、Facebook、Instagram 的頁面**，也不要用其他工具繞過。告訴使用者兩條路：自己貼上內文，或用含內文的匯出檔。新聞網址可以匯入（`source: news`），但它是被查的說法，不是證據。

## 完成時回報
新增幾則、補上內文幾則、已經有的幾則、缺內文（待補）幾則；下一步：分類（`memo-llm-tasks` 或 `memo-next-batch`）。
