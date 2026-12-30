from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    exe = next(Path.home().glob(".cache/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell"), None)
    browser = pw.chromium.launch(executable_path=exe)
    pg = browser.new_page(viewport=dict(width=1500, height=930))
    pg.goto(Path("compare.html").resolve().as_uri())
    for t in ["Latin", "Latin opening", "Wording only", "Margins", "Full page", "Full page", "Margins", "Current"]:
        pg.get_by_role("button",name=t, exact=True).click()
        pg.evaluate("Promise.all(Array.from(document.images, i=>i.decode()))")
        assert pg.evaluate("[...document.images].every(i=>i.naturalWidth===1283)")
    pg.locator("main").screenshot(path="comparison.png")
    pg.get_by_role("button",name="Latin opening", exact=True).click()
    pg.evaluate("Promise.all(Array.from(document.images, i=>i.decode()))")
    pg.locator("main").screenshot(path="initials.png")
    browser.close()
