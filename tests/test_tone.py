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
