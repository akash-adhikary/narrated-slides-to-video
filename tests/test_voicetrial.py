"""Trying a script in every voice engine, sound only (voicetrial.py), and the advice when a script mixes engines. Nothing here reaches a voice service."""
import base64, io, json, time

import numpy as np
import pytest
import soundfile as sf

from html2mp4 import chat, cli, config, elevenlabs, googlevoice, groqvoice, media, script, usage, voicetrial

S = "Title: T\nVoice: Spotter = Puppy\nSay: Hi.\nSpotter say: Hey you!\n\n## One\nSay: Bye.\n"
TRIAL = "Title: Trial\nSay: Hi, and welcome!\nSpotter say: Hey you! Thought so.\n\n## Why\nFeel: proud, the payoff\nSay: It gets *easier* every time.\nSpotter say: [excited] You've got this!\n"


@pytest.fixture(autouse=True)
def own_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path / "cfg"); monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "cfg" / "settings.json")
    monkeypatch.setattr(groqvoice, "_RESTING", {}); monkeypatch.setattr(googlevoice, "_RESTING", {})


def tone(seconds=0.5, sr=24000): return (np.sin(np.linspace(0, 300 * seconds, int(seconds * sr))) * 0.3).astype(np.float32)
def wav_bytes(): b = io.BytesIO(); sf.write(b, tone(), 24000, format="WAV"); return b.getvalue()
def local_voice(monkeypatch):
    """The voice on this computer, stood in for by a short tone (so no voice model is loaded)."""
    said = []
    def fake(todo, voice, speed, key, progress, say=lambda t: t, need=lambda c: True, context=None):
        for t in todo: said.append((voice, t)); sf.write(key(t), tone(), cli.TTS_SR); key(t).with_suffix(".json").write_text("[]")
    monkeypatch.setattr(cli, "_synthesize_todo", fake); return said


def test_a_script_is_voiced_with_no_slides_and_each_step_leaves_its_voice_track(tmp_path, monkeypatch):
    said = local_voice(monkeypatch); monkeypatch.setattr(cli, "measure_page", lambda *a, **k: 1 / 0); monkeypatch.setattr(cli, "render_video", lambda *a, **k: 1 / 0)   # no page is opened, no frame made
    r = voicetrial.run("kokoro", TRIAL, tmp_path / "out", cache=tmp_path / "c")
    assert r["status"] == "done" and (r["requests"], r["characters"], r["sent"]) == (0, 0, []) and r["engine"] == "kokoro" and r["cast"] == {"Spotter": "am_michael"}
    assert [(l["slide"], l["who"], l["voice"]) for l in r["lines"]] == [("s0", "", "af_heart"), ("s0", "Spotter", "am_michael"), ("s1", "", "af_heart"), ("s1", "Spotter", "am_michael")]
    assert any(v == "am_michael" and cli.plain(t) == "Hey you! Thought so." for v, t in said) and len(said) == 4
    d = tmp_path / "out" / "kokoro"; a, sr = sf.read(d / "voice.wav")
    assert sr == 24000 and abs(len(a) / sr - r["duration"]) < 0.01 and len(list((d / "narration").glob("*.wav"))) == 4 == len(list((d / "narration").glob("*.json")))
    how = json.loads((d / "video.json").read_text()); again = cli.load_scenes((d / "kokoro.html").read_text())                             # the folder reads like a video's package
    assert how["voice_used"] == "af_heart" and how["speed"] == 0.9 and how["narration"] == [l["clip"] for l in r["lines"]] and again[0]["voices"] == {1: "am_michael"}
    starts = [p["start"] for l in r["lines"] for p in l["pieces"]]
    assert starts[0] == cli.PRE_ROLL and starts == sorted(starts) and json.loads((d / "step.json").read_text())["lines"] == r["lines"]
    again = voicetrial.run("kokoro", TRIAL, tmp_path / "out", cache=tmp_path / "c"); assert again["new"] == 0 and len(said) == 4            # kept: a second go voices nothing
    voicetrial.listen_page(tmp_path / "out"); assert 'src="kokoro/voice.wav"' in (tmp_path / "out" / "listen.html").read_text()


def test_a_step_counts_what_it_sends_and_stops_at_its_limit(tmp_path, monkeypatch):
    config.set_groq_key("gsk_" + "a" * 40); asked = []
    monkeypatch.setattr(groqvoice, "_request", lambda path, body=None, **k: asked.append(body["input"]) or wav_bytes())
    r = voicetrial.run("groq", TRIAL, tmp_path / "out", cache=tmp_path / "c", check=lambda e, n: "")
    assert r["status"] == "done" and r["sent"] == asked and r["requests"] == 4 and r["characters"] == sum(map(len, asked))
    assert "[proud] It gets EASIER every time." in asked and "[excited] You've got this!" in asked and "Hi, and welcome!" in asked      # what Groq is sent: a tag for the feeling, capitals for the stress
    assert {l["voice"].split("|")[0] for l in r["lines"]} == {"gq:hannah", "gq:troy"}
    plain = voicetrial.run("groq", voicetrial.undirected(TRIAL), tmp_path / "out", cache=tmp_path / "c", check=lambda e, n: "", name="groq-plain")
    assert plain["sent"] == ["It gets easier every time.", "You've got this!"] and (tmp_path / "out" / "groq-plain" / "voice.wav").exists()   # only the directed lines are new
    monkeypatch.setitem(voicetrial.LADDER, "groq", ("gq:hannah", "gq:troy", None, 2, 1000)); asked.clear()
    r = voicetrial.run("groq", TRIAL, tmp_path / "out2", cache=tmp_path / "c2", check=lambda e, n: "")
    assert r["status"] == "stopped" and "limit" in r["why"] and len(asked) == 2 == r["requests"] and not (tmp_path / "out2" / "groq" / "voice.wav").exists()


def test_a_step_never_uses_a_paid_backup_key_or_another_engine(tmp_path, monkeypatch):
    first, backup = "gsk_" + "a" * 40, "gsk_" + "b" * 40; config.set_groq_key(first); config.set_groq_backup(backup, 5.0); used = []
    def request(path, body=None, api_key=None, **k):
        used.append("first" if (api_key or groqvoice.key()) == first else "backup")
        raise groqvoice.GroqVoiceError("Groq's free allowance for today is used up.", fatal=True)
    monkeypatch.setattr(groqvoice, "_request", request); local = local_voice(monkeypatch)
    r = voicetrial.run("groq", TRIAL.replace("Spotter say:", "Say:"), tmp_path / "out", cache=tmp_path / "c", check=lambda e, n: "")
    assert r["status"] == "stopped" and "used up" in r["why"] and used == ["first"] and local == [] and usage.backup_spent() == 0 and r["paid"] == 0
    assert config.groq_backup_key() == backup                                             # only while the step runs
    a, b, c = ("AIza" + x * 35 for x in "abc"); config.set_google_key(a); config.set_google_fallback(0, b); config.set_google_fallback(1, c); keys = []
    def grequest(path, body=None, api_key=None, timeout=90):
        keys.append(api_key or googlevoice.key()); e = googlevoice.GoogleVoiceError("Google's free allowance for today is used up.", fatal=True); raise e
    monkeypatch.setattr(googlevoice, "_request", grequest)
    r = voicetrial.run("google-flash", TRIAL, tmp_path / "out", cache=tmp_path / "c", check=lambda e, n: "")
    assert r["status"] == "stopped" and set(keys) == {a} and usage.google_fallback_spent() == 0 and r["model"] == "gemini-3.8-flash-tts"


def test_a_step_is_one_engine_and_uses_the_model_it_names(tmp_path, monkeypatch):
    monkeypatch.setattr(media, "actor_voice", lambda name: "Puppy")                       # the library gives Spotter a voice on this computer
    r = voicetrial.run("groq-own", TRIAL, tmp_path / "out", cache=tmp_path / "c")
    assert r["status"] == "skipped" and "Groq only" in r["why"] and "Spotter has Kokoro's" in r["why"]
    config.set_elevenlabs_key("k" * 32); config.set_elevenlabs_model("eleven_multilingual_v2"); sent = []
    def fake(path, body=None, api_key=None, timeout=60):
        sent.append((path, body)); n = len(body["text"]); pcm = (tone() * 32767).astype("<i2").tobytes()
        return {"audio_base64": base64.b64encode(pcm).decode(), "alignment": {"characters": list(body["text"]), "character_start_times_seconds": [0.4 * i / n for i in range(n)]}}
    monkeypatch.setattr(elevenlabs, "_request", fake)
    r = voicetrial.run("eleven-v3", TRIAL, tmp_path / "out", cache=tmp_path / "c", check=lambda e, n: "")
    assert r["status"] == "done" and {b["model_id"] for _, b in sent} == {"eleven_v3"} and r["requests"] == 4 and "[excited] You've got this!" in r["sent"]
    assert all("~eleven_v3_" in l["clip"] for l in r["lines"]) and config.elevenlabs_model() == "eleven_multilingual_v2"      # the setting is as it was


def test_a_step_is_skipped_when_the_free_allowance_would_not_cover_it(tmp_path, monkeypatch):
    config.set_groq_key("gsk_" + "a" * 40); config.set_google_key("AIza" + "a" * 35)
    monkeypatch.setattr(groqvoice, "_request", lambda *a, **k: 1 / 0); monkeypatch.setattr(googlevoice, "_request", lambda *a, **k: 1 / 0)
    usage._save({"groq": {"at": time.time(), "limit": 100, "left": 3, "next_in": 800}}); usage.used_up("google")
    r = voicetrial.run("groq", TRIAL, tmp_path / "out", cache=tmp_path / "c")
    assert r["status"] == "skipped" and "about 3 free requests" in r["why"] and r["requests"] == 0
    r = voicetrial.run("google-flash", TRIAL, tmp_path / "out", cache=tmp_path / "c")
    assert r["status"] == "skipped" and "used up" in r["why"] and "comes back" in r["why"]
    assert voicetrial.left("groq", (2, 100)) == "" and "No ElevenLabs key" in voicetrial.left("elevenlabs", (1, 1))


def test_taking_the_direction_out_leaves_the_words_and_the_pauses():
    t = voicetrial.undirected("Title: T\nFeel: warm\nSay: [excited] We *did* it! [pause 1s] [slow] Now rest.\n\n## One\nFeel: proud\nSpotter say: [playful] Hi [sic].\n")
    assert t == "Title: T\nSay: We did it! [pause 1s] [slow] Now rest.\n\n## One\nSpotter say: Hi [sic].\n"
    a, b = script.parse(TRIAL), script.parse(voicetrial.undirected(TRIAL))
    assert [s.say for s in a.slides] == [s.say for s in b.slides] and a.intro == b.intro and not b.slides[0].feel and not b.slides[0].delivery


def test_a_script_is_told_when_its_character_speaks_from_this_computer_beside_an_online_narrator(monkeypatch):
    voice = lambda text: [h["message"] for h in script.hints(script.parse(text)) if h["kind"] == "voice"]
    assert voice(S) == []                                                               # the narrator is on this computer too: nothing to say
    config.set_groq_key("gsk_" + "x" * 40)                                              # now the narrator is Groq's Hannah
    (h,) = voice(S); assert h.startswith("“Voice: Spotter = …” gives Spotter a voice made on this computer, next to a Groq narrator") and "Choose a Groq voice for Spotter" in h
    (h,) = voice(S.replace("Voice: Spotter = Puppy\n", "")); assert h.startswith("Spotter speaks with a voice made on this computer") and "Choose a Groq voice" in h    # nothing set: Puppy, said too
    monkeypatch.setattr(media, "actor_voice", lambda name: "gq:daniel")                 # the library gives him a Groq voice of his own
    (h,) = voice(S); assert "Delete the line and Spotter speaks with the Daniel voice (Groq)" in h
    assert voice(S.replace("Voice: Spotter = Puppy\n", "")) == []                       # no line: his own voice
    assert voice(S.replace("= Puppy", "= same, pitch +2")) == []                        # his own voice, lifted
    assert voice(S.replace("= Puppy", "= gq:troy")) == []                               # an online voice
    assert voice(S.replace("Spotter say: Hey you!", "Spotter animate: wave")) == []     # he says nothing: no voice to mix
    assert script.mixed_voices(script.parse(S), "af_heart") == [] and len(script.mixed_voices(script.parse(S), "gg:Zephyr")) == 1


def test_only_a_map_hint_sends_the_assistant_back_for_a_map_line():
    config.set_groq_key("gsk_" + "x" * 40)
    assert chat.new_map_hints("Title: T\n\n## One\nSay: Hi.\n", script.parse(S)) == ""                                 # a voice hint is advice, not a second paid call
    assert chat.new_map_hints("", script.parse("Title: T\n\n## One\nFeel: zebra\nSay: Hi.\n")) == ""
    assert "Map:" in chat.new_map_hints("", script.parse("Title: T\n\n## One\nNote: a map of our offices\nSay: Hi.\n"))
