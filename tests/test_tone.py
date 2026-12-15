"""The writing tone: a Studio default (with house style notes) and a module's own, given to the assistant and the slide designer."""
import pytest
from fastapi.testclient import TestClient

from html2mp4 import chat, config, design, projects, script, studio


@pytest.fixture(autouse=True)
def own_config(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path / "cfg")
    monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "cfg" / "settings.json")
    monkeypatch.setattr(projects, "MODULES", tmp_path / "modules")


def test_the_default_tone_is_the_chill_startup_one_and_can_change():
    assert config.writing_tone() == "chill" and set(config.TONES) >= {"professional", "friendly", "chill", "witty", "sassy", "inspiring"}
    config.set_writing_tone("sassy")
    assert config.writing_tone() == "sassy"
    with pytest.raises(ValueError): config.set_writing_tone("rude")
    config.set_house_style("  We say   folks, not employees.  ")
    assert config.house_style() == "We say folks, not employees."
    t = config.tone_text()
    assert t.startswith("Writing tone: Sassy.") and "folks" in t and "never at the viewer" in t and "handled straight" in t
    assert config.tone_text("professional").startswith("Writing tone: Professional.")          # a module's own tone wins
    config.set_house_style("")
    assert "House style" not in config.tone_text()


def test_the_assistant_is_told_the_modules_tone():
    assert chat.context("", False, {}, {"name": "M", "tone": "witty"}).startswith("Writing tone: Witty.")
    assert chat.context("", False, {}, None).startswith("Writing tone: Chill startup.")
    assert "Rewrite" not in chat.SYSTEM or "in the tone" in chat.SYSTEM
    assert "Don't reword\n  lines nobody asked you to change just because the tone differs" in chat.SYSTEM


def test_the_designer_uses_the_tone_only_for_its_own_words():
    import inspect
    src = inspect.getsource(design.design)
    assert "config.tone_text(tone)" in src and "only for the few words you add yourself" in src and "used exactly as written" in src
    assert "tone=p.get(\"tone\")" in inspect.getsource(studio.run_design)


def test_settings_and_a_modules_own_tone():
    client = TestClient(studio.app)
    t = client.get("/api/settings").json()["tone"]
    assert t["tone"] == "chill" and [x["id"] for x in t["tones"]][:3] == ["professional", "friendly", "chill"]
    r = client.put("/api/settings/tone", json={"tone": "witty", "house_style": "Keep it kind."}).json()
    assert r["tone"] == "witty" and r["house_style"] == "Keep it kind."
    assert client.put("/api/settings/tone", json={"tone": "rude"}).status_code == 400
    p = client.post("/api/projects", json={"name": "Tone test"}).json()
    v = client.get(f"/api/projects/{p['id']}").json()
    assert v["tone"] == "" and v["default_tone"] == "witty"
    assert client.patch(f"/api/projects/{p['id']}", json={"tone": "sassy"}).json()["tone"] == "sassy"
    assert client.get(f"/api/projects/{p['id']}").json()["tone"] == "sassy"
    assert client.patch(f"/api/projects/{p['id']}", json={"tone": "rude"}).status_code == 400
    assert client.patch(f"/api/projects/{p['id']}", json={"tone": ""}).json()["tone"] == ""   # back to the default


def test_the_chat_route_passes_the_modules_tone(monkeypatch):
    client = TestClient(studio.app)
    monkeypatch.setattr(config, "api_key_status", lambda: {"set": True})
    p = client.post("/api/projects", json={"name": "Chat tone"}).json()
    client.patch(f"/api/projects/{p['id']}", json={"tone": "inspiring"})
    seen = {}
    def fake_turn(messages, script_text, designed, slides, on_reply=None, module=None, **k):
        seen["module"] = module; return {"reply": "ok", "script": None, "cost": 0, "suggestions": []}
    monkeypatch.setattr(chat, "turn", fake_turn)
    j = client.post("/api/write/chat", json={"messages": [{"role": "user", "content": "Write it"}], "script": "", "project_id": p["id"]}).json()
    import time
    for _ in range(50):
        if client.get(f"/api/write/chat/{j['id']}").json()["status"] != "running": break
        time.sleep(0.05)
    assert seen["module"]["tone"] == "inspiring"


# ---- every tone written ahead, so switching is one click ----
from types import SimpleNamespace

from html2mp4 import tones

BASE = """Title: Data basics
Say: Welcome.

## Why data
Say: Data helps you decide. It is everywhere.
Show: Decide faster

## Next steps
Say: Ask a question today.
Show: Ask away
"""


def sassy(text):
    return text.replace("Data helps you decide.", "Data? It decides faster than your gut.").replace("Ask a question today.", "Go on, ask it already.")


def test_playful_tones_stay_on_the_topic():
    for t in ("witty", "sassy", "chill"):
        txt = config.tone_text(t)
        assert "Stay on the topic" in txt and "not from tangents" in txt and "At most one joke or aside per slide" in txt
    assert "never a detour" in config.TONES["witty"][2] and "never a side trip" in config.TONES["sassy"][2]


def test_the_other_tones_are_written_from_the_script_and_switching_is_instant(monkeypatch):
    calls = []
    def turn(msgs, current, designed, slides, module=None, **kw):
        calls.append((module["tone"], msgs[-1]["content"]))
        return {"script": sassy(current) if module["tone"] == "sassy" else current.replace("Welcome.", f"Welcome, {module['tone']}."), "cost": 0.02}
    monkeypatch.setattr(chat, "turn", turn)
    monkeypatch.setattr(config, "api_key_status", lambda: {"set": True})
    p = projects.create("Data basics", BASE)
    later = []
    monkeypatch.setattr(tones, "START", lambda f, *x: later.append((f, x)))
    client = TestClient(studio.app)
    s = client.post(f"/api/projects/{p['id']}/tones", json={"script": BASE}).json()
    assert s["usable"] and s["base_tone"] == "chill" and s["current"] == "chill"
    assert s["tones"]["chill"] == "ready" and s["tones"]["sassy"] == "working" and len(later) == len(config.TONES) - 1
    assert client.post(f"/api/projects/{p['id']}/tones/pick", json={"script": BASE, "tone": "sassy"}).status_code == 409   # not written yet
    for f, x in later: f(*x)
    assert "same number of narration lines" in calls[0][1] and "on the topic" in calls[0][1]
    s = client.post(f"/api/projects/{p['id']}/tones", json={"script": BASE, "start": False}).json()
    assert set(s["tones"].values()) == {"ready"} and s["cost"] == 0.1
    r = client.post(f"/api/projects/{p['id']}/tones/pick", json={"script": BASE, "tone": "sassy"}).json()
    assert "decides faster than your gut" in r["script"] and projects.get(p["id"])["tone"] == "sassy"
    s = client.post(f"/api/projects/{p['id']}/tones", json={"script": r["script"], "start": False}).json()
    assert s["current"] == "sassy" and s["base_tone"] == "chill"                   # still the same family: switching back is instant
    back = client.post(f"/api/projects/{p['id']}/tones/pick", json={"script": r["script"], "tone": "chill"}).json()
    assert back["script"] == BASE
    later.clear()
    client.post(f"/api/projects/{p['id']}/tones", json={"script": BASE, "tone": "sassy", "force": True})       # "Rewrite": only that one again
    assert len(later) == 1 and later[0][1][3] == "sassy"
    edited = BASE.replace("Welcome.", "Hello there.")
    s = client.post(f"/api/projects/{p['id']}/tones", json={"script": edited, "start": False}).json()
    assert s["base_tone"] is None and set(s["tones"].values()) == {"waiting"}       # a hand edit: the tones are written again from it


def test_a_tone_version_that_changes_the_slides_is_not_used(monkeypatch):
    monkeypatch.setattr(config, "api_key_status", lambda: {"set": True})
    p = projects.create("Data basics", BASE)
    assert tones.same_shape(BASE, sassy(BASE)) == ""
    assert "narration lines" in tones.same_shape(BASE, BASE.replace("Say: Ask a question today.\n", "Say: Ask a question today.\nSay: Really.\n"))
    assert "on-screen" in tones.same_shape(BASE, BASE.replace("Decide faster", "Decide now"))
    tries = []
    def bad(msgs, current, *a, **k): tries.append(msgs[-1]["content"]); return {"script": current.replace("Ask away", "Go"), "cost": 0.01}
    d = {"base": BASE, "base_hash": tones.digest(BASE), "base_tone": "chill", "variants": {}, "failed": {}}
    tones._save(p["id"], d); tones.RUNNING.add((p["id"], d["base_hash"], "witty"))
    tones.write(p["id"], d["base_hash"], BASE, "witty", turn=bad)
    assert len(tries) == 2 and "can't be used" in tries[1]
    s = tones.status(p["id"], BASE)
    assert s["tones"]["witty"] == "failed" and "on-screen" in s["errors"]["witty"]


def test_the_assistant_says_when_it_starts_writing_the_script():
    seen = []
    def call(system, content, schema, on_text=None, **kw):
        on_text('{"reply": "Sure, adding it."'); on_text('{"reply": "Sure, adding it.", "edits": [{"slide"')
        return {"reply": "Sure, adding it.", "script": None, "edits": [], "summary": [], "visual_requests": [], "suggestions": []}, SimpleNamespace(input_tokens=0, output_tokens=0)
    chat.turn([{"role": "user", "content": "hi"}], BASE, call=lambda *a, **k: call(*a, **k), on_stage=seen.append)
    assert seen == ["script"]
