import json

import numpy as np
import pytest

from scribe import bank as B
from scribe import render as R
from scribe.imaging import MANIFEST, ROOT, load_input, sha256

pytestmark = pytest.mark.skipif(not (ROOT / "data/inputs").exists() or not B.CROPS.exists(),
                                reason="run `python -m scribe fetch` and `build-bank` first")
TEXTS = json.loads((ROOT / "inputs/texts.json").read_text())
ODD = "Wizard & Fox, (1450)! “Quick” jump—vow? é € ſt"


def test_inputs_are_pinned_and_heldout_pages_are_not_in_the_bank():
    m = json.loads(MANIFEST.read_text())
    roles = {e["folio"]: e["role"] for e in m["inputs"]}
    for f in roles:
        load_input(f)  # raises on a hash or size mismatch
    b = json.loads(B.BANK.read_text())
    assert {g["folio"] for g in b["glyphs"]} == {"160v"} and roles["160v"] == "development"
    assert roles["161r"] == "held-out" and roles["160r"] == "protection-control"


def test_extension_uses_only_development_folios():
    m = {e["folio"]: e["role"] for e in json.loads(MANIFEST.read_text())["inputs"]}
    ext = json.loads(B.EXT.read_text())["glyphs"]
    assert ext and all(m[g["folio"]] == "development-extension" for g in ext)
    assert not {g["folio"] for g in ext} & {"160r", "161r", "162v"}


def test_extended_bank_covers_all_lowercase_and_default_does_not_use_it():
    abc = "abcdefghijklmnopqrstuvwxyz"
    assert R.render(abc, bank="extended")[2]["coverage"]["fraction_original"] == 1
    base = R.render(abc)[2]
    assert set(base["coverage"]["not_original"]["fallback"]) == set("jkvwyz")
    assert set(base["coverage"]["by_source_folio"]) == {"160v"}


def test_bank_rebuild_is_identical():
    old = B.BANK.read_text()
    B.build(verbose=False)
    assert B.BANK.read_text() == old


def test_crops_reproduce_the_page():
    """alpha*ink + (1-alpha)*parchment must give the photographed letter back."""
    rgb, _ = load_input("160v")
    b = json.loads(B.BANK.read_text())
    for g in b["glyphs"][::15]:
        x0, y0, x1, y1 = g["bbox"]
        c = np.asarray(R.crop(g["crop"]), float)
        solid = c[..., 3] > 250
        assert np.abs(c[..., :3] - rgb[y0:y1, x0:x1])[solid].mean() < 1.0


@pytest.mark.parametrize("orth", ["modern", "scribal"])
@pytest.mark.parametrize("breaks", ["word", "scribal"])
def test_every_character_is_accounted_for_and_output_is_deterministic(orth, breaks):
    for text in [TEXTS["sentence"]["text"], TEXTS["paragraph"]["text"], ODD]:
        a, items, rep = R.render(text, "authentic", 3, 400, orth, breaks=breaks)
        b, *_ = R.render(text, "authentic", 3, 400, orth, breaks=breaks)
        assert a.tobytes() == b.tobytes()
        assert "".join(i["rec"]["char"] for i in items) == "".join(text.split())
        assert sum(rep["coverage"]["by_status"].values()) == rep["coverage"]["characters"]


def test_seed_changes_variants_but_not_coverage():
    t = TEXTS["paragraph"]["text"]
    a, _, ra = R.render(t, seed=1)
    b, _, rb = R.render(t, seed=2)
    assert a.tobytes() != b.tobytes()
    assert ra["coverage"]["by_status"] == rb["coverage"]["by_status"]


def test_unsupported_characters_are_explicit():
    _, items, rep = R.render(ODD)
    st = {i["rec"]["char"]: i["rec"]["status"] for i in items}
    assert st["€"] == "missing" and st["0"] == "missing" and st["("] == "missing"  # font has only a placeholder
    assert st["W"] == st["z"] == st["1"] == st[","] == "fallback"
    assert st["&"] == "substitution"
    assert all(i["im"] is not None for i in items)


def test_rejected_crops_are_never_used():
    bad = {g["id"] for g in json.loads(B.BANK.read_text())["glyphs"] if g["quality"] == "R"}
    assert bad
    for s in range(5):
        _, items, _ = R.render(TEXTS["paragraph"]["text"], seed=s)
        assert not bad & {i["rec"].get("glyph") for i in items}


def test_fitted_spacing_stays_in_the_page_range():
    from scribe.evaluate import composite_pairs
    items, _, b = R.layout(TEXTS["paragraph"]["text"], seed=5)
    gaps = [g for g, *_ in composite_pairs(items, b)]
    assert min(gaps) >= -2 and max(gaps) <= 4


def test_mockup_leaves_everything_outside_the_mask_untouched(tmp_path):
    from PIL import Image

    from scribe.evaluate import mockup
    before = sha256(ROOT / "data/inputs/W211_000323_sap.jpg")
    mockup(tmp_path)
    src = load_input("160v")[0].astype(np.uint8)
    mask = np.asarray(Image.open(tmp_path / "mockup_mask_160v.png")) > 0
    assert mask.shape == src.shape[:2]
    for f in ("mockup_160v_page.png", "mockup_160v_page_extended.png"):
        page = np.asarray(Image.open(tmp_path / f))
        assert np.array_equal(page[~mask], src[~mask]) and (page[mask] != src[mask]).any()
    assert sha256(ROOT / "data/inputs/W211_000323_sap.jpg") == before
