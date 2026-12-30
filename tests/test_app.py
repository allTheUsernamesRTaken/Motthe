"""The app on a page the test draws itself: parchment, two blocks of writing, a painted initial, a red rubric."""
import json
import threading
import urllib.error
import urllib.request

import numpy as np
import pytest
from PIL import Image

from motthe import detect, draft, erase, pipeline, project, typeset

INITIAL = (150, 118, 252, 216)
RUBRIC = (640, 130, 745, 168)


@pytest.fixture(scope="module")
def scan(tmp_path_factory):
    rng = np.random.default_rng(3)
    from scipy import ndimage as ndi
    page = np.array([176.0, 176, 141]) + ndi.gaussian_filter(rng.normal(size=(900, 900)), 40)[..., None] * 250 + rng.normal(size=(900, 900, 1)) * 2.5
    everywhere = np.ones((900, 900), bool)
    lines = [("deus qui nobis sub", 270), ("sacramento mirabili passionis", 155), ("tue memoriam reliquisti tribue", 155), ("quesumus ita nos corporis et", 155),
             ("sanguinis tui sacra misteria", 155), ("uenerari ut redemptionis tue", 155)]
    for i, (t, x) in enumerate(lines):
        y = 165 + 53 * i
        typeset.draw(page, everywhere, typeset.words(t, seed=i, orthography="modern"), [dict(x0=x, x1=890, y0=y, y1=y)], 1.0, 1.0, np.array([100.0, 88, 50]), "left")
    x0, y0, x1, y1 = INITIAL
    page[y0:y1, x0:x1] = (40, 70, 130)
    page[y0 + 12:y1 - 12, x0 + 20:x1 - 20] = (170, 130, 40)
    typeset.draw(page, everywhere, typeset.words("oratio", seed=1), [dict(x0=RUBRIC[0], x1=890, y0=165, y1=165)], 1.0, 1.0, np.array([165.0, 45, 30]), "left")
    f = tmp_path_factory.mktemp("scan") / "page.png"
    Image.fromarray(np.clip(page, 0, 255).astype(np.uint8)).save(f)
    return f


@pytest.fixture()
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(project, "HOME", tmp_path / "projects")
    return tmp_path


@pytest.fixture()
def opened(scan, home, monkeypatch):
    monkeypatch.setattr(detect, "ocr_available", lambda: False)  # the plain finder must do on its own
    pid = project.open_path(scan)
    pg = project.load(pid)["pages"][0]["id"]
    pipeline.find_regions(pid, pg)
    return pid, pg


def set_english(pid, text, **settings):
    p = project.load(pid)
    p["pages"][0]["regions"][0]["english"] = text
    p["settings"].update(settings)
    project.save(p, pid)
    return p


def test_finds_lines_initial_and_rubric_without_ocr(opened):
    page = project.load(opened[0])["pages"][0]
    lines = [l for r in page["regions"] for l in r["lines"] if l["kind"] == "text"]
    assert len(lines) == 6
    assert all(min(abs(l["y0"] - (165 + 53 * i)) for i in range(6)) < 8 for l in lines)
    prot = detect.polygon_mask((900, 900), [k["polygon"] for k in page["protected"]])
    for x0, y0, x1, y1 in (INITIAL, RUBRIC):
        assert prot[y0 + 4:y1 - 4, x0 + 4:x1 - 4].mean() > 0.85


def test_full_path_changes_only_what_it_may(opened, scan):
    pid, pg = opened
    set_english(pid, "God, who left us in this wonderful sacrament a memory of your passion, grant that we may honour it.")
    f, rep = pipeline.export(pid, pg)
    src, out = np.asarray(Image.open(scan).convert("RGB")), np.asarray(Image.open(f).convert("RGB"))
    assert out.shape == src.shape and rep["changed"] > 5000
    assert rep["export"]["changed_outside_regions"] == rep["export"]["changed_protected"] == 0
    x0, y0, x1, y1 = INITIAL
    assert np.array_equal(out[y0:y1, x0:x1], src[y0:y1, x0:x1])
    x0, y0, x1, y1 = RUBRIC
    red = src[y0:y1, x0:x1].astype(int)
    red = red[..., 0] - red[..., 1] > 60
    assert red.sum() > 300 and np.array_equal(out[y0:y1, x0:x1][red], src[y0:y1, x0:x1][red])
    assert rep["residual_ink"] < 0.002
    said = " ".join(l for r in rep["regions"].values() for l in r["lines"] if l)
    assert said == project.load(pid)["pages"][0]["regions"][0]["english"]
    again, _ = pipeline.export(pid, pg)
    assert project.sha256(again) == rep["export"]["sha256"]


def test_page_without_english_or_kept_region_is_identical(opened, scan):
    pid, pg = opened
    src = np.asarray(Image.open(scan).convert("RGB"))
    assert np.array_equal(np.asarray(Image.open(pipeline.export(pid, pg)[0])), src)
    p = set_english(pid, "Some words.")
    for r in p["pages"][0]["regions"]:
        r["mode"] = "keep"
    project.save(p, pid)
    assert np.array_equal(np.asarray(Image.open(pipeline.export(pid, pg)[0])), src)


def test_overflow_fallback_and_missing_are_reported(opened):
    pid, pg = opened
    set_english(pid, "Many words, " * 90 + "100%")
    p = project.load(pid)
    _, rep = pipeline.render(pid, p["pages"][0], p["settings"])
    r = next(iter(rep["regions"].values()))
    assert r["overflow"] and any(i["kind"] == "overflow" and i["level"] == "error" for i in rep["issues"])
    set_english(pid, "Who? 100 men, he said.")  # only digits are left to the font
    p = project.load(pid)
    _, rep = pipeline.render(pid, p["pages"][0], p["settings"])
    r = next(iter(rep["regions"].values()))
    assert r["fallback"] == {"1": 1} and r["missing"].get("0") == 2 and not r["overflow"]


def test_letters_and_punctuation_never_come_from_the_font():
    text = "ABCDEFGHIJKLMNOPQRSTUVWXYZ abcdefghijklmnopqrstuvwxyz . , : ; ! ? ' \" - \u2019 \u201c \u201d \u2013 &"
    for orth in ("modern", "scribal"):
        for seed in range(4):
            recs = [g["rec"] for w in typeset.words(text, seed, orth) for g in w["glyphs"]]
            assert "".join(r["char"] for r in recs) == text.replace(" ", "")
            assert {r["status"] for r in recs} <= {"original", "ligature", "substitution"}
            assert {r["char"] for r in recs if r["status"] == "substitution"} >= set("U,;'")  # borrowed strokes are reported as such


def test_words_are_never_split_and_typed_breaks_hold():
    tk = typeset.words("alpha beta\ngamma delta epsilon", 1)
    lines, left, _ = typeset.flow(tk, [900, 900, 900], 1.0)
    assert [" ".join(w["text"] for w in l) for l in lines] == ["alpha beta", "gamma delta epsilon"] and not left
    lines, left, _ = typeset.flow(tk, [250], 1.0)
    assert left and all(w["text"] in "alpha beta gamma delta epsilon".split() for w in left)


PRAYER = "that your blessed glory may lift us from the weight of sin and you may lead us to eternal rewards."


def test_lines_reach_the_margin_with_gaps_a_scribe_would_leave():
    widths, k = [630.0, 627.0, 630.0], 36.2 / 34  # the first three lines of fol. 160v
    tk = typeset.words(PRAYER, "7-0")
    size = typeset.best_scale([(tk, widths, 3)], k)
    page, slots = np.full((400, 700, 3), 170.0), [dict(x0=20, x1=20 + w, y0=80 + 60 * i, y1=80 + 60 * i) for i, w in enumerate(widths)]
    res = typeset.draw(page, np.ones((400, 700), bool), tk, slots, k, size, np.array([100.0, 88, 50]), written=3)
    assert size >= 0.88 and " ".join(res["lines"]) == PRAYER and not res["overflow"]
    assert all(abs(f["short"]) < 8.5 and typeset.GAP_MIN <= f["gap"] <= typeset.GAP_MAX for f in res["fit"])
    ends = [max(c["box"][2] for c in res["characters"] if c["line"] == i) for i in range(3)]
    assert all(abs(e - s["x1"]) < 10 for e, s in zip(ends, slots))


def test_blank_ruled_lines_are_used_only_when_needed():
    tk = typeset.words(PRAYER, "7-0")
    lines, left, _ = typeset.flow(tk, [630.0] * 6, 0.9 * 36.2 / 34, written=3)
    assert not left and sum(map(bool, lines)) == 3
    lines, left, _ = typeset.flow(typeset.words(PRAYER + " " + PRAYER, "7-0"), [630.0] * 6, 0.9 * 36.2 / 34, written=3)
    assert not left and sum(map(bool, lines)) > 3


def test_repeated_words_are_not_copies():
    a, b = [tuple(g["rec"]["glyph"] for g in w["glyphs"]) for w in typeset.words("blessed blessed", 1)]
    assert a != b


def test_erasing_leaves_parchment_like_its_surroundings(scan):
    rgb = np.asarray(Image.open(scan).convert("RGB"), float)
    allowed = np.zeros((900, 900), bool)
    allowed[225:460, 140:880] = True
    out, gone = erase.erase(rgb, allowed)
    assert np.array_equal(out[~allowed], rgb[~allowed])
    filled, clean = out[gone].mean(-1), rgb[500:700, 200:800].mean(-1)
    assert abs(filled.mean() - clean.mean()) < 6 and 0.5 < filled.std() / clean.std() < 2.2


def test_project_survives_a_round_trip_and_refuses_nonsense(opened):
    pid, _ = opened
    p = set_english(pid, "Kept.\nText")
    assert project.load(pid)["pages"][0]["regions"][0]["english"] == "Kept.\nText"
    p["pages"][0]["image"] = "../../secret.png"
    with pytest.raises(project.ProjectError):
        project.save(p, pid)
    with pytest.raises(project.ProjectError):
        project.folder("../x")
    with pytest.raises(project.ProjectError):
        project.save(project.load(pid), pid, expect=0)


def test_swapped_scan_is_refused(opened, home):
    pid, pg = opened
    p = project.load(pid)
    f = project.folder(pid) / p["pages"][0]["image"]
    Image.new("RGB", (900, 900)).save(f)
    project._pixels.clear()
    with pytest.raises(project.ProjectError):
        pipeline.export(pid, pg)


def test_draft_keeps_checked_text_and_marks_its_own(opened, monkeypatch):
    pid, pg = opened
    p = project.load(pid)
    regs = p["pages"][0]["regions"]
    for r in regs:
        r["lines"][0]["source"], r["english"], r["english_status"] = "deus qui", "Checked words.", "checked"
    regs[0]["english"], regs[0]["english_status"] = "", "empty"
    project.save(p, pid)
    monkeypatch.setattr(draft.shutil, "which", lambda n: "/bin/true")
    monkeypatch.setattr(draft, "_claude", lambda prompt, model="", system=None: (json.dumps(dict(regions=[
        dict(id=r["id"], english="God who", expanded="Deus qui", uncertain=[dict(source="qui", note="n")]) for r in json.loads(prompt)["regions"]])), "test-model"))
    draft.translate(pid, pg)
    now = project.load(pid)["pages"][0]["regions"]
    assert (now[0]["english"], now[0]["english_status"], now[0]["english_by"]) == ("God who", "draft", "test-model")
    assert all(r["english"] == "Checked words." and r["english_status"] == "checked" for r in now[1:])


def test_draft_keeps_the_wording_that_fits_and_offers_the_others(opened, monkeypatch):
    pid, pg = opened
    p = project.load(pid)
    p["pages"][0]["regions"][0]["lines"][0]["source"] = "deus qui"
    project.save(p, pid)
    long = "God, who left us in this wonderful sacrament a memory of your passion, grant that we may honour it. " * 6
    good = "God, who left us in this wonderful sacrament a memory of your passion, grant that we may honour it and so feel its fruit."
    monkeypatch.setattr(draft.shutil, "which", lambda n: "/bin/true")
    monkeypatch.setattr(draft, "_claude", lambda prompt, model="", system=None: (json.dumps(dict(regions=[
        dict(id=r["id"], english=[long, good], expanded="Deus qui") for r in json.loads(prompt)["regions"]])), "test-model"))
    draft.translate(pid, pg)
    r = project.load(pid)["pages"][0]["regions"][0]
    assert r["english"] == good and r["alternatives"] == [long.strip()]


def test_server_answers_only_this_computer(opened):
    from http.server import ThreadingHTTPServer

    from motthe.server import Handler
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}"

    def ask(path, **h):
        try:
            with urllib.request.urlopen(urllib.request.Request(url + path, headers=h, method="POST" if "X" in h else "GET")) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
    try:
        assert ask("/api/info")[0] == 200
        assert ask("/api/info", Host="evil.example")[0] == 403
        assert ask("/api/info", Origin="http://evil.example")[0] == 403
        assert ask("/api/new", X="1")[0] == 403  # no custom header: a form on another site could send this
        assert ask("/../motthe/server.py")[0] == 404
        pid, pg = opened
        code, body = ask(f"/api/project/{pid}/page/{pg}/report")
        assert code == 200 and json.loads(body)["changed"] == 0
        assert ask(f"/api/project/{pid}/exports/..%2Fproject.json")[0] == 404
    finally:
        srv.shutdown()
