# 貼文怎麼進來：標準格式與匯入器

kit 不抓任何社群平台。貼文由你自己匯出、整理，再用匯入器轉成標準格式，存進資料資料夾的 `posts.jsonl`。

## 標準格式（posts.jsonl）

一行一則貼文，JSON。

| 欄位 | 必填 | 說明 |
|---|---|---|
| `url` | ✓ | 原始貼文網址；用它去重複（同一則貼文只留一筆） |
| `author` | ✓ | 發文帳號（不含 `@`） |
| `text` | ✓ | 貼文全文。沒有全文的貼文標「待補內文」，不進分類與查核 |
| `created_at` | ✓ | 發文日期（`YYYY-MM-DD` 或 ISO 時間）。查核「當時的說法」用這個日期，不用收藏日 |
| `post_id` | | 省略時從網址推出 |
| `author_name` | | 帳號的顯示名稱 |
| `category` | | 你自己的分類（例如收藏資料夾名稱），只當參考 |
| `images` | | 圖片路徑清單，相對於匯入的檔案；匯入時複製到 `attachments/<post_id>/` |
| `image_text` | | 圖片裡的文字（已經自己辨識過的話）；沒有的話，macOS 裝了 `ocr-mac` 會在匯入時辨識 |
| `source` | | 平台或來源：`threads`、`facebook`、`x`、`ptt`、`news`… 目前只用來顯示 |

範例見 `examples/posts.example.jsonl`（全部是虛構的）。

## 匯入器

都在資料資料夾裡執行（或設 `TWMEMOKIT_ROOT`）。匯入器不連網、不呼叫模型。

```bash
uv run python -m twmemokit.importers jsonl my-posts.jsonl
uv run python -m twmemokit.importers csv saved.csv --map url=連結 text=內文 created_at=日期 author=帳號
uv run python -m twmemokit.importers links urls.txt
```

- **jsonl**：已經是標準格式。缺必填欄位的那一行會被擋下，訊息寫出缺什麼。
- **csv**：用 `--map 標準欄位=CSV 欄名` 對應欄位。
- **links**：一行一個網址（`#` 開頭是註解）。只建立「待補內文」的紀錄；之後把內文補成 jsonl 的一行再匯入一次，會把內文填上。
- 同一則貼文（同一個 post id）已經在 `posts.jsonl` 裡時保留舊的；只有舊的沒有內文、新的有時才更新。

## 只有網址、沒有內文時

kit 不提供抓取社群平台的工具，Claude Code 也不會替你去抓（平台的使用條款禁止自動抓取）。兩條路：

1. 自己把內文貼給 Claude Code，請它寫成 jsonl 的一行再匯入；`source` 照實填。
2. 用平台或收藏工具的匯出功能，取得含內文的檔案，再用 `jsonl` 或 `csv` 匯入。

## 新聞網址

新聞也可以當成一則「貼文」匯入（`source: news`）。查核時，新聞是被查的說法，不是證據。
