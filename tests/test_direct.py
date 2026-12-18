"""Directing the narration: feelings, stressed words, readings of several sentences together, and hearing one slide."""
import json, types
import numpy as np
import pytest
from fastapi.testclient import TestClient
from html2mp4 import ai, chat, cli, compose, config, direct, groqvoice, script, studio

S = "Title: T\nSay: Hi.\n\n## One\nShow: A · B\nSay: It was hard.\nSay: Not any more.\n\n## Two\nNote: big\nSay: Facts matter.\n"
M = "Title: T\nFeel: warm, a welcome\nSay: Hi.\n\n## One\nFeel: thoughtful\nShow: A · B\nSay: It was *hard*.\nSay: [pause 1s] [excited] Not any more.\n\n## Two\nFeel: proud\nNote: big\nSay: [slow] *Facts* matter.\n"


def test_a_feeling_colours_every_line_without_a_tone_of_its_own():
    m = script.parse(M); sc = cli.load_scenes(compose.basic_module(m, config.brand()))
    assert (m.feel, [s.feel for s in m.slides]) == ("warm, a welcome", ["thoughtful", "proud"])
    v = lambda si, ci, voice="gq:hannah": cli.voice_tone(cli.chunk_voice(sc[si], ci, voice))
    assert v(0, 0) == ["warm"] and v(1, 0) == ["thoughtful"] and v(1, 1) == ["excited"] and v(2, 0) == ["proud"] and v(1, 0, "af_heart") == []
    plain = cli.load_scenes(compose.basic_module(script.parse(S), config.brand())); assert cli.chunk_voice(plain[1], 0, "gq:hannah") == "gq:hannah"         # no Feel: nothing is voiced again
    assert script.feel_tone("a quiet, steady pride") == ["calm"] and script.feel_tone("zebra") == [] and "zebra" in script.hints(script.parse(S.replace("## One", "## One\nFeel: zebra")))[0]["message"]
    assert studio.align_slides(S, M) == ({"s1": "s1", "s2": "s2"}, []) and {r["kind"] for r in chat.diff(S, M)} == {"timing"}                                  # heard, not seen: no redesign
    assert script.parse("T\nFeel: calm\nScene 1: A\nFeel: proud\nHello there.\n").slides[0].feel == "proud"


def test_a_stressed_word_is_heard_not_shown():
    m = script.parse("Title: T\n## A\nSay: The *facts* are here, and *two words* too.\nSay: 5 * 3 * 2 and **b**.\n").slides[0]
    assert m.say == ["The facts are here, and two words too.", "5 * 3 * 2 and **b**."] and script.parse_delivery(m.delivery[0]) == {"stress": [1, 5, 6]}
    sc = {"chunks": m.say, "delivery": {0: script.parse_delivery(m.delivery[0])}}; t = cli.voiced(sc, 0, "gq:hannah")
    assert cli.stressed_for(t, "groq") == "The FACTS are here, and TWO WORDS too." and cli.stressed_for(t, "local") == cli.plain(t) == m.say[0]
    a = np.ones(cli.TTS_SR, np.float32) * 0.3; b = cli.lift(a, [("one", 0.0), ("two", 0.5)], f"one {cli.STRESSED}two{cli.STRESSED}")
    assert b[: cli.TTS_SR // 3].max() == pytest.approx(0.3) and b[int(cli.TTS_SR * 0.75)] > 0.4


def test_the_direction_never_changes_a_word():
    new, back = direct.merge(S, M); assert new == M and back == 0 and direct.same_words(S, new)
    again, _ = direct.merge(M, M.replace("Feel: proud", "Feel: calm")); assert again == M.replace("Feel: proud", "Feel: calm")                                      # directed again: the feelings are replaced, not doubled
    cheeky, back = direct.merge(S, M.replace("It was *hard*.", "It was *really* hard.").replace("Show: A · B", "Show: A · B · C"))
    assert back == 2 and "Say: It was hard.\n" in cheeky and "Show: A · B\n" in cheeky and "*Facts*" in cheeky and direct.same_words(S, cheeky)                    # those lines are put back, the rest is kept
    scenes = "My title\n\nScene 1: Start\nOn screen: a map\nHello there. Welcome in.\n"
    got, _ = direct.merge(scenes, "My title\nFeel: warm\n\nScene 1: Start\nFeel: curious\nOn screen: a map\n[curious] Hello there. Welcome *in*.\n")
    assert direct.same_words(scenes, got) and script.parse(got).slides[0].feel == "curious" and script.parse(got).feel == "warm"


def test_a_direction_that_cannot_be_used_is_asked_for_again(monkeypatch):
    answers = [S, M]; asked = []
    monkeypatch.setattr(ai, "structured", lambda *a, messages=None, **k: (asked.append(messages) or {"script": answers.pop(0), "story": "Warm."}, types.SimpleNamespace(input_tokens=1, output_tokens=1)))
    r = direct.direct(S, "softly"); assert r["script"] == M and r["marked"] == 3 and r["lines"] == 4 and "softly" in asked[0][0]["content"] and "missing" in asked[1][-1]["content"]


def test_groq_reads_short_sentences_together_and_falls_back_one_by_one(tmp_path, monkeypatch):
    from html2mp4 import align
    sent = []; one = np.ones(cli.TTS_SR, np.float32) * 0.2
    monkeypatch.setattr(groqvoice, "_say", lambda t, v: sent.append(t) or one); monkeypatch.setattr(cli, "_local_reading", lambda texts, male: texts)
    monkeypatch.setattr(align, "align", lambda a, l, sr: [{"ok": i != 1, "start": 0.1 * i, "end": 0.1 * i + 0.1, "words": [("x", 0.0)]} for i in range(len(l))])
    sc = {"id": "s1", "feel": "proud", "chunks": ["One thing.", "Two things.", "Three things.", "x" * 190 + "."], "delivery": {2: {"tone": ["excited"]}}}
    audio = cli.synthesize([sc], "gq:hannah", 0.9, tmp_path)
    assert sent[0] == "[proud] One thing. Two things. [excited] Three things." and len(audio[0]) == 4                                 # the feeling is said once, not at every line
    assert sent[1] == "[proud] Two things." and all(len(t) <= groqvoice.MAX_CHARS for t in sent)                                     # the one the match wasn't sure of, by itself
    n = len(sent); cli.synthesize([sc], "gq:hannah", 0.9, tmp_path); assert len(sent) == n                                           # kept: nothing is asked for twice


def test_one_slide_can_be_heard(monkeypatch, tmp_path):
    import time
    c = TestClient(studio.app); monkeypatch.setattr(studio, "PREVIEWS", tmp_path); monkeypatch.setattr(config, "narrator_voice", lambda: "af_heart"); got = []
    monkeypatch.setattr(cli, "synthesize", lambda scenes, *a, **k: got.append(scenes) or [[np.ones(cli.TTS_SR // 2, np.float32) * 0.1 for _ in s["chunks"]] for s in scenes]); monkeypatch.setattr(cli, "word_times", lambda scenes, *a: [[[] for _ in s["chunks"]] for s in scenes])
    j = c.post("/api/write/hear", json={"script": M, "slide": "s1"}).json()
    for _ in range(100):
        s = c.get(f"/api/write/hear/{j['id']}").json()
        if s["status"] != "running": break
        time.sleep(0.1)
    assert s["status"] == "done" and s["title"] == "One" and s["seconds"] > 2 and [x["id"] for x in got[0]] == ["s1"]                # one slide only, with its pause
    assert c.get(f"/api/write/hear/{j['id']}/audio").headers["content-type"] == "audio/mp4" and c.post("/api/write/hear", json={"script": M, "slide": "s9"}).status_code == 404


def _broken(): a = (np.random.default_rng(1).normal(0, 0.1, cli.TTS_SR * 2)).astype(np.float32); [a.__setitem__(slice(k, k + 3088), 0) for k in range(4096, 40000, 5760)]; return a


def test_a_recording_groq_sent_with_pieces_missing_is_asked_for_again(monkeypatch):
    whole = np.random.default_rng(2).normal(0, 0.1, cli.TTS_SR * 2).astype(np.float32); pause = whole.copy(); pause[20000:26000] = 0; pause[30000:33400] = 0; pause[38000:40500] = 0
    assert groqvoice.lost(whole) == 0 == groqvoice.lost(pause) == groqvoice.lost(np.r_[np.zeros(9000), whole, np.zeros(9000)]) and groqvoice.lost(_broken()) > 0.7      # real pauses, however silent, aren't damage
    odd = whole.copy(); [odd.__setitem__(slice(k, k + 2222), 0) for k in (5000, 15000, 25000)]; assert groqvoice.lost(odd) > 0.2                        # a size never seen before, repeated
    takes = [_broken(), _broken(), whole]; monkeypatch.setattr(groqvoice, "_once", lambda t, v: takes.pop(0)); assert groqvoice._say("Hi.", "hannah") is whole and not takes
    worse = _broken(); worse[43000:46088] = 0; takes = [worse, b := _broken(), worse, worse]; assert groqvoice._say("Hi.", "hannah") is b                 # never whole: the best one
    def once(t, v, got=[_broken()]):
        if got: return got.pop()
        raise groqvoice.GroqVoiceError("used up", fatal=True)
    monkeypatch.setattr(groqvoice, "_once", once); assert groqvoice.lost(groqvoice._say("Hi.", "hannah")) > 0


def test_a_damaged_recording_saved_earlier_is_voiced_again(tmp_path):
    import soundfile as sf
    f = cli.clip_path("Hi.", "gq:hannah", 0.9, tmp_path); sf.write(f, _broken(), cli.TTS_SR); assert cli._needs("Hi.", "gq:hannah", 0.9, tmp_path, None, False)
    f = cli.clip_path("Yo.", "gq:hannah", 0.9, tmp_path); sf.write(f, np.random.default_rng(3).normal(0, 0.1, 48000), cli.TTS_SR); assert not cli._needs("Yo.", "gq:hannah", 0.9, tmp_path, None, False)
    import json
    parts = [cli.clip_path(x, "gq:hannah", 0.9, tmp_path) for x in ("One.", "Two.")]; t = f"One. {cli.PART}Two."
    for x in [*parts, j := cli.clip_path(t, "gq:hannah", 0.9, tmp_path)]: sf.write(x, np.random.default_rng(4).normal(0, 0.1, 48000), cli.TTS_SR); x.with_suffix(".json").write_text(json.dumps([]))
    a = np.random.default_rng(4).normal(0, 0.1, 96000); a[9000:15000] = 0; a[50000:56000] = 0; sf.write(j, a, cli.TTS_SR); assert not cli._needs(t, "gq:hannah", 0.9, tmp_path, None, False)      # our own pauses
    sf.write(parts[1], _broken(), cli.TTS_SR); assert cli._needs(t, "gq:hannah", 0.9, tmp_path, None, False)


def test_a_video_made_with_recordings_replaced_since_is_not_already_made(tmp_path, monkeypatch):
    import soundfile as sf
    monkeypatch.setattr(cli, "CACHE", tmp_path / "c"); (tmp_path / "c" / "tts").mkdir(parents=True); (tmp_path / "v" / "narration").mkdir(parents=True); job = {"folder": str(tmp_path / "v")}
    good = np.random.default_rng(5).normal(0, 0.1, 48000); kept, now = tmp_path / "v" / "narration" / "gq-hannah_1.wav", tmp_path / "c" / "tts" / "gq-hannah_1.wav"
    sf.write(kept, good, cli.TTS_SR); assert not studio.voice_replaced(job) and not studio.voice_replaced({})
    sf.write(now, good, cli.TTS_SR); assert not studio.voice_replaced(job)
    sf.write(now, good * 0.5, cli.TTS_SR); assert studio.voice_replaced(job)
    now.unlink(); sf.write(kept.with_name("gq-hannah_2.wav"), _broken(), cli.TTS_SR); assert studio.voice_replaced(job)


def test_a_characters_own_voice_can_be_changed_a_little_and_actions_are_free(monkeypatch):
    from html2mp4 import media
    monkeypatch.setattr(media, "actor_voice", lambda n: "gq:daniel")
    T = "Title: T\n%sSpotter say: Hi.\n\n## A\nSay: Yes.\n%sSpotter say: Bye.\n"
    v = lambda line: compose.scenes_js(script.parse(T % (line, ""))).split("var voices = ")[1].split(";")[0]
    assert v("Voice: Spotter = same, pitch +2, pace 1.1\n") == '{"Spotter": "gq:daniel|2|1.1"}' and v("") == '{"Spotter": "gq:daniel"}' and "am_puck" in v("Voice: Spotter = Puppy\n")
    assert studio.align_slides(T % ("", ""), T % ("", "Spotter animate: spin\n")) == ({"s1": "s1"}, []) and [r["kind"] for r in chat.diff(T % ("", ""), T % ("", "Spotter animate: spin\n"))] == ["timing"]
    assert studio.align_slides("Title: T\n## A\nSay: Yes.\n", "Title: T\n## A\nSay: Yes.\nSpotter animate: wave\n")[1] == ["s1"]                     # he wasn't on that slide: it needs him drawn in
    assert chat.diff(T % ("", ""), T % ("Voice: Spotter = same, pitch +1\n", "")) == [{"slide": "s0", "title": "T", "kind": "timing"}]


TONE = np.sin(np.arange(2 * cli.TTS_SR) * 0.06).astype(np.float32)
def lufs(a): return cli.loudness(a, cli.TTS_SR, 0.1)


def test_every_line_is_brought_to_the_same_loudness_whoever_says_it():
    for voice in ("gq:daniel", "af_heart", "am_puck|6|1.1", "el:abc", "gg:Kore"):                                  # an online voice, or one on this computer
        soft, loud = cli.level(TONE * 0.05, voice), cli.level(TONE * 0.4, voice)
        assert lufs(soft) == pytest.approx(cli.LEVEL, abs=0.1) and lufs(loud) == pytest.approx(cli.LEVEL, abs=0.1), voice
        assert cli.level(soft, voice) is soft                                                                       # already there: left alone
    short = TONE[:cli.TTS_SR // 20] * 0.01; silent = np.zeros(cli.TTS_SR, np.float32)
    assert cli.level(short, "gq:daniel") is short and cli.level(silent, "gq:daniel") is silent                      # nothing to measure: left alone


def test_a_feeling_keeps_some_of_its_loudness_and_a_breath_is_not_made_a_shout():
    assert lufs(cli.level(TONE * 0.05, "gq:daniel|0|1|warm")) == pytest.approx(cli.LEVEL - cli.GIVE, abs=0.1)      # still a little softer
    assert lufs(cli.level(TONE * 0.6, "gq:daniel|0|1|excited")) == pytest.approx(cli.LEVEL + cli.GIVE, abs=0.1)    # and a little louder
    assert lufs(cli.level(TONE * 0.03, "gq:daniel|0|1|whispers")) < cli.LEVEL - 5                                  # a whisper stays a whisper
    faint = TONE * 0.002; assert lufs(cli.level(faint, "gq:daniel")) == pytest.approx(lufs(faint) + cli.MAX_LIFT, abs=0.1)   # lifted, but only so far
    assert np.abs(cli.level(np.r_[TONE * 0.01, np.float32(0.9)], "gq:daniel")).max() <= 0.971                      # never into clipping
