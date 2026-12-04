# 參與貢獻

中文 | [English](#english)

謝謝你願意幫忙。Taiwan Memo Kit 還在早期，回報問題、改文件、補測試、加匯入器都很歡迎。

## 先看這裡

- 專案在做什麼、怎麼跑：[`README.md`](README.md)
- 架構與擴充點：[`docs/architecture.md`](docs/architecture.md)
- 一則貼文怎麼變成一則事實：[`docs/how-it-works.md`](docs/how-it-works.md)
- 查核與寫作的規則：[`twmemokit/profiles/taiwan_politics/principles.md`](twmemokit/profiles/taiwan_politics/principles.md)

討論可以到 g0v Slack 的 `#taiwanmemo-台灣備忘錄`，或開 GitHub Issue。

## 可以怎麼幫忙

| 類型 | 例子 |
|---|---|
| 回報問題 | 指令出錯、文件寫錯或看不懂、範例跑不完 |
| 文件 | 讓安裝、流程說明更清楚；英文文件 |
| 匯入器 | 支援更多收藏工具的匯出格式（`twmemokit/importers.py`） |
| Profile | 其他主題的分類、來源分級、用字（`twmemokit/profiles/`） |
| 測試 | 補沒測到的情況（`tests/`） |
| 查核原則 | 規則哪裡不清楚、哪裡對不同立場不一致；請先開 Issue 討論 |

## 不收的東西

- **爬蟲**：由於各社群平台的使用政策禁止未經授權的自動抓取，kit 本身不包含爬蟲，不抓 Threads、Facebook、Instagram 等平台的內容，也不收這類程式。貼文由使用者自己匯出、匯入。
- **真實案例**：程式、註解、測試、範例和文件只用虛構的人名、帳號、事件、案號與數字。真實的貼文、報告、事實和人名都不要放進來。
- **特定網站專屬的功能**：只有某個網站會用到的頁面或功能，請用擴充點（`twmemokit/ext.py`、`site.static_overrides`），不要寫死在 kit 裡。判斷方式：另一個使用者用 kit 整理自己的備忘錄，會不會需要這個改動？

## 回報問題

開 [GitHub Issue](https://github.com/Sirius207/taiwanmemo-kit/issues/new/choose)，選「回報問題」或「建議與討論」，照表單填。**不要貼** `.env`、API key、自己的貼文、報告或事實；要重現問題，可以用 `examples/` 的虛構資料；問題只在你自己的資料上出現的話，貼錯誤訊息和資料的欄位結構就好（內文換成「xxx」），需要看實際資料時再寫信到 contact@taiwanmemo.tw 私下提供。

安全漏洞，或 repo 裡出現不該公開的資訊（金鑰、真實人名、個資），請照 [`SECURITY.md`](SECURITY.md) 私下回報，不要開公開的 Issue。

`taiwanmemo.tw` 網站上的內容有錯，請用網站每則事實旁的「回報這則事實的錯誤」，不要開在這個 repo。

## 開發環境

需要 Python 3.13 與 [uv](https://docs.astral.sh/uv/)。

```bash
git clone https://github.com/Sirius207/taiwanmemo-kit.git
cd taiwanmemo-kit
uv sync          # 含 dev 依賴（pytest、ruff、pre-commit）
uv run pre-commit install   # 每次 commit 前自動檢查檔案與 commit 訊息
uv run pytest -q
```

commit 前的檢查（`.pre-commit-config.yaml`）：ruff（只查會出錯的寫法，不管排版）、不 commit 使用者資料（`posts.jsonl`、`timeline/`、`.env` 等）、金鑰、大檔案、YAML／JSON 格式。CI 也會跑同一套。

## 送 Pull Request 前

送出 PR 時會帶出檢查清單（`.github/pull_request_template.md`），重點如下：

- **一個 PR 做一件事**，說明改了什麼、為什麼。
- **Commit 與 PR 標題用 [Conventional Commits](https://www.conventionalcommits.org/)**：`feat: …`、`fix(export): …`、`docs: …`，類型與例子見 [`CLAUDE.md`](CLAUDE.md)「Commit 訊息」。本機的 commit-msg hook 與 CI 都會檢查 commit 與 PR 標題。
- **跑測試**：`uv run pytest -q` 要全過。改了行為就補測試。
- **測試與範例只用虛構資料**：人名、帳號、事件、案號、日期都編造，連結用 `example.com` 這類示範網域。
- **抓網頁經 `twmemokit/polite.py`**：先看 robots.txt，同一個網站一次一個請求、至少間隔 3 秒，用誠實的 User-Agent；被擋（403、429）就停，不繞過 CAPTCHA 或 Cloudflare 驗證。
- **改了使用方式就更新文件**：`README.md`、`docs/` 對應的檔案，以及 `CHANGELOG.md`。
- **改查核原則**：說明要解決什麼問題，並用虛構例子示範；原則要對所有立場適用同一把尺。
- 用 AI 協助寫程式沒關係，但送出前請自己讀過、跑過。

## 授權

送出的貢獻依專案現有的授權釋出：

- 程式：MIT（[`LICENSE`](LICENSE)）
- 文件與查核原則（`docs/`、`twmemokit/profiles/*/principles.md`）：CC BY-SA 4.0（[`docs/LICENSE`](docs/LICENSE)）

## 行為準則

請遵守 [g0v 社群守則](https://g0v.tw/coc/)。討論事實時談來源與證據，不攻擊人，也不在 Issue 或 PR 裡點名一般人。

---

## English

Thanks for helping. Taiwan Memo Kit is at an early stage; bug reports, docs, tests and new importers are all welcome.

- **Read first**: [`README.en.md`](README.en.md), [`docs/architecture.md`](docs/architecture.md), and the fact-check principles in `twmemokit/profiles/taiwan_politics/principles.md` (in Chinese).
- **Not accepted**: scrapers for social platforms (Threads, Facebook, Instagram…), which their terms of use forbid, so the kit ships none; real cases, names or posts anywhere in code, tests, examples or docs (use invented ones); site-specific features (use the extension points in `twmemokit/ext.py` and `site.static_overrides`).
- **Issues**: use the issue forms (bug report, idea). Never paste your `.env`, API keys, or your own posts, reports or facts; reproduce with `examples/`, or paste the error and the field structure with the text replaced by "xxx"; email contact@taiwanmemo.tw if the real data is needed.
- **Security or privacy problems** in the repository: report privately as described in [`SECURITY.md`](SECURITY.md).
- **Pull requests**: one change per PR; titles and commits follow [Conventional Commits](https://www.conventionalcommits.org/) (`feat: …`, `fix(export): …`); run `uv run pre-commit install` once; `uv run pytest -q` must pass; add tests for changed behaviour; fetch web pages only through `twmemokit/polite.py`; update `README`, `docs/` and `CHANGELOG.md` when usage changes.
- **License**: code under MIT, documentation and principles under CC BY-SA 4.0, as the project already is.
- **Conduct**: follow the [g0v Code of Conduct](https://g0v.tw/coc/en).
