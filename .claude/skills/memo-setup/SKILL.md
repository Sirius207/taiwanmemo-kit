---
name: memo-setup
description: First-time setup of a Taiwan Memo Kit data folder — config.yaml, people.yaml, optional keys, and (optionally) the user's own regions and sub-topics. Use when the user says "開始", "設定", "第一次用", "set up", "初始化", or when a command fails because there is no config.yaml.
---

# 第一次設定

## 前置檢查
- `uv sync` 跑過了嗎？沒有就先跑。
- 資料要放哪：預設是 kit 資料夾裡的 `my-memo/`（已在 `.gitignore`）。使用者想放在別處就用那個資料夾，之後的指令設 `TWMEMOKIT_ROOT=<資料夾>` 或在那裡執行。
- 那個資料夾已經有 `config.yaml` 就不要覆蓋，改問使用者要改哪裡。

## 步驟
1. 複製範例：`examples/config.example.yaml` → `<資料夾>/config.yaml`，`examples/people.example.yaml` → `<資料夾>/people.yaml`（範例名冊是虛構的，使用者可以清空後自己建）。
2. 問使用者並填進 `config.yaml` 的 `site:`：網站名稱（`title`）、要不要公開（之後要公開才需要 `url`、`contact`、`report_form_url`）。不知道的留空。
3. 說明兩種模型模式：
   - **Claude Code 模式**（預設，`--llm claude-code`）：題目寫進 `llm_tasks/`，在這個對話裡回答，用使用者自己的 Claude 訂閱方案的額度，不另外按用量計費；資料量大時額度用得多，建議分批。
   - **API 模式**：要 `ANTHROPIC_API_KEY`，會花錢，每次先估價。
   - 交叉檢查（Gemini／GPT）與 API 模式都是選用的。要的話複製 `examples/env.example` 成 `<資料夾>/.env`，**請使用者自己貼 key**；你不要讀出或印出 `.env`。
4. 主題：預設的地區與子分類在 `twmemokit/profiles/taiwan_politics/taxonomy.yaml`。使用者想追不同的主題時：
   - 等貼文匯入後，抽樣 100–200 則，草擬一份 `taxonomy.yaml`（只寫要加或改的部分），放在 `<資料夾>/profile/`，並在 `config.yaml` 加 `profile_overrides: profile`；
   - 把草稿給使用者看，**等他確認才套用**，不要直接改 kit 的 profile。
5. 下一步：匯入貼文（skill `memo-import`）。

## 護欄
- 不 commit 使用者的資料，不把 `.env` 的內容貼到任何地方。
- 不替使用者決定公開或花錢。

## 完成時回報
資料夾位置、填了哪些設定、哪些留空、用哪種模型模式、下一步。
