"""Knowledge-base books: a GitBook-style site built from checked facts or collected posts.

A book is a folder under the data root (`kb/<name>/`, never in the kit):

    book.json            title, guide order, category order
    sources.json         id -> {label, date, url, title, captured, no_text}; what pages cite
    guides/<slug>.md     reading paths (home, …)
    concepts/<slug>.md   one topic per page: the unit that gets updated when new sources arrive
    index.html           built by `build`

Pages start with frontmatter (title, category, summary, updated). In the body, 〔ID〕 or 〔ID1,ID2〕
cites sources and [[slug]] or [[slug|text]] links pages (Obsidian-compatible).

    uv run python -m twmemokit.kb init <name> --region 台北   # book.json + sources.json from facts.json
    uv run python -m twmemokit.kb sources <name>              # refresh sources.json, keep the pages
    uv run python -m twmemokit.kb build <name>                # check citations and links, write index.html
"""
