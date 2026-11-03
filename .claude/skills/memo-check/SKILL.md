---
name: memo-check
description: Run the kit's text, privacy and title checks over reports and facts and report blocking problems separately from reminders. Use when the user says "檢查", "lint", "看有沒有問題", "check", before an export, or after editing reports.
---

# 檢查

## 步驟
1. 會擋輸出的問題（要零）：`uv run python -m twmemokit.tools.lint_text`
2. 要人看的提醒：`uv run python -m twmemokit.tools.lint_text --warn`
3. 寫法提醒（不擋）：`uv run python -m twmemokit.tools.lint_text --style`
4. 已經輸出過公開版時，隱私檢查：`uv run python -m twmemokit.tools.privacy_lint`
5. 有名冊（`people.yaml` 有內容）時，黨籍職稱：`uv run python -m twmemokit.tools.titles_check`
6. 司法主張待補官方來源：`uv run python -m twmemokit.tools.judicial_a`

## 修正
- 用 `twmemokit/tools/` 的工具改（`fix_wording`、`rewrite_sources`、`report_edit`、`rejudge`…），不要直接改 JSON。只改用字的修改不算更正；改判會寫進公開版的更正紀錄。
- 隱私問題：先從公開版拿掉（`memo-hide`），再改寫。
- 程式抓不到、但你看到的問題，照樣修，並告訴使用者。

## 完成時回報
分兩類：**會擋輸出**（每條：哪份報告、哪一句、為什麼）與**提醒**（依類別計數，列出最需要看的幾條）。
