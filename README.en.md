# Taiwan Memo Kit

[中文](README.md) | English

[![Tests](https://github.com/Sirius207/taiwanmemo-kit/actions/workflows/test.yml/badge.svg)](https://github.com/Sirius207/taiwanmemo-kit/actions/workflows/test.yml)
[![Python 3.13](https://img.shields.io/badge/python-3.13-blue.svg)](https://www.python.org/downloads/)
[![Code: MIT](https://img.shields.io/badge/code-MIT-green.svg)](LICENSE)
[![Docs: CC BY-SA 4.0](https://img.shields.io/badge/docs-CC%20BY--SA%204.0-lightgrey.svg)](docs/LICENSE)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![pre-commit](https://img.shields.io/badge/pre--commit-enabled-brightgreen?logo=pre-commit)](https://github.com/pre-commit/pre-commit)
[![Conventional Commits](https://img.shields.io/badge/Conventional%20Commits-1.0.0-yellow.svg)](https://conventionalcommits.org)

A personal tool that turns the social-media posts you save into **event timelines, fact-check reports and a ledger of facts**.

**Facts ledger**

![Layout of the facts page: facts listed by month on the left; on the right, one fact with its sources, the people involved, and how each post that cites it was rated](docs/images/facts-preview.png)

**Timeline**

![Layout of the timeline: regions on the left, events in one column per sub-topic in the middle, roundup posts on the right](docs/images/timeline-preview.png)

**Knowledge base**

![Layout of a knowledge-base book: guides, entries grouped by sub-topic and maintenance pages on the left; in the middle one entry with its summary, what happened, each side's account and the sources; below it, the entries that link here](docs/images/kb-preview.png)

<sub>Layout previews; the content is drawn as grey bars. The interface is in Traditional Chinese.</sub>

Every day there are countless posts about public affairs: what public figures said and did, what happened in each city and county. This tool turns the posts you have saved into a record that is sourced and easy to find again:

1. **Import** your saved posts (JSONL, CSV, or just links).
2. **Classify** them by region and sub-topic:
   - Regions: central government, nationwide, each city and county, cross-strait, China, international.
   - Sub-topics for Taiwan (central, nationwide, local): elections and parties; legislature and councils; government and the constitution; budget and public finance; justice and integrity; defence, foreign affairs and national security; crime and public safety; disasters and water; transport and infrastructure; environment and green space; economy and industry; energy; labour and pensions; healthcare and epidemics; food safety; social welfare; children and childcare; education; culture, media and sport; transitional justice and history; online opinion and disinformation.
   - Cross-strait: spouses from China and migration; parties and cross-strait contacts; infiltration, espionage and election interference; military threats; personal safety and transnational repression; national identity and international status; online opinion and disinformation.
   - China: human rights abuses; censorship and surveillance; political system and history; society and livelihoods.
   - International: by country or region (US, Japan, Korea, Europe, Russia–Ukraine, Middle East, other).
   - You can replace these with your own (see "Making it yours").
3. Lay them out as **event timelines** per region, merging posts about the same thing into one event.
4. **Fact-check** each event: is the post right, what are the sources, and how reliable are they.
5. Write what was checked into a **ledger of facts**: one matter per sentence, each with its sources.
6. **Export** a static website: a personal version for yourself, and a public version that passes a privacy check and is only written after you confirm.

The whole flow runs inside [Claude Code](https://claude.com/claude-code) **without any API key**: the model work — classifying, building timelines, fact-checking — happens in your Claude Code conversation and runs on your own Claude subscription's usage, with no separate per-use billing. Large batches use more of that allowance, so you can work through them in parts (rough figures: 「大概要用多少」 in `docs/pipeline.md`). With an API key you can run the same steps through the API instead (billed per use; it shows an estimate first).

> **This is a personal tool, not a fact-checking organisation.** Everything it produces is an AI draft; read every item before you publish. The fact-checking and writing rules are in `twmemokit/profiles/taiwan_politics/principles.md` (in Chinese).

> **No scraper included.** The kit does not fetch content from Threads, Facebook, Instagram or any other social platform. Get the posts yourself — with the platform's or your bookmarking tool's export, or by copying the text — save them in the format of [`examples/posts.example.jsonl`](examples/posts.example.jsonl) (fields in [`docs/input-format.md`](docs/input-format.md)) and import them.

## Install

Requires Python 3.13 and [uv](https://docs.astral.sh/uv/).

### As a Claude Code plugin (no clone)

In Claude Code:

```
/plugin marketplace add Sirius207/taiwanmemo-kit
/plugin install taiwanmemo-kit@taiwanmemo-kit
```

Then open Claude Code in an empty folder for your data and say 「開始」 (or `/taiwanmemo-kit:memo-setup`): it installs the `twmemo` command and copies the example settings and the folder's `CLAUDE.md`. Every later step is a request (import, next batch, fact-check, export); the commands are `twmemo <module> …`, e.g. `twmemo factcheck_cli pending`. After the plugin updates, run setup again so `twmemo` follows.

### From source

```bash
git clone https://github.com/Sirius207/taiwanmemo-kit.git
cd taiwanmemo-kit
uv sync
```

Optional parts:

| Extra | Install | For |
|---|---|---|
| `web` | `uv sync --extra web` | Local pages (timeline, facts ledger). Installed by `uv sync` |
| `ocr-mac` | `uv sync --extra ocr-mac` | Read text in post images with macOS Vision (macOS only) |
| `crosscheck` | `uv sync --extra crosscheck` | Have Gemini / GPT re-check facts against their sources (needs a key, costs money). Installed by `uv sync` |

## Try it with the examples

`examples/` holds 12 **invented** posts (names, accounts and events are all made up) that run through the whole flow.

### 1. Make a data folder

Your data lives in the folder that holds `config.yaml`. Here we use `my-memo/` inside the repo (already in `.gitignore`, so it is never committed):

```bash
mkdir my-memo
cp examples/config.example.yaml my-memo/config.yaml
cp examples/people.example.yaml my-memo/people.yaml
cd my-memo
```

Run the following commands inside `my-memo/`. The folder can live elsewhere too; point to it with `TWMEMOKIT_ROOT=<folder>`.

### 2. Import posts

```bash
uv run python -m twmemokit.importers jsonl ../examples/posts.example.jsonl
uv run python -m twmemokit.importers links ../examples/links.example.txt
```

Posts are stored in `posts.jsonl`. Link-only posts are marked as missing text. Importing never touches the network or a model. Format: `docs/input-format.md`; for CSV, map columns with `--map`.

### 3. Classify

```bash
uv run python -m twmemokit.classify --llm claude-code
```

`--llm claude-code` does not call the API: the prompts are written to `llm_tasks/`; ask Claude Code to "answer the tasks in llm_tasks", then run the same command again to read the answers back. Results go to `classes.jsonl`.

### 4. Build the timelines

```bash
uv run python -m twmemokit.timeline_build --llm claude-code
```

Same as above: prompts in `llm_tasks/`, answer, run again. Events are stored in `timeline/events/`.

### 5. Fact-check

Fact-checking happens in Claude Code: it finds sources with its own search and browsing tools, and saves with this tool.

```bash
uv run python -m twmemokit.factcheck_cli pending --view 台灣/地方/台北   # events not checked yet
uv run python -m twmemokit.factcheck_cli rules                         # rules and report format
uv run python -m twmemokit.factcheck_cli prepare <post id>             # the posts to check
uv run python -m twmemokit.factcheck_cli save <report.json>            # validate and save
```

In Claude Code you can simply say "fact-check the Taipei events"; it follows the rules in `CLAUDE.md`. Reports are stored in `timeline/factchecks/`.

**The example events are invented**, so this step searches as usual but mostly finds nothing and rates the claims "cannot be confirmed", with a record of what was searched — the correct result (not found is not the same as false). To see what a finished report and fact card look like, load an **invented demonstration report** (`EX02BUDGET`; the proposal, the figures and every source are made up, and the links point at example domains):

```bash
uv run python ../examples/load_demo.py
```

### 6. Local pages

```bash
uv run python -m twmemokit.web --port 5001
```

Open <http://127.0.0.1:5001/timeline/> (timeline) and <http://127.0.0.1:5001/facts/> (facts ledger).

### 7. Export

```bash
uv run python -m twmemokit.facts_export                 # personal: exports/my-memo-private/, for yourself only
uv run python -m twmemokit.facts_export --mode public   # public: exports/my-memo-public/
```

The public version leaves out post links, accounts and unverified claims. It asks you first; it stops on privacy or link-check findings, and lists the facts to read first in `exports/check-list.md`.

### 8. Knowledge base (optional)

```bash
uv run python -m twmemokit.kb init 台北 --region 台北              # cite checked facts; events not checked yet are listed as leads
uv run python -m twmemokit.kb update 台北 --llm claude-code        # put facts into entries, rewrite one page at a time; answer llm_tasks/, run again
uv run python -m twmemokit.kb build 台北                           # check sources and links, write kb/台北/index.html
```

One entry per ongoing matter, entries link each other, every sentence has its source. For personal topics, `--cite posts` cites the posts directly. See `docs/kb.md`.

## Where the data lives

| File | Contents |
|---|---|
| `config.yaml` | Site name, contact, which profile to use; example in `examples/config.example.yaml` |
| `.env` | Optional API keys; example in `examples/env.example`. Steps whose key is missing print a "not set, skipped" line |
| `posts.jsonl`, `classes.jsonl` | Imported posts and their classification |
| `timeline/` | Events, fact-check reports, facts |
| `exports/` | Exported websites |
| `kb/` | Knowledge-base books |

This is your data: `.gitignore` already excludes it — never commit it to a public repo.

## Documentation (in Chinese)

- `docs/architecture.md`: architecture diagrams — how data flows, how the code is split up, how a site adds its own parts
- `docs/how-it-works.md`: how a post becomes a fact — one invented post through every step, plus how claims are split and rated, source tiers and the checks before publishing
- `docs/pipeline.md`: the full flow (commands, inputs and outputs, which steps use a model, which need a person)
- `docs/input-format.md`: the standard post format and importers
- `docs/data-layout.md`: where each data file is, who writes it, whether you may edit it
- `docs/modes.md`: personal and public versions
- `docs/kb.md`: knowledge base (facts or posts → linked entries)
- `docs/report-form.md`: an error-report form
- `skills/`: Claude Code skills (also a plugin; see Install) (`memo-setup`, `memo-import`, `memo-factcheck`, `memo-export` …) — in Claude Code just say 「開始」「匯入」「查核」「輸出」 (start, import, fact-check, export)

## Contributing

Bug reports, docs and tests are welcome. See [`CONTRIBUTING.md`](CONTRIBUTING.md) for how to start and what is not accepted (scrapers, real cases).

## Making it yours

- **Site name and contact**: `site:` in `config.yaml`.
- **Source tiers, wording rules, regions and sub-topics, principles**: in `twmemokit/profiles/taiwan_politics/`. Copy the folder and point `profile:` in `config.yaml` at the copy, or use `profile_overrides:` to replace just a few files.
- **Your own pages and features**: `site.static_overrides` points at a folder with your own pages; `extensions:` lists your own Python modules (see `twmemokit/ext.py`).

## Guardrails

- **Nothing goes public without your OK**: the public export always asks first; deploying and uploading are up to you.
- **Polite fetching**: when reading official sites and sources, robots.txt first, one request per site at a time at least 3 seconds apart, an honest User-Agent (`twmemokit/polite.py`). No getting around CAPTCHAs or Cloudflare checks.
- **No social-platform scraping**: posts come from your own exports.
- **"Not found" must be searched**: every check keeps a search record; nothing unsearched is marked as not found.
- **Privacy**: rules for private individuals, minors, suicide details and more are in principles §9; the public version also has a name-replacement list and a hide list.

## Tests

```bash
uv run pytest -q
```

## License

Provided "as is", with no guarantee of correctness. **AI-generated content can be wrong; you are responsible for what you publish or share.**

- Code: MIT (`LICENSE`)
- Documentation and principles (`docs/`, `twmemokit/profiles/*/principles.md`): CC BY-SA 4.0 (`docs/LICENSE`), as Cofacts uses for its fact-checks
- The reports and facts you produce with the kit are yours; neither license covers them, and you choose how to publish them

Extracted from the workflow of [台灣備忘錄 (Taiwan Memo)](https://taiwanmemo.tw).
