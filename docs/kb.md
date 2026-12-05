# 知識庫（kb）

把已查核的事實（`facts.json`）或收藏的貼文（`posts.jsonl`）整理成一本 GitBook 風格的書：一個條目寫一件事，各條目互相連結，每句話附出處。

書放在資料資料夾的 `kb/<書名>/`，**不要 commit**（`.gitignore` 與 pre-commit 的 `no-user-data` 會擋）。目前只有個人版：輸出的 `index.html` 給自己看，不要上傳。

## 指令

```bash
uv run python -m twmemokit.kb init 台北 --region 台北          # 來源：facts.json 裡標為台北的事實；分類＝台北的子分類
uv run python -m twmemokit.kb init 房屋 --category 租房-裝潢   # 來源：posts.jsonl 裡這個分類的貼文
uv run python -m twmemokit.kb sources 台北                     # 重新讀來源；新來源出現在「待整理」，條目不動
uv run python -m twmemokit.kb build 台北                       # 檢查引用與連結，寫出 kb/台北/index.html
```

`build` 在引用了不存在的來源時回傳 1。

## 書的資料夾

| 檔案 | 內容 |
|---|---|
| `book.json` | 書名、來源（`{"kind": "facts", "region": …}` 或 `{"kind": "posts", "category": …}`）、指南順序、分類順序 |
| `sources.json` | 可以引用的來源：`label`（引用標籤上的字）、`date`、`url`、`title`（滑過顯示）、`no_text` |
| `guides/<slug>.md` | 指南：照閱讀順序串起條目，`home` 是首頁 |
| `concepts/<slug>.md` | 條目：一頁一件事，新來源進來時只更新相關條目 |
| `index.html` | `build` 產生 |

## 條目怎麼寫

```markdown
---
title: 行人遮陽傘
category: 交通與建設
summary: 一句話：這頁的結論。
updated: 2026-12-05
---
## 錢

信義區 8 支合計約 5,957 萬元〔taipei-sunshade-umbrellas〕。見 [[robot-dog-inspection]]。

## 各家說法

| 誰 | 說法 |
|---|---|

> **時效**：啟用時程以 2026-12 新工處說法為準〔taipei-sunshade-missing-page〕。
```

- `〔來源ID〕` 或 `〔ID1,ID2〕`：引用。事實用事實的 key，貼文用貼文 ID。
- `[[slug]]` 或 `[[slug|文字]]`：連到其他條目（Obsidian 也認得）。連到不存在的條目會列在「待寫條目」。
- `## 各家說法`：不同來源說法不同時用；會列進「說法不一致」。寫法照 profile 的原則：不同立場用同一把尺，說法標明是誰說的。
- `> **時效**：…`：之後可能改變的資訊；會列進「有時效的資訊」。

## 自動產生的頁面

每個分類一頁索引，加上：待整理（沒被引用的來源）、待寫條目、說法不一致、有時效的資訊、內容未存（沒有文字的來源）、最近更新、所有來源。
