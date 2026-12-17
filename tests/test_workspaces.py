"""Private workspaces in the hosted Studio: each person's modules, media, videos and jobs are theirs alone, background work happens in
its owner's folders, and on a laptop (no sign-in) nothing changes."""
import io, pathlib, threading, time

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from html2mp4 import auth, cli, config, media, projects, studio, workspace

H = {"X-Studio-Request": "1"}


@pytest.fixture
def two(tmp_path, monkeypatch):
    """Alice and Bob, each signed in, in a Studio with sign-in on."""
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path / "config")
    monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "config" / "settings.json")
    monkeypatch.setenv("HTML2MP4_LOGIN", "1")
    monkeypatch.setenv("HTML2MP4_USERS", str(tmp_path / "users"))
    monkeypatch.setattr(studio, "save_jobs", lambda: None)
    auth._fails.clear()
    people = {}
    for name in ("alice", "bob"):
        user, temp = auth.add_user(name)
        c = TestClient(studio.app, base_url="https://testserver", follow_redirects=False)
        c.post("/api/auth/login", json={"username": name, "password": temp}, headers=H)
        c.post("/api/auth/password", json={"current": temp, "new": f"{name}-own-password"}, headers=H)
        people[name] = (c, user)
    yield people, tmp_path
    for table in (studio.jobs, studio.design_jobs, studio.chat_jobs, studio.media_jobs):
        for k in [k for k, j in table.items() if j.get("owner") in (people["alice"][1]["id"], people["bob"][1]["id"])]: table.pop(k, None)


class Stop(Exception):
    """Ends the video worker's loop in a test."""


def png():
    buf = io.BytesIO(); Image.new("RGB", (40, 30), (200, 40, 40)).save(buf, "PNG"); return buf.getvalue()


def test_modules_are_private(two):
    (people, root) = two; alice, bob = people["alice"][0], people["bob"][0]
    pid = alice.post("/api/projects", json={"name": "Onboarding"}, headers=H).json()["id"]
    assert (root / "users" / str(people["alice"][1]["id"]) / "modules" / pid / "project.json").exists()
    assert [p["id"] for p in alice.get("/api/projects").json()] == [pid]
    assert bob.get("/api/projects").json() == []
    assert bob.get(f"/api/projects/{pid}").status_code == 404                                    # ids are guessable: not found for others
    assert bob.get(f"/api/projects/{pid}/module.html").status_code == 404
    assert bob.post("/api/projects", json={"name": "Onboarding"}, headers=H).status_code == 200  # the same name is fine: separate workspaces


def test_media_is_private(two):
    (people, root) = two; alice, bob = people["alice"][0], people["bob"][0]
    item = alice.post("/api/media", files=[("files", ("red.png", png(), "image/png"))], headers=H).json()["items"][0]
    assert (root / "users" / str(people["alice"][1]["id"]) / "media" / item["file"]).exists()
    assert [i["id"] for i in alice.get("/api/media").json()["items"]] == [item["id"]]
    assert bob.get("/api/media").json()["items"] == []
    for path in (f"/api/media/{item['id']}/file", f"/api/media/{item['id']}/preview", f"/api/media/{item['id']}/download"):
        assert bob.get(path).status_code == 404 and alice.get(path).status_code == 200


def test_videos_and_jobs_are_private_and_made_in_the_owners_folder(two, monkeypatch):
    (people, root) = two; alice, bob = people["alice"][0], people["bob"][0]
    html = (pathlib.Path(studio.__file__).parents[2] / "examples" / "example.html").read_bytes()
    up = alice.post("/api/inspect", files={"file": ("example.html", html, "text/html")}, headers=H).json()
    assert (root / "users" / str(people["alice"][1]["id"]) / "uploads" / up["upload_id"]).is_dir()
    assert bob.post("/api/jobs", json={"upload_id": up["upload_id"], "voice": "af_heart"}, headers=H).status_code == 404  # not Bob's upload
    q = []
    monkeypatch.setattr(studio.queues["video"], "put", q.append)
    job = alice.post("/api/jobs", json={"upload_id": up["upload_id"], "voice": "af_heart", "music": "none"}, headers=H).json()
    jid = job["id"]
    assert "ws" not in job and job["owner"] == people["alice"][1]["id"]
    assert [j["id"] for j in alice.get("/api/jobs").json()] == [jid] and bob.get("/api/jobs").json() == []
    assert bob.get(f"/api/jobs/{jid}").status_code == 404 and bob.post(f"/api/jobs/{jid}/cancel", headers=H).status_code == 404
    assert bob.get("/api/active").json() == [] and [j["id"] for j in alice.get("/api/active").json()] == [jid]
    assert bob.post(f"/api/jobs/{jid}/reopen", headers=H).status_code == 404

    def convert(html, out, *a, **k):                         # the video worker, with the recording faked: where does it write?
        out = pathlib.Path(out); out.write_bytes(b"mp4")
        for ext in ("srt", "vtt"): out.with_suffix("." + ext).write_text("")
        return {"mp4": out, "srt": out.with_suffix(".srt"), "vtt": out.with_suffix(".vtt"), "duration": 1.0}
    monkeypatch.setattr(cli, "convert", convert)
    monkeypatch.setattr(studio, "make_package", lambda *a, **k: None)
    real = studio.queues["video"]
    class One:                                               # hands the worker this one job, then stops it
        def __init__(self): self.n = 0
        def get(self):
            self.n += 1
            if self.n > 1: raise Stop
            return jid
    monkeypatch.setitem(studio.queues, "video", One())
    def run():
        try: studio.worker("video")
        except Stop: pass
    t = threading.Thread(target=run, daemon=True)
    t.start(); t.join(10)
    monkeypatch.setitem(studio.queues, "video", real)
    done = alice.get(f"/api/jobs/{jid}").json()
    assert done["status"] == "done", done
    assert pathlib.Path(done["files"]["mp4"]).is_relative_to(root / "users" / str(people["alice"][1]["id"]) / "videos")
    assert bob.get(f"/api/jobs/{jid}/file/mp4").status_code == 404 and alice.get(f"/api/jobs/{jid}/file/mp4").status_code == 200
    assert alice.post(f"/api/jobs/{jid}/reveal", headers=H).status_code == 404                  # the server's folders aren't yours to open


def test_design_chat_and_media_jobs_are_only_their_owners(two):
    (people, _) = two; alice, bob = people["alice"][0], people["bob"][0]
    aid = people["alice"][1]["id"]
    studio.design_jobs["dj"] = {"id": "dj", "project": "p", "status": "running", "progress": 0.1, "label": "x", "created": time.time(),
                                "phase": "plan", "activity": [], "thoughts": {}, "owner": aid}
    studio.chat_jobs["cj"] = {"id": "cj", "status": "running", "reply": "", "created": time.time(), "owner": aid}
    studio.media_jobs["mj"] = {"id": "mj", "status": "running", "label": "x", "created": time.time(), "owner": aid}
    for path in ("/api/write/jobs/dj", "/api/write/chat/cj", "/api/media/jobs/mj"):
        assert bob.get(path).status_code == 404 and alice.get(path).status_code == 200
    assert [j["id"] for j in alice.get("/api/write/active").json()] == ["dj"] and bob.get("/api/write/active").json() == []


def test_background_threads_work_in_their_owners_workspace():
    ws = {"user_id": 7, "username": "alice", "root": "/data/users/7"}
    seen = []
    with workspace.using(ws):
        workspace.thread(lambda: seen.append((workspace.owner(), projects.root(), media._dir()))).join(5)
    assert seen == [(7, pathlib.Path("/data/users/7/modules"), pathlib.Path("/data/users/7/media"))]
    plain = []
    threading.Thread(target=lambda: plain.append(workspace.owner())).start(); time.sleep(0.1)
    assert plain == [None]                                                                       # a plain thread has nobody's workspace


def test_on_a_laptop_the_folders_are_the_usual_ones(monkeypatch):
    monkeypatch.delenv("HTML2MP4_LOGIN", raising=False)
    assert workspace.current() is None and workspace.owner() is None
    assert projects.root() == projects.MODULES and media._dir() == media.MEDIA
    assert studio.uploads_dir() == studio.UPLOADS and studio.output_dir() == studio.OUTPUT
    assert workspace.mine({"owner": 3}) and workspace.mine({})


def test_a_problem_report_holds_only_your_own_errors(two, monkeypatch):
    """The error log is one file for the whole server; two people can have a module with the same id."""
    from html2mp4 import cli, report
    (people, root) = two; alice, bob = people["alice"][0], people["bob"][0]
    monkeypatch.setattr(cli, "CACHE", root / "cache")
    pids = [c.post("/api/projects", json={"name": "Plan"}, headers=H).json()["id"] for c in (alice, bob)]
    assert pids[0] == pids[1]
    with workspace.using(workspace.for_user(people["alice"][1])):
        report.note_error("design", "alice-module-secret", pids[0]); report.note_error("video", "alice-general-secret")
    report.note_error("start-up", "server-detail")                                                  # nobody's: left out of everyone's report
    def text(c, project): return c.post("/api/report", json={"project": project, "preview": True}, headers=H).json()["text"]
    assert "alice-module-secret" in text(alice, pids[0]) and "alice-general-secret" in text(alice, None)
    for project in (pids[1], None): assert "alice" not in text(bob, project) and "server-detail" not in text(bob, project)


def test_an_unexpected_failure_is_noted_for_the_person_it_happened_to(two, monkeypatch):
    from html2mp4 import cli, report
    (people, root) = two; alice = people["alice"][0]
    monkeypatch.setattr(cli, "CACHE", root / "cache")
    def broken(*a, **k): raise RuntimeError("boom")
    monkeypatch.setattr(studio.projects, "listing", broken)
    with pytest.raises(RuntimeError): alice.get("/api/projects")
    with workspace.using(workspace.for_user(people["alice"][1])): assert "boom" in report.errors()[-1]["message"]
    with workspace.using(workspace.for_user(people["bob"][1])): assert report.errors() == []


def test_a_script_being_formatted_is_private(two):
    (people, _) = two; alice, bob = people["alice"][0], people["bob"][0]
    studio.format_jobs["fmt1"] = {"id": "fmt1", "status": "done", "result": {"script": "secret"}, "created": time.time(), "owner": people["alice"][1]["id"]}
    try:
        assert alice.get("/api/write/format/fmt1").json() == {"id": "fmt1", "status": "done", "result": {"script": "secret"}}
        assert bob.get("/api/write/format/fmt1").status_code == 404
    finally: studio.format_jobs.pop("fmt1")
