"""Watching a module as a viewer would, and what makes it better to watch: the camera, transitions, a companion, captions in the picture."""
import pytest
from playwright.sync_api import sync_playwright
from html2mp4 import cli, compose, config, design, script, watch

LONG = "Data had all the answers but only a few people in the whole company could ever get to them in time."


@pytest.fixture(autouse=True)
def own_settings(tmp_path, monkeypatch):
    """These tests change a setting: never in the real settings file."""
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path / "config"); monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "config" / "settings.json")


def module(text, *slides, css=""):
    m = script.parse(text); return m, compose.assemble(m, config.brand(), [("a", s) for s in slides], css)


def kinds(m, page): return [(i.slide, i.kind) for i in watch.watch(page, m)["issues"]]


BIG = '<div class="stack" data-c="0" style="width:1120px;height:480px"><div class="card" style="height:470px"><span class="t-lead">The situation</span></div></div>'


def test_a_heading_alone_and_a_still_screen_are_found():
    m, page = module(f"Title: T\n## A\nSay: {LONG}\nSay: {LONG}\n## B\nSay: {LONG}\n", '<h2 class="t-heading" data-c="0">A</h2>' + BIG.replace('data-c="0"', 'data-c="1"'), '<h2 class="t-heading" data-c="0">B</h2>' + BIG)
    r = watch.watch(page, m); found = [(i.slide, i.kind, i.message) for i in r["issues"]]
    assert found[0][:2] == ("s1", "still") and "Only the heading" in found[0][2] and "Data had all" in found[0][2] and r["still"] > 10
    assert any(s == "s2" and k == "still" and "Nothing new" in t for s, k, t in found)


def test_something_arriving_on_its_words_is_not_still():
    cues = "".join(f'<div class="card" data-c="0" data-cue="{w}"><span class="t-lead">{w}</span></div>' for w in ("all the answers", "few people", "whole company", "in time"))
    m, page = module(f"Title: T\n## A\nSay: {LONG}\n", '<h2 class="t-heading" data-c="0">A</h2>' + BIG.replace("470px", "200px").replace("480px", "200px") + f'<div class="row" style="width:1120px;height:280px;margin-top:20px">{cues}</div>')
    assert kinds(m, page) == []


def test_an_empty_slide_small_text_but_not_one_large_centred_idea():
    small = "".join(f'<p class="t-small" data-c="0">Something to read {i}</p>' for i in range(3))
    big = '<div data-c="0" style="text-align:center;padding-top:200px"><span class="t-display">Facts, not guesses</span></div>'
    m, page = module("Title: T\n## A\nSay: Hello there everyone.\n## B\nSay: Hello there everyone.\n", small, big)
    assert sorted(kinds(m, page)) == [("s1", "empty"), ("s1", "small")]


def test_what_is_found_goes_to_the_designer_and_is_only_a_note_once_tried(monkeypatch):
    good, seen = '<h2 class="t-heading" data-c="0">A</h2>' + BIG, []
    def structured(system, content, schema, **kw):
        text = content if isinstance(content, str) else " ".join(b.get("text", "") for b in content); seen.append(text); use = {"input_tokens": 1, "output_tokens": 1}
        if "problems" in schema["properties"]: return {"problems": []}, use
        html = '<h2 class="t-heading" data-c="0">A</h2><p class="t-body" data-c="0" style="margin-top:40px">Tiny</p>' if len(seen) == 1 else good
        return {"slides": [{"id": "s1", "layout": "x", "summary": "x", "html": html, "css": ""}]}, use
    monkeypatch.setattr(design.ai, "structured", structured); monkeypatch.setattr(design.ai, "cost", lambda u: 0)
    r = design.design(script.parse("Title: T\n## A\nNote: a ticking timer\nSay: Hello there everyone.\n"), config.brand(), watching=True)
    assert "The author asked for: a ticking timer" in seen[1] and "mostly empty" in seen[2] and r["slides"]["s1"]["html"] == good and not [i for i in r["issues"] if i.kind != "invented"]
    seen.clear(); good = '<h2 class="t-heading" data-c="0">A</h2><p class="t-body" data-c="0" style="margin-top:40px">Tiny</p>'
    r = design.design(script.parse("Title: T\n## A\nSay: Hello there everyone.\n"), config.brand(), watching=True)
    assert [(i.kind, i.severity) for i in r["issues"] if i.kind != "invented"] == [("empty", "warn")] and len(seen) == 4                       # tried twice, then said, never blocking


FOCUS = "Title: T\n## A\nSay: One.\nFocus: the map\nSay: Two.\nFocus: off\nSay: Three.\n"


def test_focus_moves_the_camera_in_and_back_out(tmp_path):
    m = script.parse(FOCUS); body = '<h2 class="t-heading" data-c="0">A</h2><div class="card" data-c="0" data-beat="the-map" style="width:400px;height:200px;margin-left:600px">Map</div>'
    assert script.beat_names(m.slides[0]) == {"the-map": "the map"}
    page = compose.assemble(m, config.brand(), [("a", body)]); assert compose.check_detailed(page, m) == []
    f = tmp_path / "m.html"; f.write_text(page); box = lambda pg: pg.evaluate("(() => { const r = document.querySelector('[data-beat]').getBoundingClientRect(); return [Math.round(r.width), Math.round(r.left + r.width / 2)]; })()")
    with sync_playwright() as p:
        b, pg = cli.open_page(p, f, 1280); pg.evaluate(cli.PAGE_JS, ["s1"]); pg.evaluate("__html2mp4.reset()"); got = []
        for ci, nb in ((0, 0), (1, 1), (2, 2)): pg.evaluate(f"__html2mp4.show(0,{ci},{ci * 9},{nb})"); pg.evaluate(f"__html2mp4.frame({ci * 9 + 5})"); got.append(box(pg))
        b.close()
    assert got[0] == got[2] == [400, 880] and got[1][0] > 900 and abs(got[1][1] - 640) < 12


def test_data_focus_zooms_for_its_own_sentence_only(tmp_path):
    m = script.parse("Title: T\n## A\nSay: One.\nSay: Two.\nSay: Three.\n"); f = tmp_path / "m.html"
    f.write_text(compose.assemble(m, config.brand(), [("a", '<h2 class="t-heading" data-c="0">A</h2><div class="card" data-c="1" data-focus style="width:400px;height:200px">Map</div>')]))
    with sync_playwright() as p:
        b, pg = cli.open_page(p, f, 1280); pg.evaluate(cli.PAGE_JS, ["s1"]); pg.evaluate("__html2mp4.reset()"); got = []
        for ci in range(3): pg.evaluate(f"__html2mp4.show(0,{ci},{ci * 9},0)"); pg.evaluate(f"__html2mp4.frame({ci * 9 + 5})"); got.append(pg.evaluate("document.getElementById('s1').classList.contains('h2m-zoomed')"))
        b.close()
    assert got == [False, True, False]


def test_slides_slide_across_and_the_old_one_is_seen_leaving(tmp_path):
    m, page = module("Title: T\n## A\nSay: One.\n## B\nSay: Two.\n", BIG, BIG); assert 'data-transition="push"' in page; f = tmp_path / "m.html"; f.write_text(page)
    with sync_playwright() as p:
        b, pg = cli.open_page(p, f, 1280); pg.evaluate(cli.PAGE_JS, ["s1", "s2"]); pg.evaluate("__html2mp4.reset()"); pg.evaluate("__html2mp4.show(0,0,0,0)"); pg.evaluate("__html2mp4.frame(5)")
        pg.evaluate("__html2mp4.show(1,0,5,0)"); look = lambda: pg.evaluate("['s1','s2'].map(i => { const c = getComputedStyle(document.getElementById(i)); return [c.visibility, +c.opacity, new DOMMatrix(c.transform).e]; })")
        pg.evaluate("__html2mp4.frame(5.15)"); mid = look(); pg.evaluate("__html2mp4.frame(8)"); end = look(); b.close()
    assert mid[0][0] == "visible" and 0 < mid[0][1] < 1 and mid[0][2] < 0 < mid[1][2] and end == [["hidden", 0, -220], ["visible", 1, 0]]


def test_the_transition_is_a_setting():
    config.set_transition("fade"); assert '" data-transition=' not in module("Title: T\n## A\nSay: One.\n", BIG)[1]
    with pytest.raises(ValueError): config.set_transition("spin")
    config.set_transition("push")


def test_captions_for_the_picture_never_overlap():
    a = cli.np.zeros(cli.TTS_SR, "float32"); c = cli.burned_cues([(0.0, a, "One thing."), (1.1, a, "Another thing.")])
    assert c == [(0.0, 1.1, "One thing."), (1.1, 2.6, "Another thing.")]                 # up to the next one; the last stays half a second after its last word


def test_a_companion_keeps_company_and_nothing_waits_for_it(tmp_path, monkeypatch):
    from html2mp4 import media
    from test_actor import sprite
    monkeypatch.setattr(media, "MEDIA", tmp_path / "m"); sprite("Rex", "Rex")
    T = "Title: T\nCompanion: Rex\n## A\nFeel: excited\nSay: One here.\nSay: Two here.\n"; m, page = module(T, BIG); plain = module(T.replace("Companion: Rex\n", ""), BIG)[1]
    assert page.count('class="h2m-companion"') == 1 and "h2m-companion\"" not in plain and '["Rex", "hop", "along"]' in page
    scenes = [cli.load_scenes(x) for x in (page, plain)]; a = cli.np.zeros(cli.TTS_SR, "float32"); acts = []
    with_it = cli.build_timeline(scenes[0], [[a, a]], [{}], acts_out=acts); without = cli.build_timeline(scenes[1], [[a, a]], [{}])
    assert with_it[2] == without[2] and [(x[2], x[3]) for x in acts] == [("Rex", "hop")]


def test_the_camera_drifts_and_never_holds_a_shot_for_long(tmp_path):
    """A held shot that doesn't move looks frozen: it drifts while it is looked at, and is back on the whole slide after a few seconds, however long the sentence."""
    m = script.parse("Title: T\n## A\nSay: One.\nSay: Two.\n"); f = tmp_path / "m.html"
    f.write_text(compose.assemble(m, config.brand(), [("a", '<h2 class="t-heading" data-c="0">A</h2><div class="card" data-c="0" id="b">Other</div><div class="card" data-c="1" data-focus style="width:400px;height:200px">Map</div>')]))
    with sync_playwright() as p:
        b, pg = cli.open_page(p, f, 1280); pg.evaluate(cli.PAGE_JS, ["s1"]); pg.evaluate("__html2mp4.reset()"); pg.evaluate("__html2mp4.show(0,0,0,0)"); pg.evaluate("__html2mp4.frame(9)"); pg.evaluate("__html2mp4.show(0,1,10,0)"); got = []
        for t in (10.2, 12, 14, 18): pg.evaluate(f"__html2mp4.frame({t})"); got.append(pg.evaluate("[document.querySelector('[data-focus]').getBoundingClientRect().width, +getComputedStyle(document.getElementById('b')).opacity]"))
        b.close()
    assert got[0] == [400, 1] and got[1][0] > 900 and got[2][0] > got[1][0] + 5 and got[1][1] < 0.15 and got[3] == [400, 1]


def test_a_slide_that_stays_bare_for_long_is_found_even_if_it_fills_up_later():
    m, page = module(f"Title: T\n## A\nSay: {LONG}\nSay: {LONG}\nSay: {LONG}\n", '<h2 class="t-heading" data-c="0">A</h2><p class="t-body" data-c="0" style="margin-top:20px">Little</p>' + BIG.replace('data-c="0"', 'data-c="2" data-fx="wipe"').replace("480px", "430px").replace("470px", "420px"))
    r = watch.watch(page, m); assert any(i.kind == "empty" and "nearly empty" in i.message for i in r["issues"]) and r["slides"]["s1"]["steps"][0] < 0.2 < 0.7 < r["slides"]["s1"]["steps"][2]


def test_an_improvement_that_watches_worse_is_not_kept(monkeypatch):
    H = '<h2 class="t-heading" data-c="0">A</h2>'; first = H + '<div class="card" data-c="0" style="width:1120px;height:260px;margin-top:20px"><span class="t-lead">One</span></div>'; worse = H + '<p class="t-body" data-c="0" style="margin-top:40px">One</p>'; n = []
    def structured(system, content, schema, **kw):
        use = {"input_tokens": 1, "output_tokens": 1}
        if "problems" in schema["properties"]: return {"problems": []}, use
        n.append(1); return {"slides": [{"id": "s1", "layout": "x", "summary": "x", "html": first if len(n) == 1 else worse, "css": ""}]}, use
    monkeypatch.setattr(design.ai, "structured", structured); monkeypatch.setattr(design.ai, "cost", lambda u: 0)
    r = design.design(script.parse("Title: T\n## A\nSay: One here for everyone.\n"), config.brand(), watching=True)
    assert len(n) == 2 and r["slides"]["s1"]["html"] == first and "watches worse" in " ".join(r["log"]) and all(i.severity == "warn" for i in r["issues"])
