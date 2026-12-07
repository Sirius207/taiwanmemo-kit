# taiwan_politics profile

What makes the kit fit Taiwan's public affairs. To adapt it, copy this folder, edit the files, and point
`profile:` in config.yaml at the copy.

| File | Read by | What |
|---|---|---|
| `sources.yaml` | `twmemokit/evidence_tiers.py`, cross-checks | source tiers by domain (A government, B high-verification media, C general media, D reference only, 中國官方) |
| `terms.yaml` | `twmemokit/terminology.py`, `facts_lint.py` | wording rules for AI-written text, search synonyms, banned words |
| `lint.yaml` | `twmemokit/facts_lint.py`, `sensitivity.py` | the election date (poll blackout, 選罷法 §53), place names, D-tier outlet names, outlet names and aliases; `people:` role words that `people roster` never drafts |
| `taxonomy.yaml` | `twmemokit/taxonomy.py`, `classify.py` | regions (中央, 全國, 縣市, 兩岸, 中國, 國際), their sub-topics, and aliases that map older category names onto them |
| `principles.md` | `factcheck_cli rules`, API-mode fact-checks | the fact-check and writing rules (used when the data folder has no principles file of its own) |

## 授權

`principles.md` 採 CC BY-SA 4.0（見 `docs/LICENSE`）；其餘檔案（`lint.yaml`、`sources.yaml`、`taxonomy.yaml`、`terms.yaml`）和程式一樣是 MIT。
