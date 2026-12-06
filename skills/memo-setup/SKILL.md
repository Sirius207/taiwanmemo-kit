---
name: memo-setup
description: First-time setup of a Taiwan Memo Kit data folder — config.yaml, people.yaml, optional keys, and (optionally) the user's own regions and sub-topics. Use when the user says "開始", "設定", "第一次用", "set up", "初始化", or when a command fails because there is no config.yaml.
---

# 第一次設定

## 前置檢查
- 其他 skill 的指令都是 `twmemo …`。先跑 `twmemo version`：
  - 印出版本：已安裝。用 plugin 時再比對 `${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json` 的 `version`：相同就繼續；不同（plugin 更新過）就照下面重裝。
  - 找不到指令：需要 Python 3.13 與 [uv](https://docs.astral.sh/uv/)（沒有 `uv` 就請使用者照官網裝，不要替他裝）。再安裝 `twmemo`：
    - 用 Claude Code plugin 安裝的：`uv tool install --force "taiwanmemo-kit[web] @ ${CLAUDE_PLUGIN_ROOT}"`（這行在 plugin 裡會換成 plugin 的資料夾；plugin 更新後再跑一次）。
    - 在 kit 的 clone 裡：`uv tool install --force --editable "taiwanmemo-kit[web] @ $(pwd)"`。
  - 裝好後還是找不到 `twmemo`：跑 `uv tool update-shell`，請使用者開新的終端機或重開 Claude Code。
- 資料要放哪：預設是目前的資料夾；在 kit 的 clone 裡就用 `my-memo/`（已在 `.gitignore`）。使用者想放在別處就用那個資料夾，之後的指令設 `TWMEMOKIT_ROOT=<資料夾>` 或在那裡執行。
- 那個資料夾已經有 `config.yaml` 就不要覆蓋，改問使用者要改哪裡。

## 步驟
0. 資料夾裡沒有 `CLAUDE.md` 時，複製 `$(twmemo examples)/CLAUDE.example.md` → `<資料夾>/CLAUDE.md`：之後在這個資料夾開 Claude Code，都會先讀到資料、隱私、查核、輸出的規則。已經有就不要覆蓋，告訴使用者可以把範例的內容加進去。
1. 複製範例：`$(twmemo examples)/config.example.yaml` → `<資料夾>/config.yaml`，`$(twmemo examples)/people.example.yaml` → `<資料夾>/people.yaml`（範例名冊是虛構的，使用者可以清空後自己建）。
2. 問使用者並填進 `config.yaml` 的 `site:`：網站名稱（`title`）、要不要公開（之後要公開才需要 `url`、`contact`、`report_form_url`）。不知道的留空。
3. 說明兩種模型模式：
   - **Claude Code 模式**（預設，`--llm claude-code`）：題目寫進 `llm_tasks/`，在這個對話裡回答，用使用者自己的 Claude 訂閱方案的額度，不另外按用量計費；資料量大時額度用得多，建議分批。
   - **API 模式**：要 `ANTHROPIC_API_KEY`，會花錢，每次先估價。
   - 交叉檢查（Gemini／GPT）與 API 模式都是選用的。要的話複製 `$(twmemo examples)/env.example` 成 `<資料夾>/.env`，**請使用者自己貼 key**；你不要讀出或印出 `.env`。
4. 主題：預設的地區與子分類在 `$(twmemo where)/profiles/taiwan_politics/taxonomy.yaml`。使用者想追不同的主題時：
   - 等貼文匯入後，抽樣 100–200 則，草擬一份 `taxonomy.yaml`（只寫要加或改的部分），放在 `<資料夾>/profile/`，並在 `config.yaml` 加 `profile_overrides: profile`；
   - 把草稿給使用者看，**等他確認才套用**，不要直接改 kit 的 profile。
5. 下一步：匯入貼文（skill `memo-import`）。

## 護欄
- 不 commit 使用者的資料，不把 `.env` 的內容貼到任何地方。
- 不替使用者決定公開或花錢。

## 完成時回報
資料夾位置、填了哪些設定、哪些留空、用哪種模型模式、下一步。
