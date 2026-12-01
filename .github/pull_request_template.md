## 改了什麼、為什麼

<!-- What changed and why. 有對應的 Issue 請寫 Closes #123 -->

## 檢查

- [ ] `uv run pytest -q` 全過；改了行為有補測試
- [ ] 程式、測試、範例與文件只用虛構的人名、帳號、事件、案號與數字
- [ ] 沒有社群平台爬蟲；抓網頁經 `twmemokit/polite.py`
- [ ] 不是只有特定網站會用到的功能（否則用 `twmemokit/ext.py` 或 `site.static_overrides`）
- [ ] 改了用法的話，已更新 `README.md`、`docs/` 與 `CHANGELOG.md`
- [ ] 改了查核原則的話，有說明要解決的問題，並對所有立場適用同一把尺

<!-- 用 AI 協助沒關係，送出前請自己讀過、跑過。 -->
