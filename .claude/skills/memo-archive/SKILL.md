---
name: memo-archive
description: Find Internet Archive (archive.org) copies of the sources and write them into the reports as archive_url; submitting new captures only when the user has turned it on. Use when the user says "存檔來源", "archive", "備份來源連結", "wayback".
---

# 來源存檔（archive.org）

## 前置檢查
- `config.yaml` 的 `archive.submit`：預設 false，只**查**既有存檔。要送出新的存檔請求，先跟使用者說明：Save Page Now 很慢（每個網址間隔約 30 秒、會被限流），而且會把網址交給 archive.org；使用者同意後才開。

## 步驟
1. 先試一小批：
   `uv run python -m twmemokit.tools.archive_sources --sample 20 --out <資料夾>/exports/archive-sample.json`
2. 全部：
   `uv run python -m twmemokit.tools.archive_sources --all --out <資料夾>/exports/archive.json`
   可以中斷，再跑會從 `.pending.json` 接續；`--minutes 30` 限制時間。
   跑的時候隨時查進度與 archive.org 的錯誤（HTTP 500／502／503／504／520、429、逾時，各幾次與最近幾筆）：
   `uv run python -m twmemokit.tools.archive_sources --status <結果檔>`（讀 `<結果檔>.status.json`；每個 5xx 也會當下印出）。
   一直遇到 5xx 或 520 是 archive.org 那邊的問題，停下來晚點再跑，不要一直重試。
3. 寫回報告：`uv run python -m twmemokit.tools.archive_sources --apply <結果檔>`

## 護欄
- 不縮短間隔、不平行送出；被限流（429）就照工具的退避，不換身分繞過。
- 社群平台的貼文網址不送存檔。

## 完成時回報
查了幾個網址、找到既有存檔幾個、新送出幾個（若有開）、失敗幾個、寫回幾份報告。
