"""Render the README preview images from previews.html (layout only, no real content):

    uv run python docs/images/render.py      # needs the crosscheck extra (Playwright) and `playwright install chromium`
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1088, "height": 1400}, device_scale_factor=2)
    page.goto((HERE / "previews.html").as_uri())
    for fig, name in (("#facts", "facts-preview.png"), ("#timeline", "timeline-preview.png"), ("#kb", "kb-preview.png")):
        page.locator(f"{fig} .win").screenshot(path=str(HERE / name))
        print("wrote", HERE / name)
    browser.close()
