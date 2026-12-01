# 錯誤回報表單

公開版的每張卡片可以有一個「回報錯誤」連結，讓讀者告訴你哪裡寫錯了。kit 不提供表單服務；用你自己的表單（Google 表單、Tally 等），把網址填進設定。

```yaml
# config.yaml
site:
  report_form_url: "https://…"      # 空白就不顯示「回報錯誤」
  third_party: ["https://…"]         # 表單若嵌在頁面裡，表單服務的網域要加在這裡（內容安全政策）
```

建議表單的欄位：

- 哪一則事實：連結會在網址後面帶上 `id`（事實的 key）、`text`（事實文字）、`url`（頁面網址）、`ver`，表單用同名的隱藏欄位接收；
- 哪裡有問題：事實錯誤、來源有誤、隱私（一般人身分、未成年、被害人…）、其他；
- 正確的資料與來源連結；
- 聯絡方式（選填）。

收到回報之後：

- **隱私類**：先隱藏再查證（`uv run python -m twmemokit.tools.takedown KEY --category identity --source report --note "一般人姓名"`；類別有 identity、minor、suicide、health、victim、accused、poll、reputation、dispute、other），改好再移出隱藏清單。做法見原則 §9.7 與 skill `memo-hide`。
- **事實有誤、附上佐證**：佐證初步看來可信、內容確有合理疑慮時，先隱藏（`--category dispute`），重新查證後再發布或更正（原則 §9.7）。
- **其他錯誤**：查證後用修改工具改報告與事實；改判會寫進公開版的「更正紀錄」。
- 回報的內容可能含個資，不要貼到公開的地方。
