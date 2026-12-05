"""Knowledge-base books: a GitBook-style site built from checked facts or collected posts.

A book is a folder under the data root (`kb/<name>/`, never in the kit):

    book.json            title, cite mode, source, guide order, category order
    sources.json         id -> {label, date, url, title, captured, no_text}; what pages cite
    leads.json           cite mode facts only: unchecked timeline events (待查線索), never citable
    guides/<slug>.md     reading paths (home, …)
    concepts/<slug>.md   one topic per page: the unit that gets updated when new sources arrive
    index.html           built by `build`

Pages start with frontmatter (title, category, summary, updated). In the body, 〔ID〕 or 〔ID1,ID2〕
cites sources and [[slug]] or [[slug|text]] links pages (Obsidian-compatible).

Cite mode, chosen at `init` (book.json "cite"):
    facts   pages cite checked facts only; unchecked events are leads (public affairs, politics)
    posts   pages cite posts directly; every page says these are the posts' claims (personal topics)

    uv run python -m twmemokit.kb init <name> --region 台北   # cite facts (default for a region)
    uv run python -m twmemokit.kb init <name> --category 房屋 # cite posts (default for a category)
    uv run python -m twmemokit.kb sources <name>              # refresh sources.json, keep the pages
    uv run python -m twmemokit.kb update <name> --llm claude-code   # model step: 待整理 → pages (twmemokit/kb/update.py)
    uv run python -m twmemokit.kb build <name>                # check citations and links, write index.html
"""
