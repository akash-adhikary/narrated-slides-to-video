"""Natural delivery: pauses, pace and tone written into a script; ElevenLabs voices with a Kokoro fallback; the upbeat music beds."""
import re
import base64, json

import numpy as np
import soundfile as sf
import pytest

from html2mp4 import cli, compose, config, elevenlabs, music, script


@pytest.fixture(autouse=True)
def own_config(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path / "cfg")
    monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "cfg" / "settings.json")
    for k in ("ELEVENLABS_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"): monkeypatch.delenv(k, raising=False)
    elevenlabs._VOICES["list"] = None


# ---------------------------------------------------------------- markers

def test_delivery_markers_are_taken_out_of_the_sentence():
    assert script.delivery("Where do we go next? [pause 1.5s]") == ("Where do we go next?", "pause=1.5")
    assert script.delivery("[pause] Next.") == ("Next.", "before=1")
    assert script.delivery("[excited] Here we go!") == ("Here we go!", "tone=excited")
    assert script.delivery("[slow] Take a breath [beat] and look.") == ("Take a breath and look.", "at=3:0.6;pace=0.86")
    assert script.delivery("[long pause] Ok.")[1] == "before=1.8"
    assert script.delivery("[pause 99s] Ok.")[1] == "before=10"                    # capped
    assert script.delivery("Data [sic] stays [Q3] as written.") == ("Data [sic] stays [Q3] as written.", "")   # unknown brackets are text
    assert script.parse_delivery("before=0.5;pause=2;pace=0.86;tone=excited,bogus") == {"before": 0.5, "pause": 2.0, "pace": 0.86, "tone": ["excited"]}


def test_a_marker_between_sentences_starts_the_next_one():
    assert script.split_sentences("So far so good. [pause] Where do we go next? [excited] Let us see!") == \
        ["So far so good.", "[pause] Where do we go next?", "[excited] Let us see!"]


def test_both_script_formats_keep_delivery_beside_clean_sentences():
    m = script.parse("Title: T\nSay: [warm] Welcome.\n## A\nSay: Where do we go next? [pause 2s]\nSay: [excited] Spotter knows!\n")
    assert m.intro == ["Welcome."] and m.intro_delivery == {0: "tone=warm"}
    assert m.slides[0].say == ["Where do we go next?", "Spotter knows!"] and m.slides[0].delivery == {0: "pause=2", 1: "tone=excited"}
    s = script.parse("T\nScene 1: Start\nOn screen: a map\nWhere do we go next? [pause] [slow] Let's find out.\n")
    assert s.slides[0].say == ["Where do we go next?", "Let's find out."] and s.slides[0].delivery == {1: "before=1;pace=0.86"}


def test_a_delivery_only_edit_does_not_redesign():
    from html2mp4 import studio
    old = "Title: T\n## A\nSay: Where do we go next?\nSay: Here.\n"
    new = "Title: T\n## A\nSay: Where do we go next? [pause 2s]\nSay: [excited] Here.\n"
    assert studio.changed_slides(old, new) == []


# ---------------------------------------------------------------- page and timeline

def page_for(text):
    m = script.parse(text)
    return m, f'<div id="stage"><div id="s0"></div><div id="s1"></div></div><script>{compose.scenes_js(m)}</script>'


def test_the_page_carries_delivery_and_the_renderer_reads_it():
    m, page = page_for("Title: T\nSay: Hi.\n## A\nSay: Where next? [pause 2s]\nSay: [excited] [slow] Here!\n")
    assert 'dl:{"0": "pause=2", "1": "pace=0.86;tone=excited"}' in compose.scenes_js(m)
    sc = cli.load_scenes(page)
    assert sc[1]["chunks"] == ["Where next?", "Here!"] and sc[1]["delivery"] == {0: {"pause": 2.0}, 1: {"pace": 0.86, "tone": ["excited"]}}
    assert "delivery" not in sc[0]


def test_pauses_follow_the_writing():
    sc = {"chunks": ["A statement.", "A question?", "Wow!", "And then…", "Next: this", "Told."], "delivery": {5: {"pause": 2.0}}}
    assert [cli.gap_after(sc, i) for i in range(6)] == [cli.CHUNK_GAP, 0.85, 0.55, 0.75, cli.CHUNK_GAP, 2.0]
    assert cli.gap_after({"chunks": ['He said "why?"']}, 0) == 0.85                 # a closing quote doesn't hide the question
    asked = lambda secs: cli.gap_after({"chunks": ["Where next?"], "delivery": {0: {"pause": secs}}}, 0)
    assert asked(0.5) == 0.85 and asked(0.85) == 0.85 and asked(1.5) == 1.5         # a written pause never shortens the one the narrator takes anyway
    assert "Math.max(g, parseFloat(d.pause) || 0)" in compose.PLAYER_JS             # (the page's player: the same)


def test_the_timeline_waits_where_the_script_says():
    sr = cli.TTS_SR
    one = np.zeros(sr, np.float32)                                                  # every sentence lasts 1 s
    scenes = [{"id": "s1", "chunks": ["Where next?", "Here."], "delivery": {1: {"before": 1.5}}}]
    events, clips, total = cli.build_timeline(scenes, [[one, one]], [{}])
    t0, t1 = clips[0][0], clips[1][0]
    assert abs((t1 - t0) - (1 + 0.85 + 1.5)) < 1e-6                               # question beat + the written pause
    plain = [{"id": "s1", "chunks": ["Statement.", "Here."]}]
    _, c2, _ = cli.build_timeline(plain, [[one, one]], [{}])
    assert abs((c2[1][0] - c2[0][0]) - (1 + cli.CHUNK_GAP)) < 1e-6                 # unchanged for plain sentences


def test_the_player_mirrors_the_pause_rule():
    js = compose.PLAYER_JS
    assert "function gapAfter(si, ci)" in js and "0.85" in js and "beforeOf(" in js


def test_pace_and_tone_reach_the_voice():
    sc = {"chunks": ["a", "b", "c"], "delivery": {1: {"pace": 0.86, "tone": ["excited"]}, 2: {"tone": ["warm"]}}}
    assert cli.chunk_voice(sc, 0, "af_heart") == "af_heart"
    assert cli.chunk_voice(sc, 1, "af_heart") == "af_heart|0|0.86"                  # Kokoro: pace only, the tone can't be acted on
    assert cli.chunk_voice(sc, 2, "af_heart") == "af_heart"
    assert cli.chunk_voice(sc, 1, "el:abcdefgh12") == "el:abcdefgh12|0|0.86|excited"
    assert cli.voice_tone("el:abcdefgh12|0|0.86|excited") == ["excited"] and cli.split_voice("el:abcdefgh12|0|0.86|excited") == ("el:abcdefgh12", 0.0, 0.86)


# ---------------------------------------------------------------- ElevenLabs

def fake_response(text, sr=24000):
    n = int(0.5 * sr)
    pcm = (np.sin(np.linspace(0, 400, n)) * 12000).astype("<i2").tobytes()
    chars = list(text)
    return {"audio_base64": base64.b64encode(pcm).decode(), "alignment": {"characters": chars,
            "character_start_times_seconds": [0.1 + 0.02 * i for i in range(len(chars))],
            "character_end_times_seconds": [0.12 + 0.02 * i for i in range(len(chars))]}}


def test_elevenlabs_voices_a_sentence_with_word_times_and_context(monkeypatch, tmp_path):
    config.set_elevenlabs_key("k" * 32)
    sent = []
    def fake(path, body=None, api_key=None, timeout=60):
        sent.append((path, body)); return fake_response(body["text"])
    monkeypatch.setattr(elevenlabs, "_request", fake)
    scenes = [{"chunks": ["Hello there.", "Where do we go next?"], "delivery": {1: {"tone": ["curious"]}}}]
    audio = cli.synthesize(scenes, "el:voiceid1234", 0.9, tmp_path, timings=True)
    assert len(audio[0]) == 2 and len(audio[0][0]) > 1000
    (p1, b1), (p2, b2) = sent
    assert p1.startswith("/v1/text-to-speech/voiceid1234/with-timestamps") and b1["model_id"] == elevenlabs.DEFAULT_MODEL
    assert b1["next_text"] == "Where do we go next?" and b2["previous_text"] == "Hello there."    # the delivery flows
    assert b1["voice_settings"]["speed"] == 1.0                                       # the Studio's 0.9 is ElevenLabs' natural 1.0
    times = cli.word_times(scenes, "el:voiceid1234", 0.9, tmp_path)
    assert [w for w, _ in times[0][1]] == ["where", "do", "we", "go", "next"]
    assert cli.pending(scenes, "el:voiceid1234", 0.9, tmp_path, timings=True) == 0   # cached: no second request
    config.set_elevenlabs_model("eleven_v3")                                         # another model is another clip
    assert cli.pending(scenes, "el:voiceid1234", 0.9, tmp_path) == 2


def test_v3_hears_the_tone_and_tags_are_not_words(monkeypatch):
    sent = []
    monkeypatch.setattr(elevenlabs, "_request", lambda path, body=None, **k: sent.append(body) or fake_response(body["text"]))
    _, words = elevenlabs.synthesize("Let's go!", "v", "eleven_v3", 1.0, ["excited"])
    assert sent[0]["text"] == "[excited] Let's go!" and "previous_text" not in sent[0]
    assert [w for w, _ in words] == ["Let's", "go!"]
    _, _ = elevenlabs.synthesize("Let's go!", "v", "eleven_multilingual_v2", 1.0, ["excited"])
    assert sent[1]["text"] == "Let's go!" and sent[1]["voice_settings"]["style"] > 0.3      # other models: a livelier style instead


def test_a_failing_elevenlabs_falls_back_to_kokoro(monkeypatch, tmp_path):
    seen = []
    def synth(scenes, voice, *a, **k):
        seen.append(voice)
        if voice.startswith("el:"): raise elevenlabs.ElevenLabsError("Your ElevenLabs credits for this month are used up.", fatal=True)
        return [[np.zeros(2400, np.float32) for _ in sc["chunks"]] for sc in scenes]
    monkeypatch.setattr(cli, "synthesize", synth)
    monkeypatch.setattr(cli, "measure_page", lambda *a, **k: ([{}], [[]]))
    monkeypatch.setattr(cli, "render_video", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("stop here")))
    html = tmp_path / "m.html"
    html.write_text('<title>T</title><div id="stage"><div id="s1"></div></div><script>var scenes = [\n  {id:\'s1\', chunks:["Hi."]}\n];</script>')
    with pytest.raises(RuntimeError, match="stop here"):
        cli.convert(html, tmp_path / "o.mp4", voice="el:voiceid1234", music="none")
    assert seen == ["el:voiceid1234", config.KOKORO_DEFAULT]


def test_the_default_narrator_is_elevenlabs_once_a_key_is_set():
    assert config.narrator_voice() == config.KOKORO_DEFAULT
    config.set_elevenlabs_key("k" * 32)
    assert config.narrator_voice() == f"el:{elevenlabs.DEFAULT_VOICE}"
    config.set_narrator_voice("am_michael")
    assert config.narrator_voice() == "am_michael"                                   # a chosen Kokoro voice stays chosen
    config.set_narrator_voice("el:someothervoice1")
    config.clear_elevenlabs_key()
    assert config.narrator_voice() == config.KOKORO_DEFAULT                          # no key: never an ElevenLabs voice


def test_settings_save_a_verified_key_and_choose_voice_and_model(monkeypatch):
    from fastapi.testclient import TestClient
    from html2mp4 import studio
    client = TestClient(studio.app)
    monkeypatch.setattr(elevenlabs, "account", lambda key=None: {"ok": True, "used": 100, "limit": 10000, "tier": "free"})
    monkeypatch.setattr(elevenlabs, "_request", lambda *a, **k: {"voices": [{"voice_id": "custom123456", "name": "Mark", "labels": {}}]})
    v = client.get("/api/settings").json()["voice"]
    assert v["narrator"] == "af_heart" and not v["elevenlabs_key"]["set"] and all(x["engine"].startswith("Kokoro") for x in v["voices"])
    assert client.put("/api/settings/elevenlabs-key", json={"key": "short"}).status_code == 400
    r = client.put("/api/settings/elevenlabs-key", json={"key": "sk_" + "a" * 40}).json()
    assert r["elevenlabs_key"]["set"] and r["narrator"] == f"el:{elevenlabs.DEFAULT_VOICE}" and r["account"]["limit"] == 10000
    assert "sk_aaaa" not in json.dumps(r)                                            # the key is never sent back
    ids = [x["id"] for x in r["voices"]]
    assert ids[0].startswith("el:") and "el:custom123456" in ids and "af_heart" in ids
    r = client.put("/api/settings/voice", json={"voice": "el:custom123456", "model": "eleven_v3"}).json()
    assert r["narrator"] == "el:custom123456" and r["model"] == "eleven_v3"
    assert client.put("/api/settings/voice", json={"model": "nope"}).status_code == 400
    o = client.get("/api/options").json()
    assert o["default_voice"] == "el:custom123456" and o["default_music"] == music.DEFAULT
    r = client.delete("/api/settings/elevenlabs-key").json()
    assert r["narrator"] == "af_heart"


# ---------------------------------------------------------------- music

def test_upbeat_beds_are_offered_first_and_are_the_default():
    from html2mp4 import studio
    assert music.DEFAULT == "bright-groove" and music.STYLES[:2] == ("bright-groove", "upbeat-drive")
    assert set(music.STYLES) <= set(studio.MUSIC_INFO) and "gentle-pulse" in music.STYLES   # the calm beds are still there


def test_the_music_dips_under_the_voice_and_lifts_between_ideas(tmp_path):
    sr = cli.SR
    bed = tmp_path / "bed.wav"
    import soundfile as sf
    t = np.arange(12 * sr) / sr
    sf.write(bed, np.stack([np.sin(2 * np.pi * 2000 * t), np.sin(2 * np.pi * 2000 * t)], 1) * 0.3, sr)     # a bright tone, in the speech band
    voice = (np.sin(np.linspace(0, 2 * np.pi * 220 * 2, 2 * cli.TTS_SR)) * 0.3).astype(np.float32)
    clips = [(1.0, voice, "a"), (3.4, voice, "b"), (8.0, voice, "c")]                # a short breath, then a long pause
    work = tmp_path / "w"; work.mkdir()
    out = cli.master_audio(clips, 11.0, bed, 12.0, work)
    raw, _ = sf.read(work / "mix_raw.wav")
    v, _ = sf.read(work / "voice.wav")
    n = min(len(raw), len(v))
    music_only = raw[:n, 0] - v[:n]
    rms = lambda a, b: np.sqrt(np.mean(music_only[int(a * sr):int(b * sr)] ** 2))
    speaking, long_pause = rms(1.5, 2.5), rms(6.0, 7.5)
    assert 20 * np.log10(long_pause / speaking) > 12                                 # ducked + the speech-band dip, back up between ideas
    assert out.exists()


def test_the_assistant_lists_a_delivery_edit_as_timing():
    from html2mp4 import chat
    old = "Title: T\nSay: Hi.\n## A\nSay: Where next?\n"
    assert chat.diff(old, "Title: T\nSay: Hi.\n## A\nSay: Where next? [pause 2s]\n") == [{"slide": "s1", "title": "A", "kind": "timing"}]
    assert chat.diff(old, "Title: T\nSay: [warm] Hi.\n## A\nSay: Where next?\n") == [{"slide": "s0", "title": "T", "kind": "timing"}]


# ---------------------------------------------------------------- Google (Gemini)

def gemini_response(seconds=0.6):
    from html2mp4 import googlevoice
    n = int(seconds * googlevoice.SR)
    pcm = (np.sin(np.linspace(0, 500, n)) * 9000).astype("<i2").tobytes()
    return {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/L16;rate=24000", "data": base64.b64encode(pcm).decode()}}]}}]}


def test_google_voices_a_sentence_told_how_to_read_it(monkeypatch, tmp_path):
    from html2mp4 import googlevoice
    config.set_google_key("A" * 39, ["gemini-2.5-flash-preview-tts"])                 # a key that only has the 2.5 model
    sent = []
    monkeypatch.setattr(googlevoice, "_request", lambda path, body=None, **k: sent.append((path, body)) or gemini_response())
    scenes = [{"chunks": ["Hello there.", "Where do we go next?"], "delivery": {1: {"tone": ["curious"], "pace": 0.86}}}]
    audio = cli.synthesize(scenes, "gg:Zephyr", 0.9, tmp_path, timings=True)
    assert len(audio[0]) == 2 and len(audio[0][1]) > 1000
    (p0, b0), (p1, b1), (p2, b2) = sent                                                 # the slide as one passage first; this fake
    assert "Hello there.\n\nWhere do we go next?" in b0["contents"][0]["parts"][0]["text"]  # reply can't be cut, so then one by one
    assert p1 == "/models/gemini-2.5-flash-preview-tts:generateContent"
    assert b1["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"] == "Zephyr"
    said = b2["contents"][0]["parts"][0]["text"]
    assert said.endswith(":\nWhere do we go next?") and "curious" in said and "slower" in said
    words = cli.word_times(scenes, "gg:Zephyr", 0.9, tmp_path)[0][1]
    assert [w for w, _ in words] == ["where", "do", "we", "go", "next"] and words == sorted(words, key=lambda x: x[1])
    assert cli.pending(scenes, "gg:Zephyr", 0.9, tmp_path, timings=True) == 0


def test_google_waits_when_asked_to_slow_down(monkeypatch):
    from html2mp4 import googlevoice
    calls, slept = [], []
    def req(path, body=None, **k):
        calls.append(1)
        if len(calls) == 1: raise googlevoice.GoogleVoiceError("slow down") from googlevoice._Wait(7.0)
        return gemini_response()
    monkeypatch.setattr(googlevoice, "_request", req)
    monkeypatch.setattr(googlevoice.time, "sleep", slept.append)
    googlevoice.synthesize("Hi.", "Puck")
    assert len(calls) == 2 and slept == [8.0]


def test_a_failing_google_voice_falls_back_too(monkeypatch, tmp_path):
    from html2mp4 import googlevoice
    seen = []
    def synth(scenes, voice, *a, **k):
        seen.append(voice)
        if voice.startswith("gg:"): raise googlevoice.GoogleVoiceError("Google's free allowance for today is used up.", fatal=True)
        return [[np.zeros(2400, np.float32) for _ in sc["chunks"]] for sc in scenes]
    monkeypatch.setattr(cli, "synthesize", synth)
    monkeypatch.setattr(cli, "measure_page", lambda *a, **k: ([{}], [[]]))
    monkeypatch.setattr(cli, "render_video", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("stop here")))
    html = tmp_path / "m.html"
    html.write_text('<title>T</title><div id="stage"><div id="s1"></div></div><script>var scenes = [\n  {id:\'s1\', chunks:["Hi."]}\n];</script>')
    with pytest.raises(RuntimeError, match="stop here"):
        cli.convert(html, tmp_path / "o.mp4", voice="gg:Zephyr", music="none")
    assert seen == ["gg:Zephyr", config.KOKORO_DEFAULT]


def test_narrator_order_is_elevenlabs_then_google_then_kokoro():
    from html2mp4 import googlevoice
    config.set_google_key("A" * 39)
    assert config.narrator_voice() == f"gg:{googlevoice.DEFAULT_VOICE}"
    config.set_elevenlabs_key("k" * 32)
    assert config.narrator_voice() == f"el:{elevenlabs.DEFAULT_VOICE}"
    config.set_narrator_voice("gg:Puck")
    assert config.narrator_voice() == "gg:Puck"
    config.clear_google_key()
    assert config.narrator_voice() == f"el:{elevenlabs.DEFAULT_VOICE}"


def test_settings_save_a_verified_google_key(monkeypatch):
    from fastapi.testclient import TestClient
    from html2mp4 import googlevoice, studio
    client = TestClient(studio.app)
    monkeypatch.setattr(googlevoice, "account", lambda key=None: {"ok": True, "models": ["gemini-2.5-flash-preview-tts", "gemini-2.5-pro-preview-tts"]})
    assert client.put("/api/settings/google-key", json={"key": "nope"}).status_code == 400
    r = client.put("/api/settings/google-key", json={"key": "AIza" + "b" * 35}).json()
    assert r["google_key"]["set"] and r["narrator"] == "gg:Zephyr" and r["google_model"] == "gemini-2.5-flash-preview-tts"
    assert "bbbbbbbb" not in json.dumps(r) and any(v["id"] == "gg:Puck" for v in r["voices"])
    assert client.put("/api/settings/google-key", json={"key": "AQ.Ab8R" + "c" * 40 + "_xW6sCPVCQ"}).status_code == 200   # the newer key format
    r = client.put("/api/settings/voice", json={"voice": "gg:Puck", "google_model": "gemini-2.5-pro-preview-tts"}).json()
    assert r["narrator"] == "gg:Puck" and r["google_model"] == "gemini-2.5-pro-preview-tts"
    assert client.put("/api/settings/voice", json={"voice": "gg:NotAVoice"}).status_code == 400
    assert client.delete("/api/settings/google-key").json()["narrator"] == "af_heart"


def test_newer_gemini_models_get_tags_not_instructions():
    from html2mp4 import googlevoice
    assert googlevoice.prompt("Go!", ["excited"], 1.0, "gemini-3.8-flash-tts") == "[excited] Go!"
    assert googlevoice.prompt("Go.", (), 0.86, "gemini-3.8-flash-tts") == "[slowly] Go."
    assert googlevoice.prompt("Go.", (), 1.0, "gemini-3.8-flash-tts") == "Go."
    assert googlevoice.prompt("Go!", ["excited"], 1.0, "gemini-2.5-flash-preview-tts").startswith("Read this aloud")
    config.set_google_key("A" * 39, ["gemini-2.5-flash-preview-tts", "gemini-3.8-flash-tts"])
    assert config.google_model() == "gemini-3.8-flash-tts"                            # the best model the key has


# ---------------------------------------------------------------- Groq (Orpheus)

def wav_bytes(seconds=0.5, sr=24000):
    import io, soundfile as sf
    b = io.BytesIO(); sf.write(b, (np.sin(np.linspace(0, 300, int(seconds * sr))) * 0.3).astype(np.float32), sr, format="WAV"); return b.getvalue()


def test_groq_voices_a_sentence_with_directions_and_splits_long_ones(monkeypatch, tmp_path):
    from html2mp4 import groqvoice
    config.set_groq_key("gsk_" + "a" * 40)
    sent = []
    monkeypatch.setattr(groqvoice, "_request", lambda path, body=None, **k: sent.append((path, body)) or wav_bytes(sr=48000))
    scenes = [{"chunks": ["Where do we go next?"], "delivery": {0: {"tone": ["cheerful"], "pace": 0.86}}}]
    audio = cli.synthesize(scenes, "gq:hannah", 0.9, tmp_path, timings=True)
    (path, body), = sent
    assert path == "/audio/speech" and body == {"model": groqvoice.MODEL, "voice": "hannah", "input": "[cheerful] [slowly] Where do we go next?", "response_format": "wav"}
    assert abs(len(audio[0][0]) / cli.TTS_SR - 0.5) < 0.1                          # resampled from 48 kHz
    assert [w for w, _ in cli.word_times(scenes, "gq:hannah", 0.9, tmp_path)[0][0]] == ["where", "do", "we", "go", "next"]
    sent.clear()
    long = "Today, ThoughtSpot is a global AI company, headquartered in Mountain View, California, with a major engineering hub in Bangalore, India, and teams across the US, UK, Germany, Japan, Australia, and Canada."
    groqvoice.synthesize(long, "troy")
    assert len(sent) == 2 and all(len(b["input"]) <= 200 for _, b in sent) and " ".join(b["input"] for _, b in sent) == long


def test_groq_explains_the_one_time_terms(monkeypatch):
    import io, urllib.error
    from html2mp4 import groqvoice
    config.set_groq_key("gsk_" + "a" * 40)
    def boom(*a, **k):
        raise urllib.error.HTTPError("u", 400, "bad", {}, io.BytesIO(json.dumps({"error": {"message": "The model requires terms acceptance", "code": "model_terms_required"}}).encode()))
    monkeypatch.setattr(groqvoice.urllib.request, "urlopen", boom)
    with pytest.raises(groqvoice.GroqVoiceError, match="accept") as e: groqvoice.synthesize("Hi.", "hannah")
    assert e.value.fatal


def test_settings_save_a_verified_groq_key_and_narrator_order(monkeypatch):
    from fastapi.testclient import TestClient
    from html2mp4 import groqvoice, studio
    client = TestClient(studio.app)
    monkeypatch.setattr(groqvoice, "account", lambda key=None: {"ok": True, "voice_model": True}); monkeypatch.setattr(groqvoice, "terms_accepted", lambda key: True)
    assert client.put("/api/settings/groq-key", json={"key": "nope"}).status_code == 400
    r = client.put("/api/settings/groq-key", json={"key": "gsk_" + "z" * 48}).json()
    assert r["groq_key"]["set"] and r["narrator"] == "gq:hannah" and "zzzzzzzz" not in json.dumps(r)
    assert [v["id"] for v in r["voices"] if v["engine"] == "Groq"][:2] == ["gq:hannah", "gq:autumn"]
    config.set_google_key("A" * 39)
    assert config.narrator_voice() == "gq:hannah"                                    # Groq comes first: the most generous free allowance
    assert client.put("/api/settings/voice", json={"voice": "gg:Puck"}).json()["narrator"] == "gg:Puck"   # a chosen voice stays chosen
    assert client.put("/api/settings/voice", json={"voice": "gq:troy"}).json()["narrator"] == "gq:troy"
    assert client.delete("/api/settings/groq-key").json()["narrator"].startswith("gg:")


def test_google_wav_is_read_by_its_chunks_so_its_metadata_isnt_heard():
    """Gemini 3.x sends a WAV with a C2PA (Content Credentials) block after the sound; read as bare samples it was a loud burst."""
    import io, struct, numpy as np, soundfile as sf
    from html2mp4 import googlevoice
    tone = (0.3 * np.sin(np.arange(2400) * 0.05)).astype(np.float32)
    buf = io.BytesIO(); sf.write(buf, tone, 24000, format="WAV", subtype="PCM_16"); wav = buf.getvalue()
    meta = b"C2PA" + struct.pack("<I", 2000) + (b"http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia" * 30)[:2000]
    wav = wav[:4] + struct.pack("<I", len(wav) - 8 + len(meta)) + wav[8:] + meta
    a = googlevoice.decode(wav, "audio/wav")
    assert len(a) == 2400 and np.abs(a).max() < 0.31                       # only the sound: no header click, no burst at the end
    raw = (tone * 32767).astype("<i2").tobytes()
    assert len(googlevoice.decode(raw, "audio/L16;codec=pcm;rate=24000")) == 2400   # the 2.5 models' bare samples still work
    assert len(googlevoice.decode(raw, "audio/L16;rate=12000")) == 4800
    from html2mp4 import cli
    assert "~p3" in cli.clip_path("Hi", "gg:Puck", 0.9, cli.CACHE).name     # clips made before the fix aren't reused


def test_the_player_and_the_video_pause_before_the_same_turns():
    import re
    from html2mp4 import cli, compose
    js = re.search(r"var TURN = /\^\((.*?)\)\\b", open(compose.__file__).read()).group(1)
    assert js == cli.TURN.pattern[1:cli.TURN.pattern.index(")")]
    sc = {"chunks": ["We started in Mountain View.", "So where next?", "[excited] Bangalore!", "Then London."]}
    assert [cli.gap_after(sc, i) for i in range(4)] == [0.7, 0.85, 0.7, cli.CHUNK_GAP]


def _passage(clips, gap=1.0):
    import numpy as np
    return np.concatenate([x for c in clips for x in (c, np.zeros(int(gap * 24000), np.float32))][:-1])


def _speech(seconds, seed):
    import numpy as np
    rng = np.random.default_rng(seed); n = int(seconds * 24000)
    env = 0.3 * (0.6 + 0.4 * np.sin(np.arange(n) / 24000 * 2 * np.pi * 3)) ** 2       # syllable-like rise and fall, no silence inside
    return (env * rng.standard_normal(n)).astype(np.float32)


def _reading(texts, gap, pitch=1.0, seed=0):
    """Made-up speech: each letter has its own sound, so the same words sound alike at another pitch and speed. (audio, word times)"""
    rng, out, words, t = np.random.default_rng(seed), [], [], 0.0
    for text in texts:
        mine, at = [], 0.0
        for w in text.lower().split():
            mine.append((re.sub(r"\W", "", w), round(at, 3)))
            for ch in re.sub(r"\W", "", w):
                n = int(0.07 * 24000 * pitch); x = np.arange(n) / 24000; k = ord(ch) - 96
                out.append(0.2 * (np.sin(2 * np.pi * (250 + 90 * (k * 7 % 26)) * x) + np.sin(2 * np.pi * (900 + 170 * (k * 11 % 26)) * x)) * np.hanning(n) ** 0.3); at += n / 24000
            out.append(np.zeros(int(0.03 * 24000))); at += 0.03
        words.append((t, mine)); out.append(np.zeros(int(gap * 24000))); t += at + gap
    a = np.concatenate(out[:-1]).astype(np.float32)
    return a + rng.normal(0, 0.0003, len(a)).astype(np.float32), words


READ = ["It all started in Mountain View, California.", "Then Bangalore.", "Ready?", "And next stop, London, to look after customers across Europe."]


def test_a_long_reading_is_lined_up_with_the_local_voice_and_cut_into_its_sentences():
    from html2mp4 import align, googlevoice
    refs = [(_reading([t], 0)[0], _reading([t], 0)[1][0][1]) for t in READ]
    audio, true = _reading(READ, 0.8, pitch=1.25, seed=1)
    cuts = align.align(audio, refs)
    assert all(c["ok"] for c in cuts) and len(cuts) == 4
    for k, (c, (t, words)) in enumerate(zip(cuts, true)):
        assert c["start"] <= t + 0.02 and c["end"] >= t + words[-1][1] and (k == 3 or c["end"] < true[k + 1][0])      # whole, and nothing of the next
        assert all(abs(c["start"] + got - (t + want)) < 0.15 for (_, got), (_, want) in zip(c["words"], words))            # each word where it is said
    missing, _ = _reading(READ[:1] + READ[3:], 0.8, pitch=1.25)
    assert not all(c["ok"] for c in align.align(missing, refs))                           # sentences left out: not taken for a good reading
    p = googlevoice.passage_prompt([(READ[0], [], 1.0), (READ[1], ["excited"], 1.0)], "gemini-3.8-flash-tts")
    assert p == READ[0] + "\n[long pause]\n[excited] " + READ[1]


def test_google_reads_several_slides_in_one_request_and_only_what_is_new(tmp_path, monkeypatch):
    from html2mp4 import googlevoice
    monkeypatch.setattr(config, "google_model", lambda: "gemini-3.8-flash-tts")
    asked = []
    monkeypatch.setattr(googlevoice, "read_passage", lambda lines, voice, model=None: asked.append([t for t, _, _ in lines]) or _reading([t for t, _, _ in lines], 0.8, 1.2, 1)[0])
    monkeypatch.setattr(googlevoice, "synthesize", lambda text, *a, **k: asked.append([text]) or (_reading([text], 0)[0], [("w", 0.1)]))
    monkeypatch.setattr(cli, "_local_reading", lambda texts, male: [(_reading([t], 0)[0], _reading([t], 0)[1][0][1]) for t in texts])
    scenes = [{"chunks": READ[:2]}, {"chunks": [READ[2]]}, {"chunks": [READ[3]]}]
    out = cli.synthesize(scenes, "gg:Zephyr", 0.9, tmp_path)
    assert asked == [READ] and [len(x) for x in out] == [2, 1, 1]                         # three slides, one request
    asked.clear(); cli.synthesize(scenes, "gg:Zephyr", 0.9, tmp_path); assert asked == []   # kept: nothing asked twice
    scenes[0]["chunks"][1] = "Then Bangalore, in India."
    cli.synthesize(scenes, "gg:Zephyr", 0.9, tmp_path); assert asked == [[READ[0], "Then Bangalore, in India."]]      # an edit: only its slide
    asked.clear(); monkeypatch.setattr(cli, "READING_LETTERS", 60)
    long = [{"chunks": [t, t.replace("e", "a")]} for t in (READ[0], READ[3])]
    cli._google_passages(long, "gg:Puck", 0.9, tmp_path, None, True, first_only=True); assert len(asked) == 1         # a preview: the first reading only


def test_a_sample_asks_the_service_once_whatever_the_pace_or_pitch(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from html2mp4 import studio
    monkeypatch.setattr(studio, "SAMPLES", tmp_path / "s"); monkeypatch.setattr(studio, "PREVIEWS", tmp_path / "p"); monkeypatch.setattr(cli, "CACHE", tmp_path / "c")
    monkeypatch.setattr(config, "google_model", lambda: "gemini-3.8-flash-tts")
    asked = []
    monkeypatch.setattr(cli, "synthesize", lambda sc, voice, *a, **k: asked.append(voice) or [[_reading(["Hi there."], 0)[0]]])
    c = TestClient(studio.app)
    for u in ("gg:Leda", "gg:Leda?speed=1", "gg:Leda?speed=0.85", "gg:Leda%20%2B4"): assert c.get("/api/voice-sample/" + u).status_code == 200
    assert asked == ["gg:Leda"]
    for f in (tmp_path / "p").iterdir(): f.unlink()
    assert c.get("/api/voice-sample/gg:Leda").status_code == 200 and asked == ["gg:Leda"]                             # kept even when the cache is cleared


def test_a_voice_that_runs_out_falls_back_to_groq_of_the_same_gender_for_the_narrator_and_characters(monkeypatch, tmp_path):
    from html2mp4 import googlevoice, groqvoice
    monkeypatch.setattr(groqvoice, "key", lambda: "gsk_x")
    calls, dead = [], {"gg:"}
    def synth(scenes, voice, *a, **k):
        used = [voice] + [v for sc in scenes for v in (sc.get("voices") or {}).values()]
        calls.append(used)
        for v in used:
            if any(v.startswith(d) for d in dead):
                e = googlevoice.GoogleVoiceError("Google's free allowance for today is used up.", fatal=True) if v.startswith("gg:") \
                    else groqvoice.GroqVoiceError("Groq's free allowance for today is used up.", fatal=True)
                e.voice = v; raise e
        return [[np.zeros(2400, np.float32) for _ in sc["chunks"]] for sc in scenes]
    monkeypatch.setattr(cli, "synthesize", synth)
    monkeypatch.setattr(cli, "measure_page", lambda *a, **k: ([{}], [[]]))
    monkeypatch.setattr(cli, "render_video", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("stop here")))
    html = tmp_path / "m.html"
    html.write_text('<title>T</title><div id="stage"><div id="s1"></div></div><script>var voices = {"Spotter": "gg:Puck|4|1.1"};\n'
                    'var scenes = [\n  {id:\'s1\', who:{"1": "Spotter"}, chunks:["Hi.", "Woof, hello!"]}\n];</script>')
    with pytest.raises(RuntimeError, match="stop here"):
        cli.convert(html, tmp_path / "o.mp4", voice="gg:Zephyr", music="none")
    assert calls[-1] == ["gq:hannah", "gq:troy|4|1.1"]                               # narrator and Spotter, each to Groq of their gender
    calls.clear(); dead.add("gq:")
    with pytest.raises(RuntimeError, match="stop here"):
        cli.convert(html, tmp_path / "o.mp4", voice="gg:Zephyr", music="none")
    assert calls[-1] == [config.KOKORO_DEFAULT, "am_michael|4|1.1"]                  # Groq out too: the voices on this computer


# ---------------------------------------------------------------- a pause inside a line
def test_a_pause_inside_a_line_stays_where_it_is_written():
    assert script.delivery("[excited] Ready? [pause 2s] By the end, you will be.") == ("Ready? By the end, you will be.", "at=1:2;tone=excited")
    assert script.delivery("[beat] Four values [pause]. Trust.") == ("Four values. Trust.", "before=0.6;at=2:1")
    assert script.delivery("[excited] [pause] Hi.") == ("Hi.", "before=1;tone=excited")                  # nothing said before it
    assert script.delivery("[pause]] One question.") == ("One question.", "before=1")                     # a bracket typed twice
    assert script.delivery("See [figure 2] here.") == ("See [figure 2] here.", "")
    assert script.parse_delivery("at=1:2,4:0.5") == {"at": [(1, 2.0), (4, 0.5)]}


def test_the_video_waits_inside_the_sentence():
    import numpy as np
    sr = cli.TTS_SR; tone = lambda s: (0.3 * np.sin(np.arange(int(sr * s)) * 0.1)).astype(np.float32)
    a = np.concatenate([tone(0.5), np.zeros(int(sr * 0.3), np.float32), tone(1.0)])                       # "Ready?" (gap) "By the end."
    scenes = [{"id": "s1", "chunks": ["Ready? By the end."], "delivery": {0: script.parse_delivery("at=1:2")}}]
    cuts = cli.sentence_cuts(scenes, [[a]], [[[("ready", 0.0), ("by", 0.8), ("the", 1.0), ("end", 1.2)]]])
    assert len(cuts[(0, 0)]) == 1 and abs(cuts[(0, 0)][0][0] - 0.65) < 0.03                               # in the middle of the silence
    _, plain, t0 = cli.build_timeline(scenes, [[a]], [{}]); _, clips, t1 = cli.build_timeline(scenes, [[a]], [{}], cuts=cuts)
    assert [c[2] for c in clips] == ["Ready?", "By the end."] and abs((t1 - t0) - 2) < 0.01
    assert abs(clips[1][0] - clips[0][0] - len(clips[0][1]) / sr - 2) < 0.01 and sum(len(c[1]) for c in clips) == len(a)


def test_an_older_page_gets_its_pause_where_the_script_has_it(monkeypatch):
    from html2mp4 import compose
    m, page = page_for("Title: T\nSay: Hi.\n## A\nSay: Ready? [pause 2s] Here we go.\n")
    old = page.replace('"at=1:2"', '"pause=2"'); assert old != page
    data = {"script": "Title: T\nSay: Hi.\n## A\nSay: Ready? [pause 2s] Here we go.\n"}
    monkeypatch.setattr(compose, "read_project", lambda p: data)
    assert compose._refresh_delivery(old) == page
    assert compose._refresh_delivery(old.replace("Here we go", "Off we go")) == old.replace("Here we go", "Off we go")      # edited by hand: left alone


# ---------------------------------------------------------------- the backup Groq key
@pytest.fixture
def two_keys(monkeypatch):
    from html2mp4 import groqvoice
    first, backup = "gsk_" + "a" * 40, "gsk_" + "b" * 40; config.set_groq_key(first); config.set_groq_backup(backup, 1.0); monkeypatch.setattr(groqvoice, "_RESTING", {}); used = []; state = {"first": None}
    def request(path, body=None, api_key=None, **k):
        used.append("first" if (api_key or first) == first else "backup")
        if used[-1] == "first" and state["first"]: raise state["first"]
        return wav_bytes()
    monkeypatch.setattr(groqvoice, "_request", request); return groqvoice, used, state


def test_the_backup_key_is_used_only_when_the_first_has_nothing_left(two_keys):
    from html2mp4 import usage
    g, used, state = two_keys
    g._say("Hi.", "hannah"); assert used == ["first"] and usage.backup_spent() == 0
    state["first"] = g.GroqVoiceError("Groq asked to slow down.", fatal=False)
    with pytest.raises(g.GroqVoiceError): g._speech({"input": "Hi."})                              # a moment's wait isn't a reason to spend someone's money
    used.clear(); state["first"] = g.GroqVoiceError("used up today", fatal=True)
    g._say("Hello there.", "hannah"); g._say("Again.", "hannah"); assert used == ["first", "backup", "backup"]                # and the first isn't asked every time
    assert usage.backup_spent() == pytest.approx(18 * 22 / 1e6) and any(r["service"] == "Groq (backup key)" and "2 requests" in r["detail"] for r in usage.summary())
    g._RESTING.clear(); state["first"] = None; used.clear(); g._say("Back.", "hannah"); assert used == ["first"]


def test_the_backup_key_stops_at_its_limit_and_never_leaves_the_computer(two_keys):
    from fastapi.testclient import TestClient
    from html2mp4 import report, studio
    g, used, state = two_keys; state["first"] = g.GroqVoiceError("used up today", fatal=True); config.set_groq_backup(limit=0.1)
    with pytest.raises(g.GroqVoiceError, match="limit") as e: g._speech({"input": "x" * 5000})
    assert e.value.fatal and used == ["first"]                                                          # then another voice takes over, as without a backup
    c = TestClient(studio.app); page = c.get("/api/settings").text
    assert "b" * 10 not in page and "b" * 10 not in report.clean("key gsk_" + "b" * 40)
    assert c.put("/api/settings/groq-backup", json={"key": "gsk_" + "a" * 40}).status_code == 400 and c.put("/api/settings/groq-backup", json={"limit": 0}).status_code == 400
    assert c.delete("/api/settings/groq-backup").json()["groq_backup"]["set"] is False


def test_a_key_whose_terms_are_not_accepted_is_saved_and_says_so(monkeypatch):
    from fastapi.testclient import TestClient
    from html2mp4 import groqvoice, studio
    monkeypatch.setattr(groqvoice, "account", lambda key=None: {"ok": True, "voice_model": True})
    def no(*a, **k): raise groqvoice.GroqVoiceError("Groq needs the Orpheus voice's terms accepted once for this account", fatal=True)
    monkeypatch.setattr(groqvoice, "_request", no)
    r = TestClient(studio.app).put("/api/settings/groq-backup", json={"key": "gsk_" + "c" * 40, "limit": 3}).json()
    assert r["terms"] is False and "orpheus" in r["terms_url"] and r["groq_backup"]["set"] and r["groq_backup"]["limit"] == 3.0


# ---------------------------------------------------------------- the two fallback Google keys
@pytest.fixture
def google_keys(monkeypatch):
    from html2mp4 import googlevoice as g
    K = {"AIza" + c * 35: n for c, n in (("a", "first"), ("b", "one"), ("c", "two"))}; a, b, c = K; config.set_google_key(a); config.set_google_fallback(0, b); config.set_google_fallback(1, c, 1.0)
    monkeypatch.setattr(g, "_RESTING", {}); used, wrong = [], {}
    def request(path, body=None, api_key=None, timeout=90):
        used.append(K[api_key or a])
        if used[-1] in wrong: raise wrong[used[-1]]
        return {"usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 5000}}
    monkeypatch.setattr(g, "_request", request); return g, used, wrong


def test_google_fallbacks_take_over_in_order_and_only_when_needed(google_keys):
    from html2mp4 import usage
    g, used, wrong = google_keys; M = "gemini-3.8-flash-tts"; done = g.GoogleVoiceError("Google's free allowance for today is used up.", fatal=True)
    g._generate(M, {}); assert used == ["first"] and usage.google_fallback_spent() == 0
    wrong["first"] = g.GoogleVoiceError("slow down", fatal=False)
    with pytest.raises(g.GoogleVoiceError): g._generate(M, {})                                        # a moment's wait is waited for, not paid for
    used.clear(); wrong["first"] = done; g._generate(M, {}); g._generate(M, {}); assert used == ["first", "one", "one"]
    used.clear(); wrong["one"] = g.GoogleVoiceError("didn't accept the key", fatal=True); g._generate(M, {}); assert used == ["one", "two"]
    assert usage.google_fallback_spent() == pytest.approx(3 * usage.gemini_cost(M, 1000, 5000)) and any(r["service"] == "Google (fallback keys)" and "3 requests" in r["detail"] for r in usage.summary())
    usage.count_google_fallback(2.0); used.clear()
    with pytest.raises(g.GoogleVoiceError, match="limit"): g._generate(M, {})
    assert used == []


def test_a_fallback_on_the_free_plan_is_refused_and_keys_stay_private(google_keys, monkeypatch):
    from fastapi.testclient import TestClient
    from html2mp4 import report, studio
    g, used, wrong = google_keys; c = TestClient(studio.app); monkeypatch.setattr(g, "account", lambda k=None: {"ok": True, "models": ["gemini-3.8-flash-tts"]}); new = "AIza" + "d" * 35
    put = lambda **b: c.put("/api/settings/google-fallback", json=b)
    monkeypatch.setattr(g, "billed", lambda k: False); r = put(slot=1, key=new); assert r.status_code == 400 and "free plan" in r.json()["detail"] and config.google_fallback_keys()[1] != new
    monkeypatch.setattr(g, "billed", lambda k: True); assert put(slot=1, key=new).json()["google_fallback"]["keys"][1]["set"] and config.google_fallback_keys()[1] == new
    assert put(slot=0, key=new).status_code == 400 and put(slot=0, key="AIza" + "a" * 35).status_code == 400 and put(slot=5, key="AIza" + "e" * 35).status_code == 400 and put(limit=0).status_code == 400
    assert "d" * 10 not in c.get("/api/settings").text and "d" * 12 not in report.clean(f"x {new} y") and c.delete("/api/settings/google-fallback/1").json()["google_fallback"]["keys"][1]["set"] is False


def test_a_free_google_key_is_told_from_a_paid_one(monkeypatch):
    import io, urllib.error
    from html2mp4 import googlevoice as g
    def answer(details, msg="You exceeded your current quota"):
        def f(*a, **k): raise urllib.error.HTTPError("u", 429, "x", {}, io.BytesIO(json.dumps({"error": {"message": msg, "details": details}}).encode()))
        return f
    monkeypatch.setattr(g, "fetch", answer([{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}])); assert g.billed("k") is False
    monkeypatch.setattr(g, "fetch", answer([{"violations": [{"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-PaidTier1"}]}])); assert g.billed("k") is None
    monkeypatch.setattr(g, "fetch", lambda *a, **k: {"candidates": []}); assert g.billed("k") is True


# ---------------------------------------------------------------- the silence around a line, and word times that follow its pauses
def test_a_click_in_the_silence_before_a_line_is_not_the_line_starting(tmp_path):
    """An online voice now and then sends a click, then half a second of nothing, then the line. Trimmed to the first sample that isn't silent, that
    silence stayed in front of the line. A "t" that ends the line after a moment of silence is part of it."""
    import json, soundfile as sf
    sr = cli.TTS_SR; hush = lambda s: np.zeros(int(sr * s), np.float32); tone = lambda s, v=0.3: (v * np.sin(np.arange(int(sr * s)) * 0.1)).astype(np.float32)
    click = hush(0.05); click[int(sr * 0.03):int(sr * 0.03) + 9] = 0.0053
    a = np.concatenate([click, hush(0.4), tone(1.0), hush(0.08), tone(0.03, 0.05), hush(0.3), click, hush(0.2)])          # click · silence · the line · its last "t" · silence · click
    start, end = cli.spoken_span(a)
    assert abs(start / sr - 0.42) < 0.021 and abs(end / sr - (0.45 + 1.0 + 0.08 + 0.03 + 0.03)) < 0.021
    assert cli.spoken_span(hush(1.0)) == (0, sr) and cli.spoken_span(tone(1.0)) == (0, sr)                               # nothing to find, nothing to take
    f = tmp_path / "x.wav"; cli._write_clip(f, a, [("the", 0.46), ("line", 0.9)])
    words = lambda p: [t for _, t in json.loads(p.with_suffix(".json").read_text())]
    assert abs(sf.info(str(f)).duration - 1.2) < 0.05 and abs(words(f)[0] - 0.04) < 0.021 and abs(words(f)[1] - 0.48) < 0.021                # the word times move with it
    old = tmp_path / "old.wav"; sf.write(old, a, sr); old.with_suffix(".json").write_text(json.dumps([("the", 0.46), ("line", 0.9)]))   # saved before: repaired when it is next used
    assert abs(len(cli._tidied(old)) / sr - 1.2) < 0.05 and words(old) == words(f) and abs(sf.info(str(old)).duration - 1.2) < 0.05
    again = old.stat().st_mtime_ns; assert abs(len(cli._tidied(old)) / sr - 1.2) < 0.05 and old.stat().st_mtime_ns == again               # once: a tidy clip is left alone


def test_estimated_word_times_follow_the_pauses_of_the_clip():
    """Groq and Google send no word times for a line voiced by itself. Spread over the whole clip by letters, a word after a pause came up to half a second
    early. Each pause is now matched to the comma or stop it belongs to, and the words are spread over the speech between."""
    from html2mp4 import googlevoice
    sr = cli.TTS_SR; hush = lambda s: np.zeros(int(sr * s), np.float32); tone = lambda s: (0.3 * np.sin(np.arange(int(sr * s)) * 0.1)).astype(np.float32)
    a = np.concatenate([hush(0.05), tone(0.7), hush(0.15), tone(0.75), hush(0.75), tone(0.65), hush(0.36), tone(1.9)])
    got = dict((f"{w}{i}", t) for i, (w, t) in enumerate(googlevoice.estimate_words("Step one: know the role. Step two: ask everyone the same questions.", a, sr)))
    assert abs(got["know2"] - 0.90) < 0.02 and abs(got["Step5"] - 2.40) < 0.02 and abs(got["ask7"] - 3.41) < 0.02       # each starts as its pause ends
    assert got["Step0"] < got["one:1"] < 0.7 and got["the3"] < got["role.4"] < 1.65 and 3.41 < got["everyone8"] < got["questions.11"] < 5.3
    assert googlevoice.pauses_in(a, sr) == [(0.75, 0.9), (1.65, 2.4), (3.05, 3.41)]
    flat = googlevoice.estimate_words("One two three four.", tone(2.0), sr)                                             # no pause: spread over the clip, as before
    assert [w for w, _ in flat] == ["One", "two", "three", "four."] and flat[0][1] < 0.01 and all(a < b for (_, a), (_, b) in zip(flat, flat[1:])) and flat[-1][1] < 1.6
    late = np.concatenate([tone(1.0), hush(0.3), tone(0.04), hush(0.2)])                                                # a last sound too short to be a word: not a pause before one
    assert googlevoice.pauses_in(late, sr) == [] and googlevoice.estimate_words("", a, sr) == [] and googlevoice.estimate_words("Hi.", hush(1.0), sr) == []


def test_a_saved_line_gets_word_times_that_follow_its_pauses_without_being_voiced_again(tmp_path, monkeypatch):
    """A line Groq voiced by itself, saved earlier: its word times were spread over the whole clip, so "it" was listed half a second early, inside the
    pause. The next time the clip is used they are worked out again from the saved sound. Times that already fit the pauses are left as they are."""
    import json, soundfile as sf
    from html2mp4 import groqvoice
    sr = cli.TTS_SR; hush = lambda s: np.zeros(int(sr * s), np.float32); tone = lambda s: (0.3 * np.sin(np.arange(int(sr * s)) * 0.1)).astype(np.float32)
    a = np.concatenate([tone(0.6), hush(0.7), tone(0.8)]); text = "Here's the thing: it gets easier."
    f = cli.clip_path(text, "gq:hannah", 0.9, tmp_path); sf.write(f, a, sr); times = f.with_suffix(".json")
    times.write_text(json.dumps([["heres", 0.0], ["the", 0.3], ["thing", 0.45], ["it", 0.8], ["gets", 1.0], ["easier", 1.3]]))
    monkeypatch.setattr(groqvoice, "_speech", lambda body: (_ for _ in ()).throw(AssertionError("nothing may be voiced again")))
    cli.synthesize([{"id": "s1", "chunks": [text]}], "gq:hannah", 0.9, tmp_path); new = json.loads(times.read_text())
    assert [w for w, _ in new] == ["heres", "the", "thing", "it", "gets", "easier"] and abs(new[3][1] - 1.3) < 0.02 and new[2][1] < 0.6 < 1.3 < new[4][1]
    stamp = times.stat().st_mtime_ns; cli.synthesize([{"id": "s1", "chunks": [text]}], "gq:hannah", 0.9, tmp_path); assert times.stat().st_mtime_ns == stamp      # once
    fits = [("heres", 0.0), ("the", 0.2), ("thing", 0.3), ("it", 1.25), ("gets", 1.5), ("easier", 1.8)]; assert cli.retimed(text, fits, a) is fits                  # lined-up or measured times: kept
    assert cli.retimed("Other words: not these at all.", [("heres", 0.0), ("the", 0.3), ("thing", 0.45), ("it", 0.8), ("gets", 1.0), ("easier", 1.3)], a)[3][1] == 0.8   # not the same words: left alone
    k = cli.clip_path(text, "af_heart", 0.9, tmp_path); sf.write(k, a, sr); k.with_suffix(".json").write_text(times.read_text().replace("1.3", "0.8"))
    was = k.with_suffix(".json").read_text(); cli.synthesize([{"id": "s1", "chunks": [text]}], "af_heart", 0.9, tmp_path); assert k.with_suffix(".json").read_text() == was   # the voice on this computer measures its own


def mixed(tmp_path, clips, total, music=True, hz=300):
    """Mix `clips` over a steady tone (below the band that dips under speech, so its level is the music's gain alone): (music gain in dB at second a..b, work folder)."""
    sr = cli.SR; t = np.arange(int((total + 1) * sr)) / sr; bed = tmp_path / "bed.wav"; tone = np.sin(2 * np.pi * hz * t) * 0.3
    sf.write(bed, np.stack([tone, tone], 1), sr); work = tmp_path / "w"; work.mkdir(exist_ok=True)
    cli.master_audio(clips, total, bed if music else None, 12.0, work)
    raw, _ = sf.read(work / "mix_raw.wav"); v, _ = sf.read(work / "voice.wav"); only = raw[:, 0] - v
    ref = np.sqrt(np.mean(only[int(clips[0][0] * sr + sr // 2):int(clips[0][0] * sr + sr)] ** 2))                 # under the first clip: the ducked level
    return (lambda a, b: 20 * np.log10(max(np.sqrt(np.mean(only[int(a * sr):int(b * sr)] ** 2)), 1e-9) / ref)), work


VOICE = (np.sin(np.linspace(0, 2 * np.pi * 220 * 2, 2 * cli.TTS_SR)) * 0.3).astype(np.float32)                   # two seconds of "speech"


def test_the_music_is_heard_before_the_first_word_and_is_down_when_it_starts(tmp_path):
    L = cli.MUSIC_LEAD; gain, _ = mixed(tmp_path, [(L, VOICE, "a")], L + 2 + 2.4)
    assert gain(0.3, 0.9) == pytest.approx(cli.LIFT, abs=0.5)                                                      # there within a third of a second, at its between-ideas level
    assert gain(0.0, 0.05) < gain(0.3, 0.9) - 6                                                                    # (it fades in: no click)
    assert abs(gain(L, L + 0.1)) < 0.5                                                                             # and fully down on the first syllable


def test_the_music_leaves_slowly_after_the_last_word_without_a_swell(tmp_path):
    end = 1.0 + 2.0; total = end + cli.END_HOLD + cli.FADE_OUT; gain, _ = mixed(tmp_path, [(1.0, VOICE, "a")], total)
    steps = [gain(t, t + 0.1) for t in np.arange(end, total - 0.05, 0.1)]
    assert max(steps) < 4.0                                                                                        # it lifts a little, never the 7 dB swell it had
    tail = steps[-12:]; assert all(b < a for a, b in zip(tail, tail[1:]))                                          # then down all the way
    assert gain(total - 0.6, total - 0.5) < -6 and steps[-1] < -40                                                 # well on its way out half a second before the end (it was still above its speaking level there), and gone at the end


def test_a_longer_pause_lets_the_music_come_up_further_with_no_jump(tmp_path):
    rises = []
    for k, pause in enumerate((0.6, 1.0, 1.4, 1.8)):
        d = tmp_path / str(k); d.mkdir(); gain, _ = mixed(d, [(1.0, VOICE, "a"), (3.0 + pause, VOICE, "b")], 3.0 + pause + 2 + 2.4)
        rises.append(max(gain(t, t + 0.05) for t in np.arange(3.0, 3.0 + pause, 0.05)))
        assert abs(gain(3.0 + pause, 3.1 + pause)) < 0.5                                                           # down again on the next word, however far it came up
    assert rises[0] < 0.5 and rises == sorted(rises) and max(b - a for a, b in zip(rises, rises[1:])) < 3.5        # a breath: nothing. Then steadily more


def test_the_voice_gets_one_fixed_gain_and_the_mix_lands_on_web_loudness(tmp_path):
    two = np.r_[VOICE * 0.2, np.zeros(cli.TTS_SR // 2, np.float32), VOICE]                                         # a soft sentence, then one 14 dB louder
    for k, music in enumerate((True, False)):
        d = tmp_path / str(k); d.mkdir(); _, work = mixed(d, [(1.0, two, "a")], 1.0 + 4.5 + 2.4, music=music)
        even, _ = sf.read(work / "voice_even.wav"); v, _ = sf.read(work / "voice.wav"); sr = cli.SR
        r = [np.sqrt(np.mean(v[a:b] ** 2) / np.mean(even[a:b] ** 2)) for a, b in ((int(1.5 * sr), int(2.5 * sr)), (int(4.0 * sr), int(5.0 * sr)))]
        assert r[0] == pytest.approx(r[1], rel=1e-3)                                                               # the same gain on both: nothing rides the level
        final, _ = sf.read(work / "final.wav")
        assert final.shape[1] == 2 and cli.loudness(final, sr) == pytest.approx(cli.OUT_LUFS, abs=0.5) and np.abs(final).max() <= cli.PEAK + 0.01
