# 知識庫（kb）

把已查核的事實（`facts.json`）或收藏的貼文（`posts.jsonl`）整理成一本 GitBook 風格的書：一個條目寫一件事，各條目互相連結，每句話附出處。

書放在資料資料夾的 `kb/<書名>/`，**不要 commit**（`.gitignore` 與 pre-commit 的 `no-user-data` 會擋）。`build` 寫出的 `index.html` 是個人版，給自己看、不要上傳；要給別人看用公開版（見下）。

## 先選引用方式

建書（`init`）時決定，寫在 `book.json` 的 `cite`：

| `--cite` | 條目可以引用 | 適合 | 另外會有 |
|---|---|---|---|
| `facts` | 只有已查核的事實（`facts.json`） | 公共事務、政治、地方時政：原則上用這個 | 「待查線索」：還沒查核的時間軸事件，列出來但**不能引用**；條目引用到線索時 `build` 會失敗 |
| `posts` | 貼文本身 | 生活、興趣、個人經驗（裝潢、育兒） | 每一頁標示「這是貼文的說法，不是查核過的事實」 |

幾個事實很少的縣市可以合成一本：`--region` 給好幾次（例如 `kb init 其他縣市 --title 其他縣市 --region 新北 --region 南投 …`），分類就是這些縣市，每則事實會標出「縣市／子分類」給模型看。

沒指定時：`--region` 預設 `facts`，`--category` 預設 `posts`；指令會印出選了哪一種。地區也可以選 `--cite posts`（引用該地區時間軸上的全部貼文），但公共事務的書不建議：貼文是被查的說法，不是證據。

## 指令

```bash
uv run python -m twmemokit.kb init 台北 --region 台北          # cite=facts：台北的事實；分類＝台北的子分類；待查線索
uv run python -m twmemokit.kb init 房屋 --category 租房-裝潢   # cite=posts：posts.jsonl 裡這個分類的貼文
uv run python -m twmemokit.kb sources 台北                     # 重新讀來源與線索；新來源出現在「待整理」，條目不動
uv run python -m twmemokit.kb update 台北 --llm claude-code    # 模型步驟：待整理的來源分到條目、一頁一頁改寫（見下）
uv run python -m twmemokit.kb build 台北                       # 檢查引用與連結，寫出 kb/台北/index.html
```

### update：模型步驟

1. 第一輪（`kb-assign`）：待整理的來源每 20 則一題，連同條目清單，請模型回答每則放進哪個條目、要不要開新條目、哪些略過。一次只出一題：答完再跑，下一題的條目清單才看得到上一題新開的條目。答案存在 `plan.json`，之後重跑不會重問。
2. 第二輪（`kb-write`）：全部分配完才開始。每個要更新的條目一題：現在的條目、新來源全文、寫作規則（完整原則讀 profile 的 `principles.md`）、可以連到的條目（含這一輪要新寫的）；模型回整頁。
3. 寫入前檢查：有 frontmatter、原本的出處都還在、新來源都有引用、沒引用不存在的來源或待查線索。不通過就不寫，印出原因，改好答案再跑一次。
4. 舊版存 `.history/`，每次修改記在 `updates.jsonl`；略過的來源記在 `skipped.json`，離開待整理，列在待整理頁的「略過」。

Claude Code 模式（`--llm claude-code`）用自己的 Claude 訂閱方案；指令會列出這本書等著回答的題目檔，回答完再跑同一個指令（分配每 20 則一輪，加上改寫一輪）。API 模式要 `ANTHROPIC_API_KEY`，會先印預估用量，加 `--yes` 才會花錢。一輪的題目全部回答完再重跑：先寫入的條目會改變後面題目的內容。

`build` 在引用了不存在的來源、或引用了待查線索時回傳 1。

網站有擴充（`extensions:`，例如貼文來自自己的資料庫）時，在資料資料夾裡執行，擴充才載入得到。

## 書的資料夾

| 檔案 | 內容 |
|---|---|
| `book.json` | 書名、`cite`（`facts` 或 `posts`）、來源（`facts`、`posts`、`timeline_posts`）、`leads`（只有 `facts`）、指南順序、分類順序 |
| `sources.json` | 可以引用的來源：`label`（引用標籤上的字）、`date`、`url`、`title`（滑過顯示）、`no_text` |
| `leads.json` | 只有 `cite=facts`：還沒查核的事件（待查線索），不能引用 |
| `plan.json`、`skipped.json` | `update` 的分配結果與略過的來源 |
| `.history/`、`updates.jsonl` | `update` 改寫前的舊版與修改紀錄 |
| `guides/<slug>.md` | 指南：照閱讀順序串起條目，`home` 是首頁 |
| `concepts/<slug>.md` | 條目：一頁一件事，新來源進來時只更新相關條目 |
| `index.html`、`data.js`、`kb.js`、`marked.min.js` | `build` 產生；頁面不用 CDN、沒有內嵌 script，在嚴格的 CSP 下也能開，離線也能看 |

## 條目怎麼寫

```markdown
---
title: 站前天橋拆除
category: 交通與建設
summary: 一句話：這頁的結論。
updated: 2026-12-05
---
## 經過

某市 2026-03 拆除站前天橋〔ex-bridge-removal〕。見 [[ex-station-plaza]]。

## 各家說法

| 誰 | 說法 |
|---|---|
| 議員甲 | 拆除經費 1,000 萬元偏高〔ex-bridge-cost〕 |
| 市府 | 依法編列〔ex-bridge-cost〕 |

> **時效**：完工日期以 2026-04 市府說法為準〔ex-bridge-cost〕。
```

- `〔來源ID〕` 或 `〔ID1,ID2〕`：引用。事實用事實的 key，貼文用貼文 ID。
- `[[slug]]` 或 `[[slug|文字]]`：連到其他條目（Obsidian 也認得）。連到不存在的條目會列在「待寫條目」。
- `## 各家說法`：不同來源說法不同時用；會列進「說法不一致」。寫法照 profile 的原則：不同立場用同一把尺，說法標明是誰說的。
- `> **時效**：…`：之後可能改變的資訊；會列進「有時效的資訊」。

## 公開版

只給 `cite=facts` 的書。哪些事實能公開由事實帳本決定：用 `facts_export --mode public` 寫出的 `data/facts.json`，不在裡面的事實就是公開版隱藏的。

```bash
uv run python -m twmemokit.kb build 台北 --mode public --facts exports/my-memo-public/data/facts.json --check   # 只檢查，不寫檔
uv run python -m twmemokit.kb build 台北 --mode public --facts exports/my-memo-public/data/facts.json \
    --out exports/my-memo-public/kb/台北 --facts-url ../../ --shelf-url ../                                   # 先問再寫
```

- 條目引用到公開版隱藏的事實就停下來：改寫那頁，或把它列進 `book.json` 的 `public_exclude`（連到它的地方只留連結文字，不露出條目名稱）。
- 條目文字套用公開版的遮蔽（`public-redact.txt`）；事實要點上標為一般人的姓名改成〇〇〇；個人帳號改成「作者」；不留 Threads 連結。
- 引用連到事實帳本上的那則事實（`<facts-url>#f=<公開代號>`），不連內部的 key。頁首有「事實帳本」連結；有 `--shelf-url`（列出所有書的頁面）時另有「所有知識庫」連結。
- 不放待整理、待查線索、待寫條目、內容未存、最近更新。
- 條目跑和事實帳本一樣的隱私檢查（`privacy_lint`，例外清單也一樣）；有問題就停下來。
- 輸出前會先問；確定要輸出才加 `--yes`。

## 自動產生的頁面

每個分類一頁索引，加上：待整理（沒被引用的來源）、待查線索（`cite=facts`）、待寫條目、說法不一致、有時效的資訊、內容未存（沒有文字的來源）、最近更新、所有來源。
