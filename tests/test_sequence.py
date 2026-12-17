"""The sequence of a slide: Show now / Hide / Highlight and a [pause] on its own line happen exactly where they are written."""
import numpy as np
import pytest
from html2mp4 import chat, cli, compose, config, script, studio, verify

S = """Title: T

## Charts
Show: Old way · New way
Say: Here is the old way.
Hide: Old way

[pause 2s]
Show now: New way
Highlight: New way
Say: And here is the new one.
Hide: New way
"""


def test_the_lines_are_read_in_order_and_a_pause_under_a_sentence_is_still_its_own():
    sl = script.parse(S).slides[0]
    assert script.beats(sl, waits=True) == [(1, "hide", "Old way"), (1, "wait", 2.0), (1, "show", "New way"), (1, "highlight", "New way"), (2, "hide", "New way")] and sl.cast() == []
    one = script.parse("Title: T\n## A\nSay: Hi.\n[pause 2s]\nSay: Yo.\n").slides[0]
    assert one.acts == [] and one.delivery == {0: "pause=2"}
    assert script.beats(script.parse("T\nScene 1: A\nHello there.\nShow now: chart\nBye now.\n").slides[0]) == [(1, "show", "chart")]
    for bad in ("Title: T\nHide: x\n## A\nSay: Hi.", "Title: T\n## A\nSay: Hi.\nHide:"):
        with pytest.raises(script.ScriptError): script.parse(bad)


def test_moving_a_beat_changes_the_timing_not_the_design():
    moved = S.replace("[pause 2s]", "[pause 4s]").replace("Hide: Old way\n\n", "\n") .replace("Show now: New way\n", "Hide: Old way\nShow now: New way\n")
    assert studio.align_slides(S, moved) == ({"s1": "s1"}, []) and [r["kind"] for r in chat.diff(S, moved)] == ["timing"]
    assert studio.align_slides(S, S.replace("Hide: New way\n", "Show now: A third\n"))[1] == ["s1"]                    # something new to draw


def _page(): m = script.parse(S); return m, compose.basic_module(m, config.DEFAULT_BRAND if hasattr(config, "DEFAULT_BRAND") else config.brand())


def test_the_video_keeps_the_order_and_the_silence():
    m, page = _page(); sc = cli.load_scenes(page); one = np.ones(cli.TTS_SR, np.float32)
    ev, clips, total = cli.build_timeline(sc, [[one, one]], [{}])
    states = [(round(e[0], 2), *e[2:]) for e in ev]
    assert [x[1:] for x in states] == [(0,), (0, 1), (0, 2), (0, 3), (1, 3), (1, 4)]
    hide, show = states[1][0], states[2][0]
    assert abs(show - hide - (0.5 + 2)) < 0.01 and clips[1][0] > show and states[-1][0] > clips[1][0] + 1 and total > states[-1][0]


def test_what_is_on_screen_follows_the_beats_in_the_renderer_and_the_checker(tmp_path):
    from playwright.sync_api import sync_playwright
    m, page = _page(); f = tmp_path / "p.html"; f.write_text(page)
    assert not compose.check_detailed(page, m)
    broken = page.replace('data-beat="new-way"', ""); assert any("New way" in msg for _, msg in compose.check_detailed(broken, m))
    assert verify.moments(m.slides[0], 2) == [(0, 0), (0, 1), (0, 2), (0, 3), (1, 3), (1, 4)]
    with sync_playwright() as p:
        b, pg = cli.open_page(p, f); pg.evaluate(cli.PAGE_JS, ["s1"]); pg.evaluate("__html2mp4.reset()")
        def on(ci, nb): pg.evaluate(f"__html2mp4.show(0,{ci},0,{nb})"); return pg.evaluate("[...document.querySelectorAll('[data-beat]')].map(e => [e.dataset.beat, e.classList.contains('on'), e.classList.contains('h2m-hi')])")
        assert on(0, 0) == [["old-way", True, False], ["new-way", False, False]]
        assert on(0, 1) == [["old-way", False, False], ["new-way", False, False]]
        assert on(1, 3) == [["old-way", False, False], ["new-way", True, True]] and on(1, 4)[1] == ["new-way", False, False]
        b.close()


def test_the_player_waits_and_shows_in_the_same_order(tmp_path):
    from playwright.sync_api import sync_playwright
    m, page = _page(); f = tmp_path / "p.html"; f.write_text(page)
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.add_init_script("Object.defineProperty(window, 'speechSynthesis', {value: undefined})")                         # no voices: paced by reading speed
        pg.goto(f.as_uri())
        log = pg.evaluate("""async () => { const o = [], t0 = performance.now(), st = () => [...document.querySelectorAll('[data-beat]')].map(e => +e.classList.contains('on')).join('') + (document.querySelector('#stage').classList.contains('speaking') ? ' talk' : '');
          document.querySelector('#play').click(); while (performance.now() - t0 < 14000) { const s = st(); if (!o.length || o[o.length - 1][0] !== s) o.push([s, (performance.now() - t0) / 1000]); await new Promise(r => setTimeout(r, 30)); } return o; }""")
        b.close()
    names = [x[0] for x in log]
    assert not errs and names == ["10 talk", "10", "00", "01", "01 talk", "01", "00"], log
    assert 2.3 < log[3][1] - log[2][1] < 3.0                                                                               # hide (half a second) + the two second silence
