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


def test_documents_for_the_assistant_are_private(two):
    from html2mp4 import documents
    (people, root) = two; alice, bob = people["alice"][0], people["bob"][0]
    item = alice.post("/api/write/documents", files=[("files", ("plan.txt", b"The launch plan is a secret for now, thank you.", "text/plain"))], headers=H).json()["items"][0]
    assert (root / "users" / str(people["alice"][1]["id"]) / "documents" / f"{item['id']}.json").exists()
    with workspace.using(workspace.for_user(people["alice"][1])): assert documents.for_assistant([item["id"]])
    with workspace.using(workspace.for_user(people["bob"][1])): assert documents.for_assistant([item["id"]]) == []      # not even with its id


def test_hearing_a_slide_is_private(two, monkeypatch):
    (people, root) = two; alice, bob = people["alice"][0], people["bob"][0]
    monkeypatch.setattr(studio, "PREVIEWS", root); (root / "hear-h1.m4a").write_bytes(b"sound")
    studio.hear_jobs["h1"] = {"id": "h1", "status": "done", "title": "Secret", "created": time.time(), "owner": people["alice"][1]["id"]}
    try:
        assert alice.get("/api/write/hear/h1").json()["title"] == "Secret" and "owner" not in alice.get("/api/write/hear/h1").json()
        assert alice.get("/api/write/hear/h1/audio").content == b"sound"
        assert bob.get("/api/write/hear/h1").status_code == 404 and bob.get("/api/write/hear/h1/audio").status_code == 404
    finally: studio.hear_jobs.pop("h1")


def test_only_an_admin_changes_the_paid_keys_and_limits_and_no_key_is_ever_sent(two):
    (people, _) = two; member = people["alice"][0]; keys = ["gsk_" + "a1B2" * 12, "AIza" + "c3D4" * 9, "AIza" + "e5F6" * 9]
    config.set_groq_backup(keys[0], 3); config.set_google_fallback(0, keys[1]); config.set_google_fallback(1, keys[2])
    for method, path, body in (("PUT", "groq-backup", {"limit": 900}), ("DELETE", "groq-backup", None), ("PUT", "google-fallback", {"limit": 900}), ("PUT", "google-fallback", {"slot": 0, "key": "x" * 40}),
                               ("DELETE", "google-fallback/0", None), ("POST", "google-fallback/0/test", None), ("POST", "groq-key/test?backup=true", None)):
        assert member.request(method, f"/api/settings/{path}", json=body, headers=H).status_code == 403, path
    assert config.groq_backup()["limit"] == 3 and config.google_fallback_keys() == keys[1:]
    auth.update_user(people["bob"][1]["id"], people["alice"][1]["id"], is_admin=True)                      # an admin isn't shown them either
    saved = people["bob"][0].put("/api/settings/groq-backup", json={"limit": 4}, headers=H)
    assert saved.status_code == 200 and saved.json()["groq_backup"]["set"] and not any(k in saved.text for k in keys)
    for c in (member, people["bob"][0]):
        for path in ("/api/settings", "/api/settings/usage"):
            r = c.get(path)
            assert r.status_code == 200 and not any(k in r.text for k in keys), path
    text = member.post("/api/report", json={"note": " ".join(keys), "preview": True}, headers=H).text
    assert not any(k in text for k in keys)


def test_a_library_change_lands_in_the_persons_own_library(two, monkeypatch):
    """Nothing is written to the laptop's library: an SVG's preview for Claude, or the smoother pictures of a character that is there already."""
    (people, root) = two; alice = people["alice"][0]; shared = root / "laptop-media"
    monkeypatch.setattr(media, "MEDIA", shared)
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="80" height="40"><rect width="80" height="40" fill="red"/></svg>'
    item = alice.post("/api/media", files=[("files", ("logo.svg", svg, "image/svg+xml"))], headers=H).json()["items"][0]
    with workspace.using(workspace.for_user(people["alice"][1])): assert media.jpeg_for_claude(media.get(item["id"]))
    z = (pathlib.Path(__file__).parents[1] / "examples" / "characters" / "Spotter.h2m-character.zip").read_bytes()
    mine = root / "users" / str(people["alice"][1]["id"]) / "media"
    with workspace.using(workspace.for_user(people["alice"][1])):
        first, _ = media.import_bundle(z)
        with media._lock:                                                                         # as it was before the smoother pictures
            items = media.listing(); next(i for i in items if i["id"] == first["id"])["animated"].pop("swing"); media._save(items)
        own, notes = media.import_bundle(z)
        assert any("more smoothly" in n for n in notes) and media.path(own).parent == mine and media.path(own).exists()
    assert not shared.exists()


SCRIPT = "# Title: Trial\n\n## Slide 1: One\nSay: Hello there everyone.\n\n## Slide 2: Two\nSay: This is the second one.\n"


def test_the_new_module_actions_are_only_the_owners(two):
    """Watching, improving, timing, locking and copying a module, and asking what a change would redesign."""
    (people, root) = two; alice, bob = people["alice"][0], people["bob"][0]
    pid = alice.post("/api/projects", json={"name": "Trial"}, headers=H).json()["id"]
    home = root / "users" / str(people["alice"][1]["id"]) / "modules"
    ws = workspace.for_user(people["alice"][1])
    with workspace.using(ws):
        projects.set_script(pid, SCRIPT); m = studio.parse_or_422(SCRIPT)
        slides = {f"s{i}": {"id": f"s{i}", "layout": "text", "summary": "", "css": "", "html": f'<div data-c="0"><h2>{t}</h2></div>'} for i, t in ((1, "One"), (2, "Two"))}
        projects.save_version(pid, studio.compose.basic_module(m, config.brand(), script_text=SCRIPT), slides, "First design")
    before = {f: f.read_bytes() for f in home.rglob("*") if f.is_file()}
    base = f"/api/projects/{pid}"
    assert bob.get(f"{base}/watch").status_code == 404
    assert bob.post(f"{base}/improve", json={}, headers=H).status_code == 404
    assert bob.get(f"{base}/slides/s1/timing").status_code == 404
    assert bob.put(f"{base}/slides/s1/timing", json={"changes": {}}, headers=H).status_code == 404
    assert bob.put(f"{base}/slides/s1/lock", json={"locked": True}, headers=H).status_code == 404
    assert bob.post(f"{base}/copy", json={}, headers=H).status_code == 404
    changed = SCRIPT.replace("second one", "second and last one, quite different")
    assert "redesigns" not in bob.post("/api/write/parse", json={"script": changed, "project_id": pid}, headers=H).json()
    assert {f: f.read_bytes() for f in home.rglob("*") if f.is_file()} == before                 # and nothing of Alice's changed
    assert alice.post("/api/write/parse", json={"script": changed, "project_id": pid}, headers=H).json()["redesigns"] == 1
    assert alice.get(f"{base}/slides/s1/timing").status_code == 200
    assert alice.put(f"{base}/slides/s1/lock", json={"locked": True}, headers=H).json() == {"locked": True}
    made = alice.post(f"{base}/copy", json={}, headers=H).json()["id"]
    assert made != pid and (home / made / "project.json").exists()                              # the copy is in her folder
    assert bob.get("/api/projects").json() == [] and bob.get(f"/api/projects/{made}").status_code == 404


def test_a_drawn_illustration_lands_in_the_persons_own_library(two, monkeypatch):
    (people, root) = two; alice, bob = people["alice"][0], people["bob"][0]
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 480 480"><circle cx="240" cy="240" r="200" fill="#2770ef"/></svg>'
    monkeypatch.setattr(config, "api_key_status", lambda: {"set": True})
    monkeypatch.setattr(studio.illustrate.ai, "structured", lambda *a, **k: ({"svg": svg, "alt": "a circle"}, {}))
    monkeypatch.setattr(studio.illustrate.ai, "cost", lambda u: 0.02)
    r = alice.post("/api/media/draw", json={"what": "a circle, for unity"}, headers=H); assert r.status_code == 200, r.text
    iid = r.json()["item"]["id"]
    assert (root / "users" / str(people["alice"][1]["id"]) / "media").is_dir() and bob.get("/api/media").json()["items"] == []
    assert alice.get(f"/api/media/{iid}/file").status_code == 200 and bob.get(f"/api/media/{iid}/file").status_code == 404


def test_only_an_admin_changes_the_teams_background_and_transition(two):
    (people, _) = two; auth.update_user(people["alice"][1]["id"], None, is_admin=True) ; alice, bob = people["alice"][0], people["bob"][0]
    for name, value in (("background", "still"), ("transition", "fade"), ("motion", "calm")):
        assert bob.put(f"/api/settings/{name}", json={"value": value}, headers={**H, "X-Settings-Scope": "team"}).status_code == 403
        assert alice.put(f"/api/settings/{name}", json={"value": value}, headers={**H, "X-Settings-Scope": "team"}).status_code == 200
        assert bob.put(f"/api/settings/{name}", json={"value": value}, headers=H).status_code == 200          # his own


def test_slides_designed_side_by_side_use_their_owners_library(tmp_path):
    from html2mp4 import design
    ws = {"user_id": 7, "username": "x", "root": str(tmp_path / "7")}; seen = []
    def make(batch, name): seen.append(media._dir()); return batch, {"slides": []}
    with workspace.using(ws): design._run_batches(None, [["s1"], ["s2"], ["s3"]], make, {}, str, parallel_ok=True)
    assert seen == [tmp_path / "7" / "media"] * 3


def test_characters_are_recognised_from_their_owners_library_wherever_a_page_is_refreshed(two, monkeypatch):
    """The preview page, the page a video is made from, and the page that is watched all know that this picture is Rex, from Alice's library."""
    (people, root) = two; alice = people["alice"][0]
    iid = alice.post("/api/media", files=[("files", ("rex.png", png(), "image/png"))], headers=H).json()["items"][0]["id"]
    pid = alice.post("/api/projects", json={"name": "Trial"}, headers=H).json()["id"]
    with workspace.using(workspace.for_user(people["alice"][1])):
        items = media.listing(); items[0].update(speaker="Rex", kind="mascot", animated={"mode": "character"}); media._save(items)
        projects.set_script(pid, SCRIPT); page = studio.compose.basic_module(studio.parse_or_422(SCRIPT), config.brand(), script_text=SCRIPT)
        page = page.replace('<div class="slide-body">', f'<div class="slide-body"><img data-asset="{iid}" alt="Rex">', 1); assert f'data-asset="{iid}"' in page
        projects.save_version(pid, page, None, "First design")
    assert studio.compose.characters_in() == {}                                                 # outside her workspace nobody knows Rex
    mark = f'data-asset="{iid}" data-who="Rex"'; seen = []
    monkeypatch.setattr(studio.watch, "watch", lambda page, module: seen.append(page) or {"issues": [], "still": 0, "seconds": 1})
    assert mark in alice.get(f"/api/projects/{pid}/module.html").text
    assert alice.get(f"/api/projects/{pid}/watch").status_code == 200 and mark in seen[0]
    up = alice.post(f"/api/projects/{pid}/to-video", json={}, headers=H).json()["upload_id"]
    assert any(mark in f.read_text() for f in (root / "users" / str(people["alice"][1]["id"]) / "uploads" / up).glob("*.html"))


def test_the_web_fetches_only_the_address_it_checked(monkeypatch):
    """A name that resolves to a public address when checked and to this server's own network a moment later is never connected to the second."""
    from html2mp4 import web
    answers = iter(["93.184.215.14", "127.0.0.1", "127.0.0.1", "127.0.0.1"]); asked = []
    monkeypatch.setattr(web.socket, "getaddrinfo", lambda host, *a, **k: [(2, 1, 6, "", (next(answers), 0))])
    monkeypatch.setattr(web.socket, "create_connection", lambda addr, *a, **k: asked.append(addr[0]) or (_ for _ in ()).throw(OSError("stop")))
    with pytest.raises(web.WebError): web.get("http://rebind.example/x.png", 1000)
    import ipaddress; assert all(ipaddress.ip_address(a).is_global for a in asked)           # only ever a checked public address, never the name looked up again
    for bad in ("http://127.0.0.1:8765/api/health", "http://169.254.169.254/latest/meta-data/", "http://10.0.0.5/", "http://172.17.0.1/", "http://[::1]/", "http://user:pw@example.com/", "file:///etc/passwd"):
        monkeypatch.setattr(web.socket, "getaddrinfo", socket_getaddrinfo)
        with pytest.raises(web.WebError): web.get(bad, 1000)


import socket as _socket
socket_getaddrinfo = _socket.getaddrinfo


def test_a_web_picture_is_kept_in_the_persons_own_library_and_its_file_cannot_run_scripts(two, monkeypatch):
    from html2mp4 import web
    (people, root) = two; alice, bob = people["alice"][0], people["bob"][0]
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><script>alert(1)</script><rect width="10" height="10"/></svg>'
    monkeypatch.setattr(web, "get", lambda url, limit: (svg, "image/svg+xml", url))
    with workspace.using(workspace.for_user(people["alice"][1])), pytest.raises(web.WebError): web.keep("https://example.com/bad.svg", "Bad", "logo")       # a script: refused
    svg = svg.replace(b"<script>alert(1)</script>", b"")
    with workspace.using(workspace.for_user(people["alice"][1])): it = web.keep("https://example.com/logo.svg", "Example logo", "logo", "https://example.com/")
    assert (root / "users" / str(people["alice"][1]["id"]) / "media" / it["file"]).exists() and bob.get("/api/media").json()["items"] == []
    r = alice.get(f"/api/media/{it['id']}/file"); assert r.status_code == 200 and "sandbox" in r.headers["content-security-policy"] and r.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in alice.get(f"/api/media/{it['id']}/preview").headers.get("content-security-policy", "")
    assert bob.get(f"/api/media/{it['id']}/file").status_code == 404


# ---------------------------------------------------------------- Phase 4: your settings over the team's, keys encrypted and never shown

TEAM_KEY, OWN_KEY = "sk-ant-team-" + "T7x" * 12, "sk-ant-mine-" + "M4y" * 12
TEAM = {"X-Studio-Request": "1", "X-Settings-Scope": "team"}


def admin_and_member(two):
    (people, root) = two; auth.update_user(people["bob"][1]["id"], None, is_admin=True)
    return people["bob"][0], people["alice"][0], people, root


def test_keys_are_stored_encrypted_and_no_part_of_a_team_key_is_ever_sent(two, monkeypatch):
    admin, member, people, root = admin_and_member(two)
    monkeypatch.setattr(studio, "verify_key", lambda key: None)
    assert admin.put("/api/settings/api-key", json={"key": TEAM_KEY}, headers=TEAM).status_code == 200
    assert "enc:" in config.SETTINGS_FILE.read_text() and "T7x" not in config.SETTINGS_FILE.read_text()       # encrypted on disk
    assert config.api_key() == TEAM_KEY                                                                      # and read back
    for c, h in ((member, {}), (admin, {}), (admin, {"X-Settings-Scope": "team"})):
        r = c.get("/api/settings", headers=h); assert r.status_code == 200
        assert "T7x" not in r.text and TEAM_KEY[-4:] not in r.text and TEAM_KEY[:12] not in r.text, h
        assert r.json()["api_key"]["set"] and r.json()["api_key"]["masked"] is None
    assert member.get("/api/settings").json()["api_key"]["source"] == "team"


def test_your_own_key_is_yours_alone(two, monkeypatch):
    admin, member, people, root = admin_and_member(two)
    monkeypatch.setattr(studio, "verify_key", lambda key: None)
    admin.put("/api/settings/api-key", json={"key": TEAM_KEY}, headers=TEAM)
    r = member.put("/api/settings/api-key", json={"key": OWN_KEY}, headers=H); assert r.status_code == 200 and r.json()["source"] == "yours"
    own = root / "users" / str(people["alice"][1]["id"]) / "settings.json"
    assert own.exists() and "M4y" not in own.read_text() and oct(own.stat().st_mode)[-3:] == "600"
    with workspace.using(workspace.for_user(people["alice"][1])): assert config.api_key() == OWN_KEY
    with workspace.using(workspace.for_user(people["bob"][1])): assert config.api_key() == TEAM_KEY
    assert config.api_key() == TEAM_KEY                                                                      # work that belongs to nobody
    seen = []
    with workspace.using(workspace.for_user(people["alice"][1])): workspace.thread(lambda: seen.append(config.api_key())).join()
    assert seen == [OWN_KEY]                                                                                 # background work uses its owner's
    assert "M4y" not in admin.get("/api/settings").text and "M4y" not in admin.get("/api/settings", headers={"X-Settings-Scope": "team"}).text
    assert member.delete("/api/settings/api-key", headers=H).status_code == 200
    with workspace.using(workspace.for_user(people["alice"][1])): assert config.api_key() == TEAM_KEY      # back to the team's
    assert config.api_key() == TEAM_KEY                                                                      # which a member can't remove


def test_your_settings_are_yours_and_the_team_defaults_are_an_admins(two):
    admin, member, people, root = admin_and_member(two)
    assert member.put("/api/settings/motion", json={"value": "calm"}, headers=H).status_code == 200
    assert member.get("/api/settings").json()["motion"] == "calm" and member.get("/api/settings").json()["overridden"] == ["motion"]
    assert admin.get("/api/settings").json()["motion"] == "lively" and config.motion() == "lively"          # nobody else's changed
    assert member.put("/api/settings/hold", json={"value": "relaxed"}, headers=TEAM).status_code == 403   # a member can't touch the team's
    assert member.get("/api/settings", headers={"X-Settings-Scope": "team"}).status_code == 403
    assert admin.put("/api/settings/hold", json={"value": "relaxed"}, headers=TEAM).status_code == 200
    assert admin.put("/api/settings/motion", json={"value": "calm"}, headers=TEAM).status_code == 200
    assert member.get("/api/settings").json()["hold"] == "relaxed"                                           # follows the team where unchanged
    assert admin.get("/api/settings").json()["motion"] == "calm" and admin.get("/api/settings", headers={"X-Settings-Scope": "team"}).json()["scope"] == "team"
    assert admin.put("/api/settings/motion", json={"value": "lively"}, headers=TEAM).status_code == 200
    assert member.get("/api/settings").json()["motion"] == "calm"                                            # their own choice stays theirs
    r = member.post("/api/settings/reset", json={}, headers=H).json(); assert r["motion"] == "lively" and r["overridden"] == []
    assert admin.post("/api/settings/reset", json={}, headers=TEAM).status_code == 400


def test_a_member_changes_their_own_brand_and_resets_it_to_the_teams(two):
    admin, member, people, root = admin_and_member(two)
    assert admin.put("/api/settings/brand", json={"accent": "#112233"}, headers=TEAM).status_code == 200
    assert member.put("/api/settings/brand", json={"accent": "#445566"}, headers=H).status_code == 200
    assert member.get("/api/settings").json()["brand"]["accent"] == "#445566" and admin.get("/api/settings").json()["brand"]["accent"] == "#112233"
    (config.CONFIG_DIR / "reference.html").write_text("<p>the team's brand kit</p>")
    assert member.post("/api/settings/brand/reset", json={}, headers=H).status_code == 200
    assert member.get("/api/settings").json()["brand"]["accent"] == "#112233" and (config.CONFIG_DIR / "reference.html").exists()
    for method, path in (("POST", "/api/brandkit/apply"), ("POST", "/api/brandkit/remove"), ("POST", "/api/brandkit/analyze")):
        assert member.request(method, path, json={}, headers=H).status_code == 403, path


def test_the_teams_own_settings_cant_be_overridden_by_a_person(two):
    admin, member, people, root = admin_and_member(two)
    config.set_groq_backup("gsk_" + "b9" * 24, 3)
    own = root / "users" / str(people["alice"][1]["id"]) / "settings.json"; own.parent.mkdir(parents=True, exist_ok=True)
    own.write_text('{"groq_backup_limit": 900, "google_fallback_keys": ["AIza' + "z" * 35 + '"]}')
    with workspace.using(workspace.for_user(people["alice"][1])):
        assert config.groq_backup()["limit"] == 3 and config.google_fallback_keys() == [None, None]


def test_plain_keys_are_encrypted_at_start_and_a_wrong_secret_reads_as_no_key(two, monkeypatch):
    admin, member, people, root = admin_and_member(two)
    import json as _json
    config.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    config.SETTINGS_FILE.write_text(_json.dumps({"anthropic_api_key": TEAM_KEY, "groq_backup_key": "gsk_" + "q" * 48, "google_fallback_keys": ["AIza" + "w" * 35, None]}))
    own = root / "users" / str(people["alice"][1]["id"]) / "settings.json"; own.parent.mkdir(parents=True, exist_ok=True); own.write_text(_json.dumps({"groq_api_key": "gsk_" + "p" * 48}))
    assert config.seal_all() == 2 and config.seal_all() == 0
    for f in (config.SETTINGS_FILE, own): assert not any(x in f.read_text() for x in ("T7x", "q" * 20, "w" * 20, "p" * 20)), f
    assert config.api_key() == TEAM_KEY and config.google_fallback_keys()[0] == "AIza" + "w" * 35
    monkeypatch.setenv("SECRET_KEY", "a different secret")
    assert config.api_key() is None and config.google_fallback_keys() == [None, None]


def test_on_a_laptop_settings_are_one_plain_file_as_before(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path); monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "settings.json"); monkeypatch.delenv("HTML2MP4_LOGIN", raising=False)
    config.set_api_key(OWN_KEY); config.set_motion("calm")
    assert OWN_KEY in (tmp_path / "settings.json").read_text() and config.api_key_status()["masked"].startswith("sk-ant-")
    assert config.seal_all() == 0 and not (tmp_path / "secret.key").exists()
