"""Ready-made moving parts, the presenter, the living background, the timing editor, locks and drawn illustrations."""
import pytest
from html2mp4 import ai, cli, compose, config, design, illustrate, kit, maps, media, projects, script, studio
from test_actor import clip, sprite
from test_design import FakeClaude, simple
from test_studio import client, wait   # noqa: F401


@pytest.fixture(autouse=True)
def own_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path / "config"); monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "config" / "settings.json"); monkeypatch.setattr(projects, "MODULES", tmp_path / "modules")


def opened(tmp_path, page, ids, run):
    from playwright.sync_api import sync_playwright
    f = tmp_path / "m.html"; f.write_text(page)
    with sync_playwright() as p:
        b, pg = cli.open_page(p, f, 1280); pg.evaluate(cli.PAGE_JS, ids); pg.evaluate("__html2mp4.reset()")
        try: return run(pg)
        finally: b.close()


def test_a_countdown_really_ticks_down_and_lands(tmp_path):
    m = script.parse("Title: T\n## A\nSay: One.\n"); page = compose.assemble(m, config.brand(), [("a", '<div class="countdown" data-from="10" data-secs="5" data-c="0"></div>')])
    def run(pg):
        pg.evaluate("__html2mp4.show(0,0,0,0)"); out = []
        for t in (0.2, 2.9, 4.9, 7): pg.evaluate(f"__html2mp4.frame({t})"); out.append(pg.evaluate("[+getComputedStyle(document.querySelector('.cd-n')).getPropertyValue('--n'), +getComputedStyle(document.querySelector('.cd-end')).opacity]"))
        return out
    got = opened(tmp_path, page, ["s1"], run)
    assert got[0] == [10, 0] and got[1] == [8, 0] and got[2] == [6, 0] and got[3] == [3, 0]


def test_the_other_parts_are_filled_in_and_nothing_else_is_touched():
    x = kit.expand('<h2>A</h2><div class="ticker" data-c="0"><img data-asset="a"><img data-asset="b"></div><div class="dotmap"><i data-pin="37.4,-122.1" data-label="Mountain View" data-c="0"></i></div>')
    assert x.startswith("<h2>A</h2>") and x.count('data-asset="a"') == 2 and 'style="left:16.08%;top:' in x and "<b>Mountain View</b>" in x and 'class="pin-l"' in x
    g = kit.expand('<div class="growth" data-c="0"><div class="mark card" data-at="30" data-c="0">2012</div><div class="mark below" data-at="80">2026</div></div>')
    assert "left:30.0%;bottom:" in g and "left:80.0%;top:" in g and "cqh" in g and kit.expand("<div class='card'>x</div>") == "<div class='card'>x</div>"
    lon, lat = kit.spot(0, 0); assert lon == 50 and 50 < lat < 65


def test_a_dot_map_line_gives_the_designer_exact_pins(monkeypatch):
    monkeypatch.setattr(maps, "_geocode", lambda p: {"name": p, "lat": 12.97, "lon": 77.59, "box": [0, 0, 0, 0]}); fake = FakeClaude(); monkeypatch.setattr(ai, "structured", fake)
    design.design(script.parse("Title: T\n## A\nMap: dots: Bangalore, India\nSay: One.\n"), config.brand(), polish=False)
    assert 'data-pin="12.97,77.59" data-label="Bangalore, India"' in fake.requests[0]["text"] and not media.listing()


T = "Title: T\nPresenter: Rex, left, large\nVoice: Rex = Puppy\n## A\nFeel: playful\nSay: One here.\nSay: Two here.\nRex say: Hi there.\n## B\nSay: Three here.\n"


def rex(tmp_path, monkeypatch):
    monkeypatch.setattr(media, "MEDIA", tmp_path / "m"); it = sprite("Rex", "Rex"); c = clip("laugh"); media.update(it["id"], actions={"laugh": c["id"]}) if False else None
    items = media.listing(); next(i for i in items if i["id"] == it["id"])["actions"] = {"laugh": c["id"]}; media._save(items); return it


def test_the_presenter_is_on_every_slide_reacts_and_talks(tmp_path, monkeypatch):
    it = rex(tmp_path, monkeypatch); m = script.parse(T); assert script.presenter_of(m) == ("Rex", "right", 320, False) and script.presenter_of(script.parse(T.replace("large", "close-up"))) == ("Rex", "right", 312, True)
    body = '<h2 class="t-heading" data-c="0">A</h2>'; page = compose.assemble(m, config.brand(), [("a", body), ("b", body + f'<img data-asset="{it["id"]}" alt="Rex" data-c="0">')])
    assert page.count("h2m-presenter right") == 1 and 'data-away="s2"' in page and '["Rex", "laugh", "along"]' in page and not [x for x in compose.check_detailed(page, m) if "Rex" in x[1]]
    def run(pg):
        out = [pg.evaluate("__html2mp4.actors()")]
        for si in (0, 1): pg.evaluate(f"__html2mp4.show({si},0,{si * 5},0)"); pg.evaluate(f"__html2mp4.frame({si * 5 + 2})"); out.append(pg.evaluate("+getComputedStyle(document.querySelector('.h2m-presenter')).opacity"))
        pg.evaluate("__html2mp4.show(0,1,10,0)"); pg.evaluate("__html2mp4.frame(10.2, '', ['Rex','laugh','clip',0.2,0.5])"); out.append(pg.evaluate("!!document.querySelector('.h2m-presenter video.on')")); return out
    assert opened(tmp_path, page, ["s1", "s2"], run) == [[["Rex"], ["Rex"]], 1, 0, True]
    plain = compose.assemble(script.parse(T.replace("Presenter: Rex, left, large\n", "")), config.brand(), [("a", body), ("b", body)]); a = cli.np.zeros(cli.TTS_SR, "float32")
    tl = [cli.build_timeline(s := cli.load_scenes(x), [[a] * len(q["chunks"]) for q in s], [{} for _ in s])[2] for x in (page, plain)]; assert tl[0] == tl[1]        # nothing waits for a reaction


def test_the_designer_leaves_the_presenter_and_their_corner_alone(tmp_path, monkeypatch):
    rex(tmp_path, monkeypatch); fake = FakeClaude(); monkeypatch.setattr(ai, "structured", fake)
    r = design.design(script.parse(T), config.brand(), polish=False); t = fake.requests[0]["text"]
    assert "Rex presents this whole video" in t and "standing in the bottom-right corner" in t and "836x560" in t and "show it with" not in t and not [i for i in r["issues"] if i.kind == "character"]


def test_the_background_lives_unless_it_is_asked_not_to():
    m = script.parse("Title: T\n## A\nSay: One.\n"); page = lambda **k: compose.assemble(m, config.brand(), [("a", "<p>x</p>")], **k)
    assert 'class="h2m-living"' in page() and 'class="h2m-living"' not in page(motion="calm"); config.set_background("still"); assert 'class="h2m-living"' not in page()


SAYS = ["We have a number and a product line for you.", "Then the end comes."]
INNER = '<h2 data-c="0">Title</h2><div class="card" data-c="0" data-cue="product line"><b>Products</b></div><svg aria-label="Arrow" data-c="1" data-d="0.2"></svg>'


def test_timing_is_read_and_moved_exactly():
    p = compose.timed_parts(INNER, SAYS); assert [(x["c"], x["word"], x["text"]) for x in p] == [(0, None, "Title"), (0, 6, "Products"), (1, None, "Arrow")]
    new = compose.retime(INNER, SAYS, {1: {"c": 0, "word": 5}, 2: {"c": 0, "word": 3}}); q = compose.timed_parts(new, SAYS)
    assert [(x["c"], x["word"]) for x in q] == [(0, None), (0, 5), (0, 3)] and 'data-cue="a product" data-exact' in new and 'data-d="0.2"' in new and new.count("<b>Products</b>") == 1
    assert compose.timed_parts(compose.retime(new, SAYS, {1: {"c": 1, "word": None}}), SAYS)[1]["word"] is None
    with pytest.raises(ValueError): compose.retime(INNER, SAYS, {0: {"c": 9}})


def test_locks_and_timing_through_the_studio(client, monkeypatch):
    config.set_api_key("sk-ant-test-key-1234567890"); fake = FakeClaude(); monkeypatch.setattr(ai, "structured", fake)
    text = "Title: T\n## A\nSay: One is here now.\n## B\nSay: Two is here now.\n"
    r = client.post("/api/write/generate", json={"script": text, "mode": "design"}).json(); j = wait(client, r["job"], 240); assert j["status"] == "done", j.get("error"); pid = r["project"]
    assert client.put(f"/api/projects/{pid}/slides/s1/lock", json={"locked": True}).json() == {"locked": True} and client.get(f"/api/projects/{pid}").json()["locks"] == ["s1"]
    n = len(fake.requests); edited = text.replace("One is here", "One was here")
    r = client.put(f"/api/projects/{pid}/script", json={"script": edited}); assert r.status_code == 409 and "“A” is locked" in r.json()["detail"] and len(fake.requests) == n
    assert client.get(f"/api/projects/{pid}").json()["designed_script"] == text                                              # nothing was half done
    assert client.post(f"/api/projects/{pid}/revise", json={"feedback": "bigger", "scope": ["s1"]}).status_code == 409
    before = projects.slides(pid)["s1"]; j = wait(client, client.post(f"/api/projects/{pid}/revise", json={"feedback": "bigger", "scope": []}).json()["job"], 240); assert j["status"] == "done", j.get("error")
    assert projects.slides(pid)["s1"] == before and any("only for the slides that need to change, from: s2" in x["text"] for x in fake.requests)
    t = client.get(f"/api/projects/{pid}/slides/s2/timing").json(); assert t["say"] == ["Two is here now."] and t["parts"]; n, v = len(fake.requests), client.get(f"/api/projects/{pid}").json()["current"]
    last = t["parts"][-1]["i"]; r = client.put(f"/api/projects/{pid}/slides/s2/timing", json={"changes": {last: {"c": 0, "word": 2}}}); assert r.status_code == 200, r.text
    assert r.json()["version"] == v + 1 and client.get(f"/api/projects/{pid}/slides/s2/timing").json()["parts"][last]["word"] == 2 and len(fake.requests) == n
    assert client.post("/api/write/parse", json={"script": text.replace("Two is", "Two was"), "project_id": pid}).json()["redesigns"] == 1


def test_an_illustration_is_drawn_into_the_library_and_kept_safe():
    use = type("U", (), {"input_tokens": 1, "output_tokens": 1})(); svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 480 480"><circle cx="240" cy="240" r="200" fill="#04D1FF"/></svg>'
    seen = {}; call = lambda system, content, schema, **k: (seen.update(t=content), ({"svg": "Here: " + svg, "alt": "a shield"}, use))[1]
    it, _ = illustrate.draw("a shield with a tick, for trust", call=call); assert it["name"] == "Shield with a tick" and it["kind"] == "icon" and it["format"] == "svg" and "Palette: #" in seen["t"]
    with pytest.raises(media.MediaError): illustrate.draw("bad", call=lambda *a, **k: ({"svg": svg.replace("<circle", "<script>x</script><circle"), "alt": "x"}, use))


def test_what_is_hidden_is_found(tmp_path, monkeypatch):
    from html2mp4 import verify, watch
    rex(tmp_path, monkeypatch); m = script.parse("Title: T\nPresenter: Rex\n## A\nSay: One here.\n"); H = '<h2 class="t-heading" data-c="0">A</h2>'
    behind = H + '<div style="position:relative;height:300px"><p class="t-body" data-c="0" style="position:absolute;top:60px;left:40px">Hidden words</p><div class="card" data-c="0" style="position:absolute;top:20px;left:0;width:400px;height:160px"></div></div>'
    said = lambda inner: [i.message for i in verify.inspect(compose.assemble(m, config.brand(), [("a", inner)]), m)["issues"] if "hidden behind" in i.message]
    assert said(behind) and "Hidden words" in said(behind)[0] and not said(H + '<div class="card" data-c="0"><p class="t-body">Seen words</p></div>')
    strip = '<div class="ticker" data-c="0" style="margin-top:%dpx"><svg width="300" height="40" aria-label="x"></svg></div>'
    over = lambda top: [i.message for i in watch.watch(compose.assemble(m, config.brand(), [("a", H + strip % top)]), m)["issues"] if i.kind == "presenter"]
    assert not over(430) and not over(60)                               # the body area ends before the presenter: nothing of a slide can be under them


def test_a_character_that_only_speaks_on_the_title_slide_stands_beside_the_title(tmp_path, monkeypatch):
    rex(tmp_path, monkeypatch); m = script.parse("Title: T\nSay: Hi.\nRex say: Hello.\n## A\nSay: One.\n"); page = compose.assemble(m, config.brand(), [("a", "<p>x</p>")])
    x = opened(tmp_path, page, ["s0", "s1"], lambda pg: (pg.evaluate("__html2mp4.show(0,0,0,0)"), pg.evaluate("__html2mp4.frame(5)"), pg.evaluate("document.querySelector('.title-actor').getBoundingClientRect().left"))[2]); assert x > 700


def test_a_character_is_never_on_the_left(tmp_path, monkeypatch):
    from html2mp4 import watch
    it = rex(tmp_path, monkeypatch); m = script.parse("Title: T\nCompanion: Rex\n## A\nSay: One here.\n"); page = compose.assemble(m, config.brand(), [("a", "<p>x</p>")])
    x = lambda h: opened(tmp_path, h, ["s1"], lambda pg: (pg.evaluate("__html2mp4.show(0,0,0,0)"), pg.evaluate("__html2mp4.frame(3)"), pg.evaluate("[document.querySelector('.h2m-companion').getBoundingClientRect().left, document.querySelector('.slide-foot').lastElementChild.getBoundingClientRect().left]"))[2])
    assert x(page)[0] > 1100
    old = page.replace("right:12px;bottom:10px;width:92px;z-index:3} .h2m-companion > *{width:100%}\n.slide:has(> .h2m-companion) .slide-foot{flex-direction:row-reverse}", "left:12px;bottom:10px;width:92px;z-index:3} .h2m-companion > *{width:100%}")
    assert old != page and x(old)[0] < 20 and x(compose.refresh_media(old))[0] > 1100                      # a module made before is put right when it is shown or made into a video
    m = script.parse("Title: T\nVoice: Rex = Puppy\n## A\nRex say: One here.\n"); on = lambda css: [i.kind for i in watch.watch(compose.assemble(m, config.brand(), [("a", f'<img data-asset="{it["id"]}" alt="Rex" data-c="0" style="width:300px;margin-left:{css}px">')]), m)["issues"]]
    assert "facing" in on(0) and "facing" not in on(780)


def test_there_is_only_one_of_a_character_on_a_slide(tmp_path, monkeypatch):
    import io
    from PIL import Image
    rex(tmp_path, monkeypatch); b = io.BytesIO(); Image.new("RGBA", (40, 40), (9, 9, 9, 99)).save(b, "PNG"); pose = media.add(b.getvalue(), "p.png", name="Rex waving", kind="mascot")
    m = script.parse("Title: T\nCompanion: Rex\n## A\nSay: One.\n## B\nSay: Two.\n"); page = compose.assemble(m, config.brand(), [("a", f'<img data-asset="{pose["id"]}" alt="" data-c="0">'), ("b", "<p>x</p>")])
    assert page.count('<div class="h2m-companion">') == 1 and page.index('id="s2"') < page.index('<div class="h2m-companion">')


def test_never_two_of_a_character_at_once_whatever_is_on_the_slide(tmp_path, monkeypatch):
    import io
    from PIL import Image
    from html2mp4 import verify
    it = rex(tmp_path, monkeypatch); b = io.BytesIO(); Image.new("RGBA", (40, 40), (9, 9, 9, 255)).save(b, "PNG"); pose = media.add(b.getvalue(), "p.png", name="Rex waving", kind="mascot"); other = media.add(b.getvalue(), "q.png", name="T-Rexes", kind="photo")
    b2 = io.BytesIO(); Image.new("RGB", (40, 40), (9, 9, 9)).save(b2, "PNG"); media.add(b2.getvalue(), "s.png", name="Rex product screen", kind="other")
    c = io.BytesIO(); Image.new("RGBA", (40, 40), (9, 9, 9, 99)).save(c, "PNG"); filed = media.add(c.getvalue(), "r.png", name="Rex (sitting)", kind="other")
    assert media.get(filed["id"])["transparent"] and compose.characters_in() == {it["id"]: "Rex", pose["id"]: "Rex", filed["id"]: "Rex"} and other
    img = lambda i, c, w: f'<img data-asset="{i}" alt="" data-c="{c}" style="width:{w}px">'; inner = img(it["id"], 0, 120) + img(pose["id"], 1, 300)
    VIS = "[...document.querySelectorAll('#s1 [data-who]')].filter(e => !e.parentElement.closest('[data-who]') && !e.closest('[data-c]:not(.on)') && getComputedStyle(e).visibility === 'visible').length + [...document.querySelectorAll('.h2m-presenter:not(.away)')].length"
    for head in ("", "Companion: Rex\n", "Presenter: Rex\n"):
        m = script.parse(f"Title: T\n{head}## A\nSay: One.\nSay: Two.\n"); page = compose.assemble(m, config.brand(), [("a", inner)])
        for h in (page, compose.refresh_media(page.replace(' data-who="Rex"', ""))):                          # a page made before this rule too
            assert opened(tmp_path, h, ["s1"], lambda pg: [(pg.evaluate(f"__html2mp4.show(0,{c},{c * 5},0)"), pg.evaluate(f"__html2mp4.frame({c * 5 + 3})"), pg.evaluate(VIS))[2] for c in (0, 1)]) == [1, 1], head
    assert [i.severity for i in verify.inspect(page, m)["issues"] if i.kind == "twice"] == ["error"]


def test_there_are_not_two_even_while_the_slides_change(tmp_path, monkeypatch):
    rex(tmp_path, monkeypatch); m = script.parse("Title: T\nCompanion: Rex\n## A\nSay: One.\n## B\nSay: Two.\n"); page = compose.assemble(m, config.brand(), [("a", "<p>x</p>"), ("b", "<p>y</p>")])
    SEEN = "[...document.querySelectorAll('.h2m-companion [data-who]')].filter(e => !e.parentElement.closest('[data-who]') && getComputedStyle(e).visibility === 'visible').length"
    def run(pg):
        pg.evaluate("__html2mp4.show(0,0,0,0)"); pg.evaluate("__html2mp4.frame(3)"); out = [pg.evaluate(SEEN)]; pg.evaluate("__html2mp4.show(1,0,5,0)")
        for k in (0, .1, .3, 2): pg.evaluate(f"__html2mp4.frame({5 + k})"); out.append(pg.evaluate(SEEN))
        pg.evaluate("__html2mp4.show(0,0,9,0)"); pg.evaluate("__html2mp4.frame(12)"); return out + [pg.evaluate(SEEN)]
    assert opened(tmp_path, page, ["s1", "s2"], run) == [1] * 6


def opened(tmp_path, page, ids, run):
    from playwright.sync_api import sync_playwright
    f = tmp_path / "m.html"; f.write_text(page)
    with sync_playwright() as p:
        b, pg = cli.open_page(p, f, 1280); pg.evaluate(cli.PAGE_JS, ids); pg.evaluate("__html2mp4.reset()")
        try: return run(pg)
        finally: b.close()


def test_the_picture_fades_to_the_slide_background_at_the_end(tmp_path):
    m = script.parse("Title: T\n## A\nSay: One.\n"); page = compose.assemble(m, config.brand(), [("a", '<h2 data-c="0">One</h2>')])
    SEEN = "(() => { const c = document.getElementById('h2m-leave'), s = document.getElementById('stage'); return c ? [+getComputedStyle(c).opacity, getComputedStyle(c).backgroundColor === getComputedStyle(s).backgroundColor, c.parentElement === s, c === s.lastElementChild] : null; })()"
    def run(pg):
        pg.evaluate("__html2mp4.show(0,0,0,0)"); pg.evaluate("__html2mp4.frame(3)"); out = [pg.evaluate(SEEN)]
        for o in (0.5, 1): pg.evaluate(f"__html2mp4.leave({o})"); out.append(pg.evaluate(SEEN))
        return out
    got = opened(tmp_path, page, ["s1"], run)
    assert got[0] is None and got[1] == [0.5, True, True, True] and got[2] == [1, True, True, True]               # nothing until the ending; then the stage's own colour, over everything
