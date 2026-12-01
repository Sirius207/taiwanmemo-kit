---
name: memo-hide
description: Take a fact off the public version (hide list + log), fix the underlying text, and feed the rule back so it does not happen again. Use when the user says "這則不要放", "拿掉這則", "隱藏", "下架", "有人回報個資", "takedown", or when the public export stopped on a privacy hit.
---

# 從公開版拿掉一則事實

規則：原則 §9（隱私）與 §9.7（申訴與下架）。

## 步驟
1. 確認是哪一則（事實的 key），把事實文字給使用者看。
2. 分類：
   - **隱私**（一般人身分、未成年、自殺或死亡細節、健康、性犯罪被害人、未定讞被告、選前民調）：**先隱藏再查證**。
   - **名譽申訴**（對公司、機構、公眾人物的判定或說明）：**先查證再處理**；確認寄件者是真的、附件說的是不是真的；不因為來信就下架。
3. 隱藏並記錄：
   ```bash
   uv run python -m twmemokit.tools.takedown KEY --category identity --source report --note "一般人姓名"
   ```
   類別：identity、minor、suicide、health、victim、accused、poll、reputation、dispute（事實有疑慮，查證中）、other；`--source`：report、review、lint、self、complaint。查過但不處理：`--declined KEY`。`--note` 只寫是哪一類細節，不寫細節本身。
4. 改寫原文：用修改工具拿掉有問題的部分（一個姓名、一段說明），其餘查證內容保留。改好後 `--fixed KEY` 並視情況移出隱藏清單。
5. 回饋：`privacy_lint` 沒抓到的寫法，告訴使用者，建議補進檢查規則（`twmemokit/facts_lint.py` 的 `PRIVACY_RULES`）與原則。
6. 重新輸出公開版（`memo-export`；會再問一次）。部署由使用者自己做。

## 完成時回報
哪一則、類別、做了什麼（隱藏／改寫／不處理與理由）、還要使用者做什麼（重新部署）。
