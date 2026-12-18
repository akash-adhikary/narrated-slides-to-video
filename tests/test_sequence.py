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


# ---------------------------------------------------------------- a gesture goes with the line; a finished sentence before a pause is voiced on its own
def test_a_wave_goes_with_the_hello_and_other_actions_come_first():
    one = np.ones(cli.TTS_SR, np.float32)
    def run(act, *how):
        sc = [{"id": "s1", "chunks": ["Hi there!", "More."], "who": {0: "Spotter", 1: "Spotter"}, "acts": {0: [("Spotter", act, "clip", 2.0, *how)]}}]
        acts = []; _, clips, _ = cli.build_timeline(sc, [[one, one]], [{}], acts_out=acts); return acts[0], clips
    a, clips = run("wave"); assert abs(clips[0][0] - a[0] - cli.TOGETHER_LEAD) < 0.01 and clips[1][0] >= a[1]                # said as the paw is up; the next line waits for it to come down
    a, clips = run("laugh"); assert clips[0][0] >= a[1]
    a, clips = run("laugh", "with"); assert clips[0][0] < a[1]
    a, clips = run("wave", "first"); assert clips[0][0] >= a[1]
    from html2mp4.compose import PLAYER_JS; from html2mp4.media import TOGETHER
    assert all(f"'{x}'" in PLAYER_JS.split("TOGETHER = [")[1].split("]")[0] for x in TOGETHER)                              # the player has the same list


def test_a_question_before_a_pause_is_voiced_by_itself(tmp_path, monkeypatch):
    import json, soundfile as sf
    sc = {"id": "s1", "chunks": ["Ready? By the end, yes."], "delivery": {0: script.parse_delivery("at=1:2")}}
    assert cli.voiced(sc, 0, "af_heart") == f"Ready? {cli.PART}By the end, yes." and cli.voiced(sc, 0, "gg:Puck") == sc["chunks"][0]
    assert cli.voiced({**sc, "delivery": {0: script.parse_delivery("at=2:1")}}, 0, "af_heart") == sc["chunks"][0]              # a pause in the middle of a phrase: one reading
    said = []
    class R:
        def __init__(self, t): self.audio = np.ones(cli.TTS_SR // 2, np.float32) * 0.2; self.tokens = []; said.append(t)
    monkeypatch.setattr(cli, "kokoro_pipeline", lambda lang: lambda text, **k: [R(text)])
    audio = cli.synthesize([sc], "af_heart", 0.9, tmp_path); cut = cli.sentence_cuts([sc], audio, cli.word_times([sc], "af_heart", 0.9, tmp_path))
    assert said == ["Ready?", "By the end, yes."] and abs(cut[(0, 0)][0][0] - 0.62) < 0.06


def test_the_mouth_travels_through_neighbouring_pictures():
    jaw = [-1, 0.8, 0.3, 0.0, 0.0, 0.0, 0.4, 0.9, 1.0, -1]; lv = [0.0] * 9 + [1.0] * 9 + [0.0] * 12
    p = cli.mouth_path(lv, jaw)
    assert all(0 < k < 9 for k in p) and max(abs(a - b) for a, b in zip(p, p[1:])) <= 2
    assert all(jaw[k] == 0 for k in p[:9]) and max(jaw[k] for k in p[9:18]) >= 0.8 and jaw[p[-1]] == 0 and len(set(p[:9])) > 1   # shut, but he keeps moving
    assert cli.mouth_path(lv, [-1] * 5) is None


def test_a_shared_module_brings_its_pictures(tmp_path, monkeypatch):
    import base64, io
    from PIL import Image
    from html2mp4 import media
    monkeypatch.setattr(media, "MEDIA", tmp_path); b = io.BytesIO(); Image.new("RGB", (40, 30), (200, 10, 10)).save(b, "PNG"); u = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
    page = f'<img class="x" src="{u}" alt="The founders" data-asset="co-founders-photo" draggable="false"><img src="{u}" data-asset="../evil">'
    got = media.adopt_from_page(page, ["Co-founders photo"])
    assert [(i["id"], i["name"], i["description"]) for i in got] == [("co-founders-photo", "Co-founders photo", "The founders")] and media.adopt_from_page(page) == []


def test_things_hidden_in_a_row_leave_together(tmp_path):
    from html2mp4 import cli, compose, config, script
    import numpy as np
    m = script.parse("Title: T\n## A\nSay: One.\nHide: photo a\nHide: photo b\nHide: photo c\nShow now: the map\nSay: Two.\n")
    scenes = cli.load_scenes(compose.basic_module(m, config.brand()))
    secs = [x[3] for s in scenes for lst in (s.get("acts") or {}).values() for x in lst]
    assert secs == [0.12, 0.12, 0.5, 0.5]                              # the last one leaves before the map comes


def test_what_applying_redesigns_is_worked_out_from_the_script():
    from html2mp4 import studio
    a = "Title: T\n## A\nSay: One.\nShow now: the map\nSay: Two.\n## B\nSay: Three.\n"
    assert studio.redesigned_by(a, a.replace("Show now: the map\nSay: Two.", "Say: Two.\nShow now: the map"), []) == []      # moved: free
    assert studio.redesigned_by(a, a.replace("Say: Three.", "Say: Three.\nShow now: a quote"), []) == ["s2"]                 # a new name isn't
    assert studio.redesigned_by(a, a, [{"slides": ["s1"], "request": "x"}]) == ["s1"] and studio.redesigned_by(a, a, [{"slides": [], "request": "x"}]) is None


def test_a_line_breathes_at_its_own_punctuation_without_being_voiced_again():
    """“Hey you! Interview on the calendar?” A reader stops at the “!”; a voice hardly does. The sound gets the breath; the words sent to the voice don't change."""
    from html2mp4 import cli
    import numpy as np
    assert cli.breaths("Hey you! Interview on the calendar? Thought so.") == [(2, 0.45, True), (6, 0.45, True)]
    assert cli.breaths("Step one: know the role, e.g. the job. At 3:30 it was 2.5 times.") == [(2, 0.32, True), (8, 0.4, True)]
    sc = {"chunks": ["Hey you! Interview on the calendar? Thought so."], "delivery": {0: {"at": [(6, 0.6)]}}}
    assert cli.pauses(sc, 0) == [(2, 0.45, True), (6, 0.6, False)] and cli.voiced(sc, 0, "af_heart") == sc["chunks"][0].replace("Thought", cli.PART + "Thought")
    sr = cli.TTS_SR; a = np.concatenate([np.full(int(sr * .4), .3, "float32"), np.zeros(int(sr * .02), "float32"), np.full(int(sr * .5), .3, "float32"), np.zeros(int(sr * .3), "float32"), np.full(int(sr * .4), .3, "float32")])
    words = [["hey", 0], ["you", .2], ["interview", .42], ["on", .6], ["the", .7], ["calendar", .8], ["thought", 1.22], ["so", 1.4]]
    got = cli.pause_cuts(sc["chunks"][0], cli.pauses(sc, 0), a, words)
    assert [k for *_, k in got] == [2, 6] and 0.38 < got[0][1] <= 0.45 and got[1][1] == 0.6           # topped up where the voice ran on; a written pause is kept as it is


def test_a_breath_never_doubles_a_pause_the_voice_already_made_near_it():
    """Word times can run early (Groq's do): a pause the voice made just after where they say must still be found, and nothing added."""
    from html2mp4 import cli
    import numpy as np
    sr = cli.TTS_SR; a = np.concatenate([np.full(int(sr * .6), .3, "float32"), np.zeros(int(sr * .4), "float32"), np.full(int(sr * .6), .3, "float32")])
    text = "Hey you! Interview now."; words = [["hey", 0], ["you", .3], ["interview", .6], ["now", 1.3]]      # (interview really starts at 1.0)
    assert cli.pause_cuts(text, cli.pauses({"chunks": [text]}, 0), a, words) == []
