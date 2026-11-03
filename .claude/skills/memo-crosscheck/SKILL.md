---
name: memo-crosscheck
description: Optional second-model check (Gemini and/or GPT Batch) of every public fact against its own sources; flagged facts are re-checked here against the source text. Use when the user says "交叉檢查", "用 Gemini／GPT 再看一次", "cross-check", "second model".
---

# 交叉檢查（選用，要付費）

## 前置檢查
- 有哪些 key：只看有沒有設定，**不要印出 key**：
  `uv run python -c "from twmemokit import keys; print({k: bool(keys.get(k)) for k in ('GEMINI_API_KEY','OPENAI_API_KEY')})"`
  兩個都沒有：告訴使用者要在 `.env` 填哪個 key（`examples/env.example`），結束。
- 告訴使用者：公開版的事實文字與抓到的來源全文會送到 Google（Gemini）或 OpenAI（GPT）；同意才繼續。
- 本機頁面要開著（`uv run python -m twmemokit.web --port 5001`）：事實以公開版的寫法送出。

## 步驟
1. 抓來源全文（不需要 key；有禮貌地抓：robots.txt、每個網站一次一個請求、間隔 3 秒）：
   `uv run python -m twmemokit.tools.crosscheck prefetch`
2. 建立請求：`uv run python -m twmemokit.tools.gemini_batch build`（或 `gpt_batch build`）。
3. 送出：先跑**不加 `--yes`** 的 `submit`，它會印預估費用。把費用告訴使用者，**等同意**才加 `--yes`：
   `uv run python -m twmemokit.tools.gemini_batch submit --yes`
4. Batch 要幾小時；之後 `status`、完成後 `collect`。結果寫進報告的 `reviews`，**不改判定**。
5. 被標記為「部分不符」「來源不足」的事實：回到來源原文（快取在 `timeline/gemini/src_cache/`，必要時重查）逐項核對。確定有錯才用工具改（`rejudge`、`report_edit`、`edit_text`），修訂紀錄寫明是哪個模型指出的；誤報（來源沒抓全、模型不知道近期的事、「來源沒寫」當成錯）不改。

## 護欄
- 不讀出、不印出 `.env`；不替使用者決定花錢。
- 模型的意見不是證據；以來源原文為準，A 級來源優先。

## 完成時回報
送出幾則、預估與實際費用、各判定數量、核對後確定修改幾則、誤報幾則。
