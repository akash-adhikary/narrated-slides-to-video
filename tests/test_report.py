"""Report a problem: what it holds, and what it must never hold."""
import io, json, pathlib, zipfile
import pytest
from fastapi.testclient import TestClient
from html2mp4 import ai, chat, cli, config, projects, report, studio

SCRIPT = "Title: T\nSay: Hi.\n\n## A\nSay: Ready? [pause 2s] Go.\n"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path / "config"); monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "config" / "settings.json")
    monkeypatch.setattr(projects, "MODULES", tmp_path / "modules"); monkeypatch.setattr(cli, "CACHE", tmp_path / "cache")
    config.set_api_key("sk-ant-test-key-1234567890")
    return TestClient(studio.app)


def _turn(pid, said, result=None, error=None, monkeypatch=None):
    def fake(*a, **k):
        if error: raise error
        return result
    monkeypatch.setattr(chat, "turn", fake)
    job = {}; studio.run_chat(job, studio.ChatIn(messages=[{"role": "user", "content": said}], script=SCRIPT, project_id=pid), False, {}); return job


def test_every_turn_is_kept_with_its_time_even_after_new_chat(client, monkeypatch):
    p = projects.create("T", SCRIPT)
    ok = {"reply": "Done.", "summary": ["Added a pause"], "visual_requests": [], "cost": 0.02, "script": SCRIPT}
    for k in range(70): _turn(p["id"], f"ask {k}", ok, monkeypatch=monkeypatch)
    _turn(p["id"], "and this", error=ai.AIError("rate limit"), monkeypatch=monkeypatch)
    client.put(f"/api/projects/{p['id']}/chat", json={"items": []})                              # New chat
    log = projects.chat_history(p["id"])
    assert len(log) == 71 and all(t["at"] for t in log) and log[0]["said"] == "ask 0" and log[-1]["error"] == "rate limit"
    text = client.post("/api/report", json={"project": p["id"], "note": "no pause", "preview": True}).json()["text"]
    assert "no pause" in text and "ask 0" in text and "Added a pause" in text and "rate limit" in text and "[pause 2s]" in text
    projects.delete(p["id"]); assert projects.chat_history(p["id"]) == []


def test_a_report_never_holds_keys_pictures_or_the_user_name(client, monkeypatch):
    p = projects.create("T", SCRIPT); home = str(pathlib.Path.home())
    _turn(p["id"], "my key is sk-ant-test-key-1234567890 and gsk_abcdefghijklmnop1234", {"reply": f"See {home}/x data:image/png;base64,{'A' * 400}", "cost": 0}, monkeypatch=monkeypatch)
    report.note_error("video", f"failed at {home}/y with sk-ant-test-key-1234567890", p["id"])
    z = zipfile.ZipFile(io.BytesIO(client.post("/api/report", json={"project": p["id"]}).content)); everything = "".join(z.read(n).decode() for n in z.namelist())
    assert "report.md" in z.namelist() and "conversation.json" in z.namelist() and "errors.json" in z.namelist()
    for secret in ("sk-ant-test-key", "gsk_abc", home, "A" * 100): assert secret not in everything
    assert "[key removed]" in everything


def test_what_is_unticked_is_left_out(client, monkeypatch):
    p = projects.create("T", SCRIPT); _turn(p["id"], "private words", {"reply": "ok", "cost": 0}, monkeypatch=monkeypatch)
    files = report.build(p["id"], chat=False, script=False); assert "private words" not in "".join(files.values()) and "Ready?" not in "".join(files.values())
    assert client.post("/api/report", json={"preview": True}).json()["text"].startswith("# Problem report")        # with no module open


def test_only_this_modules_errors_are_in_its_report(client):
    report.note_error("video", "mine", "a"); report.note_error("video", "someone else's", "b"); report.note_error("Studio", "general")
    assert [e["message"] for e in report.errors("a")] == ["mine", "general"]
