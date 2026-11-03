---
name: memo-export
description: Export the facts page — the personal version by default; the public version only when the user asks, after relaying the confirmation text and getting a yes. Use when the user says "輸出", "產生網頁", "export", "我要公開", "分享", "公開版".
---

# 輸出網頁

兩種版本的差別：`docs/modes.md`。

## 個人版（預設）
```bash
uv run python -m twmemokit.facts_export
```
輸出在 `exports/my-memo-private/`。告訴使用者：個人版含貼文連結與作者帳號，**不要上傳**。

## 公開版（使用者明確說要公開時才做）
1. 先跑 `memo-check`；`lint_text` 不是零就先修。
2. 跑一次**不加 `--yes`** 的指令，讓它產生 `exports/check-list.md` 並印出確認說明：
   `uv run python -m twmemokit.facts_export --mode public`
   （沒有終端機時它會停在「加 --yes 再跑」，這是正常的。）
3. 把確認說明**原文轉述給使用者**：會輸出幾則、敏感度 5／4 分各幾則、`check-list.md` 先看哪些、可以先跑 `memo-review-panel`、AI 可能有錯而發布的責任在發布者。
4. **等使用者明確同意**，才加 `--yes` 再跑一次。
5. 隱私或連結檢查不過時，輸出會被刪掉：列出命中的地方，照 `memo-hide` 或修改工具處理後再試。不要為了通過檢查改寫事實本身而不告訴使用者。

## 護欄
- 不替使用者部署、上傳、發文。
- 不自己決定加 `--yes`；一次同意只算這一次輸出。

## 完成時回報
輸出位置、事實數、被隱藏或擋下的數量與原因；公開版另外提醒 `check-list.md` 的內容。
