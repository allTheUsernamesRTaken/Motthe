"""Drives the interface in a real browser. Not part of pytest: needs `pip install playwright` and a Chromium.

    python tests/browser_check.py http://127.0.0.1:8211 SCAN1 SCAN2 [--chromium PATH]

Creates a scratch project in the running app and prints what it checked.
"""
import argparse
import sys
import time

from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("url")
ap.add_argument("scans", nargs=2)
ap.add_argument("--chromium")
ap.add_argument("--shots", default="")
a = ap.parse_args()
bad = []


def check(name, ok, info=""):
    print("ok  " if ok else "FAIL", name, info)
    if not ok:
        bad.append(name)


def settle(pg, t=60):
    time.sleep(0.8)
    pg.wait_for_function("document.querySelector('#busy').hidden && document.querySelector('#saved').textContent!=='Unsaved changes'", timeout=t * 1000)
    time.sleep(0.2)


def state(pg):
    return pg.evaluate("JSON.parse(JSON.stringify({p:page(),v:S.v,r:S.report,set:S.proj.settings,id:S.id}))")


def at(pg, x, y, pane="#left"):
    b, v = pg.locator(pane).bounding_box(), state(pg)["v"]
    return b["x"] + v["x"] + x * v["s"], b["y"] + v["y"] + y * v["s"]


def drag(pg, p, q):
    pg.mouse.move(*at(pg, *p))
    pg.mouse.down()
    pg.mouse.move(*at(pg, (p[0] + q[0]) / 2, (p[1] + q[1]) / 2))
    pg.mouse.move(*at(pg, *q))
    pg.mouse.up()


with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path=a.chromium)
    pg = br.new_page(viewport=dict(width=1600, height=950))
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.on("dialog", lambda d: d.accept())
    pg.goto(a.url)
    pg.wait_for_selector("#files", state="attached")
    pg.set_input_files("#files", a.scans)  # upload, two pages in one project
    pg.wait_for_selector(".steps")
    settle(pg)
    check("two uploaded scans become two pages", pg.locator("#pages button").count() == 2)
    s = state(pg)
    W, H = s["p"]["width"], s["p"]["height"]
    pg.click("text=Draw text region")
    drag(pg, (W * 0.35, H * 0.3), (W * 0.8, H * 0.5))
    settle(pg)
    s = state(pg)
    check("a drawn region gets lines", len(s["p"]["regions"]) == 1 and len(s["p"]["regions"][0]["lines"]) >= 3, f"{len(s['p']['regions'][0]['lines'])} lines")
    check("without English the page is unchanged", s["r"]["changed"] == 0)
    pg.fill("#english", "The first words of the page, set by hand; is it so? 1450")
    settle(pg)
    s = state(pg)
    info = next(iter(s["r"]["regions"].values()))
    check("typed English is set", s["r"]["changed"] > 0 and info["lines"], str(info["lines"]))
    check("fallback letters are reported", "1" in info["fallback"] and "," not in info["fallback"] and "0" in info["missing"], f"{info['fallback']} missing {info['missing']}")
    check("nothing outside the region changed", s["r"]["changed_outside"] == 0)
    pg.click("text=Draw protected area")
    r = s["p"]["regions"][0]["polygon"]
    drag(pg, (r[0][0] - 20, r[0][1] - 20), (r[0][0] + 160, r[0][1] + 110))
    settle(pg)
    s2 = state(pg)
    check("a protected area pushes the text aside", len(s2["p"]["protected"]) == 1 and s2["r"]["changed_protected"] == 0
          and min(c for c in [i["box"][0] for i in s2["r"]["issues"] if i["box"]] or [9999]) >= 0)
    pg.keyboard.press("Delete")
    settle(pg)
    check("Delete removes the selected shape", len(state(pg)["p"]["protected"]) == 0)
    pg.click("#undo")
    settle(pg)
    check("Undo brings it back", len(state(pg)["p"]["protected"]) == 1)
    pg.locator(".reg .name").first.click()
    time.sleep(0.4)
    s = state(pg)
    x0, y0 = s["p"]["regions"][0]["polygon"][2]
    drag(pg, (x0, y0), (x0 - 60, y0 + 40))
    settle(pg)
    q = state(pg)["p"]["regions"][0]["polygon"]
    check("dragging a corner keeps a rectangle", abs(q[2][0] - (x0 - 60)) < 4 and abs(q[2][1] - (y0 + 40)) < 4 and q[1][0] == q[2][0] and q[3][1] == q[2][1])
    n = len(state(pg)["p"]["regions"][0]["lines"])
    pg.click("text=Add blank line below")
    settle(pg)
    s = state(pg)
    check("a blank line can be added", len(s["p"]["regions"][0]["lines"]) == n + 1 and s["p"]["regions"][0]["lines"][-1]["kind"] == "blank")
    pg.fill("#english", "word " * 400)
    settle(pg)
    s = state(pg)
    check("overflow is shown, not hidden", any(i["kind"] == "overflow" for i in s["r"]["issues"]) and pg.locator(".issue.error").count() > 0)
    pg.get_by_label("Leave as it is").check()
    settle(pg)
    check("a region can be left as it is", state(pg)["r"]["changed"] == 0)
    pg.get_by_label("Leave as it is").uncheck()
    pg.fill("#english", "A short text.")
    settle(pg)
    pg.get_by_label("Source line 1", exact=True).fill("prima linea")
    settle(pg)
    pg.click("#detail >> text=Mark checked >> nth=0")
    settle(pg)
    pg.reload()
    pg.wait_for_selector("#english")
    settle(pg)
    s = state(pg)["p"]["regions"][0]
    check("everything is there after a reload", s["english"] == "A short text." and s["lines"][0]["source"] == "prima linea" and s["source_status"] == "checked")
    if a.shots:
        pg.screenshot(path=a.shots)
    pg.click("#export")
    pg.wait_for_selector("#toast a")
    check("export reports its file", "Saved" in pg.inner_text("#toast"), pg.inner_text("#toast")[:90])
    pg.locator("#pages button").nth(1).click()
    settle(pg)
    check("the second page opens untouched", state(pg)["r"]["changed"] == 0)
    check("no browser errors", not errors, str(errors[:3]))
    print("project:", state(pg)["id"])
    br.close()
sys.exit(1 if bad else 0)
