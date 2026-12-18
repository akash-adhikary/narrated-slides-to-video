"""Adding a slide from the change box, at a place the author picks; and a character speaking with any narrator voice."""
import pytest
from fastapi.testclient import TestClient

from html2mp4 import chat, cli, config, media, projects, script, studio

SCRIPT = """Title: Spotter basics
Subtitle: A quick tour
Say: Welcome to the tour.

## What Spotter is
Say: Spotter answers questions about your data.
Show: Ask in plain English

## How to start
Say: Open Spotter and type a question.
Show: Type a question
"""

NEW = "## A quick example\nSay: Ask which region sold the most, and Spotter draws the chart.\nShow: Which region sold the most?"


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path / "cfg")
    monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "cfg" / "settings.json")
    monkeypatch.setattr(projects, "MODULES", tmp_path / "modules")
    monkeypatch.setattr(studio.config, "api_key_status", lambda: {"set": True})
    monkeypatch.setattr(media, "catalog_text", lambda: "")
    p = projects.create("Spotter basics", SCRIPT)
    real_get = projects.get
    monkeypatch.setattr(studio.projects, "get", lambda pid: (lambda q: q and {**q, "versions": [{"mode": "design"}]})(real_get(pid)))
    designs, asked = [], []
    monkeypatch.setattr(studio, "start_design", lambda pid, **kw: designs.append(kw) or {"id": "job1"})
    return TestClient(studio.app), p["id"], designs, asked


def fake_turn(asked, edits=None, whole=None):
    def turn(messages, current, designed, slides, module=None, library="", **kw):
        asked.append(messages[-1]["content"])
        new = whole if whole is not None else chat.apply_edits(current, edits)
        return {"script": new, "reply": "Added it.", "cost": 0.01}
    return turn


def test_a_slide_is_added_where_the_author_picked_and_only_it_is_designed(setup, monkeypatch):
    client, pid, designs, asked = setup
    monkeypatch.setattr(chat, "turn", fake_turn(asked, [{"slide": "s1", "op": "insert_after", "text": NEW}]))
    r = client.post(f"/api/projects/{pid}/add-slide", json={"request": "an example of a question", "after": "s1"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert [a["title"] for a in j["added"]] == ["A quick example"] and j["changed"] == ["s2"]
    titles = [s.title for s in script.parse(j["script"]).slides]
    assert titles == ["What Spotter is", "A quick example", "How to start"]
    assert designs[-1]["only"] == ["s2"]                                          # only the new slide is designed
    assert "right after s1 (“What Spotter is”)" in asked[-1] and "an example of a question" in asked[-1]
    assert projects.get(pid)["script"] == j["script"]


def test_the_place_can_be_given_in_the_request_or_after_the_title(setup, monkeypatch):
    client, pid, designs, asked = setup
    monkeypatch.setattr(chat, "turn", fake_turn(asked, [{"slide": "s0", "op": "insert_after", "text": NEW}]))
    j = client.post(f"/api/projects/{pid}/add-slide", json={"request": "an example", "after": "s0"}).json()
    assert [s.title for s in script.parse(j["script"]).slides][0] == "A quick example" and "after the title slide" in asked[-1]
    monkeypatch.setattr(chat, "turn", fake_turn(asked, [{"slide": "s3", "op": "insert_after", "text": "## Recap\nSay: That's it.\nShow: Recap"}]))
    j = client.post(f"/api/projects/{pid}/add-slide", json={"request": "after slide 4, a recap", "after": ""}).json()
    assert [s.title for s in script.parse(j["script"]).slides][-1] == "Recap" and "where the person says" in asked[-1]


def test_nothing_is_saved_when_other_slides_change_or_the_input_is_wrong(setup, monkeypatch):
    client, pid, designs, asked = setup
    sneaky = SCRIPT.replace("type a question", "type anything") + "\n" + NEW + "\n"
    monkeypatch.setattr(chat, "turn", fake_turn(asked, whole=sneaky))
    r = client.post(f"/api/projects/{pid}/add-slide", json={"request": "an example", "after": "s2"})
    assert r.status_code == 422 and "changed other slides" in r.json()["detail"]
    assert projects.get(pid)["script"] == SCRIPT and not designs
    assert client.post(f"/api/projects/{pid}/add-slide", json={"request": "  ", "after": "s1"}).status_code == 400
    assert client.post(f"/api/projects/{pid}/add-slide", json={"request": "x", "after": "s9"}).status_code == 400


def test_a_character_can_speak_with_any_narrator_voice_lifted_or_not(monkeypatch):
    client = TestClient(studio.app)
    monkeypatch.setattr(studio, "voice_options", lambda: [{"id": "el:cgSgspJ2msm6clMCkdW9", "name": "Jessica", "desc": "Playful", "engine": "ElevenLabs"},
                                                          {"id": "af_heart", "name": "Heart", "desc": "Warm", "engine": "Kokoro (on this computer)"}])
    v = client.get("/api/voices/characters").json()["voices"]
    assert (v[0]["id"], v[1]["id"]) == ("male", "puppy") and v[0]["pitched"] and v[1]["pitched"] and {"el:cgSgspJ2msm6clMCkdW9", "af_heart"} <= {x["id"] for x in v}
    assert {x["group"] for x in v} >= {"Character voices (on this computer)", "ElevenLabs", "Kokoro (on this computer)"}
    assert script.voice_id("el:cgSgspJ2msm6clMCkdW9 +4") == "el:cgSgspJ2msm6clMCkdW9|4|1"
    assert script.voice_id("af_heart +2") == "af_heart|2|1" and script.voice_id("el:cgSgspJ2msm6clMCkdW9") == "el:cgSgspJ2msm6clMCkdW9"
    assert cli.split_voice(script.voice_id("el:cgSgspJ2msm6clMCkdW9 -2")) == ("el:cgSgspJ2msm6clMCkdW9", -2.0, 1.0)
