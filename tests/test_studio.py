import pathlib
import re
import time
import pytest
from fastapi.testclient import TestClient
from html2mp4 import config, projects, script, studio


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path / "config")
    monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "config" / "settings.json")
    monkeypatch.setattr(projects, "MODULES", tmp_path / "modules")
    monkeypatch.setattr(studio, "UPLOADS", tmp_path / "uploads")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    studio.design_jobs.clear()
    return TestClient(studio.app)


def wait(client, job, seconds=120):
    end = time.time() + seconds
    while time.time() < end:
        j = client.get(f"/api/write/jobs/{job['id']}").json()
        if j["status"] in ("done", "failed"): return j
        time.sleep(0.5)
    raise AssertionError("job did not finish")


def test_parse_and_errors(client):
    ok = client.post("/api/write/parse", json={"script": script.EXAMPLE}).json()
    assert ok["title"] == "Giving Feedback That Lands" and len(ok["slides"]) == 3 and ok["sentences"] == 7
    assert [s["id"] for s in ok["slides"]] == ["s1", "s2", "s3"]
    bad = client.post("/api/write/parse", json={"script": "Title: T"})
    assert bad.status_code == 422 and "no slides" in bad.json()["detail"]


def test_designing_needs_a_key_but_quick_layout_does_not(client):
    r = client.post("/api/write/generate", json={"script": script.EXAMPLE, "mode": "design"})
    assert r.status_code == 400 and "API key" in r.json()["detail"]
    assert client.post("/api/write/review", json={"script": script.EXAMPLE}).status_code == 400


def test_quick_layout_to_video_handoff(client):
    r = client.post("/api/write/generate", json={"script": script.EXAMPLE, "mode": "basic"}).json()
    pid = r["project"]
    assert wait(client, r["job"])["status"] == "done"
    p = client.get(f"/api/projects/{pid}").json()
    assert p["current"] == 1 and p["versions"][0]["mode"] == "basic" and [i for i in p["issues"] if i["severity"] == "error"] == []
    assert p["outline"]["slides"][0]["title"] == "Why feedback matters"
    page = client.get(f"/api/projects/{pid}/module.html")
    assert page.status_code == 200 and "Giving Feedback That Lands" in page.text and page.headers["cache-control"] == "no-store"
    up = client.post(f"/api/projects/{pid}/to-video").json()
    assert up["title"] == "Giving Feedback That Lands" and len(up["scenes"]) == 4 and up["project"] == pid
    assert client.get("/api/projects").json()[0]["id"] == pid
    assert client.delete(f"/api/projects/{pid}").json() == {"ok": True} and client.get("/api/projects").json() == []


def test_editing_a_quick_layout_script_makes_a_new_version(client):
    r = client.post("/api/write/generate", json={"script": script.EXAMPLE, "mode": "basic"}).json()
    wait(client, r["job"])
    edited = script.EXAMPLE.replace("Feedback is how good teams get better.", "Feedback is how teams improve.")
    u = client.put(f"/api/projects/{r['project']}/script", json={"script": edited}).json()
    assert u["changed"] == ["s1"] and wait(client, u["job"])["status"] == "done"
    p = client.get(f"/api/projects/{r['project']}").json()
    assert p["current"] == 2 and "teams improve" in p["script"]
    assert client.put(f"/api/projects/{r['project']}/script", json={"script": edited}).json()["job"] is None     # nothing changed


def test_which_slides_an_edit_touches():
    new = script.EXAMPLE.replace("Your next step", "Your first step")
    assert studio.changed_slides(script.EXAMPLE, new) == ["s3"]
    assert studio.changed_slides(script.EXAMPLE, script.EXAMPLE + "\n## Extra\nSay: More.") == ["s4"]


def test_moment_note_maps_times_to_slides():
    note = studio.moment_note(script.parse(script.EXAMPLE))
    assert "s1 (Why feedback matters) starts at about 0:00" in note and "s3 (Your next step)" in note


def test_glossary_endpoints(client):
    assert client.put("/api/settings/glossary", json={"pronunciations": {"R&D": "R and D"}, "banned": ["Old"]}).json()["banned"] == ["Old"]
    assert client.get("/api/settings/glossary").json()["pronunciations"] == {"R&D": "R and D"}


def test_script_edit_note_names_slides_and_old_narration():
    new = script.EXAMPLE.replace("Feedback is how good teams get better.", "Feedback is how teams improve.")
    note = studio.edit_note(script.EXAMPLE, new, ["s1"])
    assert "update the design of s1" in note and "0: Feedback is how good teams get better." in note
    assert studio.edit_note(script.EXAMPLE, new, []) == ""
    assert "s4 is a new slide" in studio.edit_note(script.EXAMPLE, script.EXAMPLE + "\n## Extra\nSay: More.", ["s4"])


def test_earlier_feedback_is_carried_into_later_changes():
    p = {"feedback": [{"text": "remove the HR line", "scope": ["s6"]}, {"text": "use larger cards", "scope": "all"},
                      {"text": "unrelated to s2", "scope": ["s3"]}, {"text": "the new request", "scope": ["s6"]}]}
    note = studio.history_note(p, ["s6"], "the new request")
    assert "remove the HR line (slides s6)" in note and "use larger cards" in note
    assert "unrelated to s2" not in note and "the new request" not in note
    assert studio.history_note({"feedback": []}, None, "x") == ""


def test_design_quality_endpoint(client):
    assert client.get("/api/settings").json()["design_quality"] == "balanced"
    assert client.put("/api/settings/design-quality", json={"value": "thorough"}).json() == {"design_quality": "thorough"}
    assert client.get("/api/settings").json()["design_quality"] == "thorough"
    assert client.put("/api/settings/design-quality", json={"value": "x"}).status_code == 400


def test_phase_and_eta_follow_the_stage_a_design_is_in():
    assert studio.phase_of("Designing the slides: planning the layouts") == "plan"
    assert studio.phase_of("Designing the slides (3 of 6 written)") == "write"
    assert studio.phase_of("Checking every slide, step by step") == "check"
    assert studio.phase_of("Fixing the slides (1 of 2 fixed)") == "fix"
    assert studio.eta_for({"phase": "plan", "label": "x"}) is None                    # nothing measurable while Claude plans: no invented number
    assert studio.eta_for({"phase": "write", "label": "Designing the slides (2 of 6 written)"}) == 4 * 12 + 90
    assert studio.eta_for({"phase": "review", "label": "Reviewing the design"}) == 30


def test_a_design_job_exposes_activity_and_live_thoughts(client):
    job = studio.design_jobs["j"] = {"id": "j", "project": "p", "status": "running", "progress": 0.3, "label": "Designing the slides (2 of 6 written)",
                                     "phase": "write", "created": 0, "started": 0, "activity": [{"t": 1, "kind": "plan", "text": "hello"}] * 100,
                                     "thoughts": {"a": {"label": "slides 1–2", "text": "weighing the heading", "at": 2}, "b": {"label": "slide 3", "text": "", "at": 1}}}
    j = client.get("/api/write/jobs/j").json()
    assert len(j["activity"]) == 80 and j["phase"] == "write" and j["eta"] == 4 * 12 + 90
    assert [t["label"] for t in j["thoughts"]] == ["slide 3", "slides 1–2"]


def _designed_project(client, title_script=None):
    """A project with a quick-layout version (no AI needed)."""
    r = client.post("/api/write/generate", json={"script": title_script or script.EXAMPLE, "mode": "basic"}).json()
    wait(client, r["job"]); return r["project"]


def test_motion_setting(client):
    assert client.get("/api/settings").json()["motion"] == "lively"
    assert client.put("/api/settings/motion", json={"value": "calm"}).json() == {"motion": "calm"}
    assert client.put("/api/settings/motion", json={"value": "wild"}).status_code == 400
    pid = _designed_project(client)
    assert 'data-motion="calm"' in client.get(f"/api/projects/{pid}/module.html").text


def test_download_is_a_single_attachment(client, monkeypatch):
    pid = _designed_project(client)
    monkeypatch.setattr(studio.compose, "embed_fonts", lambda page: page + "<!--fonts-->")
    r = client.get(f"/api/projects/{pid}/download")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"] and ".html" in r.headers["content-disposition"]
    assert r.text.endswith("<!--fonts-->") and "speechSynthesis" in r.text


def test_a_downloaded_module_comes_back_as_an_editable_project(client):
    pid = _designed_project(client)
    page = client.get(f"/api/projects/{pid}/module.html").text
    r = client.post("/api/projects/import", files={"file": ("m.html", page.encode(), "text/html")})
    assert r.status_code == 200, r.text
    got = r.json(); assert got["edited"] is False and got["title"] == "Giving Feedback That Lands" and got["project"] != pid
    view = client.get(f"/api/projects/{got['project']}").json()
    assert view["script"] == script.EXAMPLE and view["versions"][0]["note"] == "Imported from a file" and view["versions"][0]["mode"] == "basic"
    assert client.get(f"/api/projects/{got['project']}/module.html").text == page


def test_importing_a_changed_file_says_so_and_a_foreign_file_is_refused(client):
    pid = _designed_project(client)
    page = client.get(f"/api/projects/{pid}/module.html").text
    changed = client.post("/api/projects/import", files={"file": ("m.html", page.replace("Welcome", "Hello", 1).encode(), "text/html")}).json()
    assert changed["edited"] is True
    assert "changed outside" in client.get(f"/api/projects/{changed['project']}").json()["versions"][0]["note"]
    foreign = client.post("/api/projects/import", files={"file": ("x.html", b"<html><body>hi</body></html>", "text/html")})
    assert foreign.status_code == 422 and "Create video" in foreign.json()["detail"]


def test_import_adds_only_missing_pronunciations(client):
    config.set_glossary({"pronunciations": {"R&D": "R and D"}})
    pid = _designed_project(client)
    page = client.get(f"/api/projects/{pid}/module.html").text
    import json as _j, re as _re
    data = compose_project(page); data["pronunciations"] = {"R&D": "are and dee", "SQL": "sequel"}
    page = studio.compose.PROJECT_RE.sub(lambda m: m.group(1) + _j.dumps(data) + m.group(3), page)
    r = client.post("/api/projects/import", files={"file": ("m.html", page.encode(), "text/html")}).json()
    assert r["pronunciations_added"] == 1
    assert config.glossary()["pronunciations"] == {"R&D": "R and D", "SQL": "sequel"}               # nothing overwritten


def compose_project(page): return studio.compose.read_project(page)


def _fake_voice(monkeypatch, tmp_path, calls=None, slow=0.0):
    import numpy as np, soundfile as sf
    monkeypatch.setattr(studio.cli, "CACHE", tmp_path / "cache")
    def fake_synth(scenes, voice, speed, cache, progress=lambda f: None, pronounce=None, timings=False, status=None):
        cache.mkdir(parents=True, exist_ok=True)
        if status: status("waiting"); time.sleep(slow); status("loading")
        todo = [c for sc in scenes for c in sc["chunks"]]
        for i, c in enumerate(todo):
            progress(i / len(todo)); time.sleep(slow)
            f = studio.cli.clip_path(c, voice, speed, cache, pronounce)
            sf.write(f, np.zeros(2400, dtype="float32"), 24000); f.with_suffix(".json").write_text('[["hello", 0.1]]')
        if calls is not None: calls.append(len(todo))
    monkeypatch.setattr(studio.cli, "synthesize", fake_synth)


def _poll(client, jid, labels=None, seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        st = client.get(f"/api/narration/{jid}").json()
        if labels is not None: labels.append(st["label"])
        if st["status"] != "running": return st
        time.sleep(0.02)
    raise AssertionError("voice job did not finish")


def test_studio_voice_reports_honest_progress_then_serves_stateless_audio(client, monkeypatch, tmp_path):
    pid = _designed_project(client)
    _fake_voice(monkeypatch, tmp_path, slow=0.03)
    start = client.post(f"/api/projects/{pid}/narration").json()
    assert start["ready"] is None and start["id"]
    labels = []; st = _poll(client, start["id"], labels)
    assert st["status"] == "done" and st["times"][0][0] == [["hello", 0.1]]
    assert any("Waiting for another voice job" in l for l in labels) and any(l.startswith("Making the voice: sentence") for l in labels)
    assert st["total"] == st["done"] or st["done"] >= st["total"] - 1
    audio = client.get(st["urls"][0][0])
    assert audio.status_code == 200 and audio.headers["content-type"] == "audio/wav" and len(audio.content) > 2000
    assert client.get(f"/api/projects/{pid}/narration/audio/9/9").status_code == 404


def test_audio_addresses_survive_a_studio_restart_and_cached_voice_is_instant(client, monkeypatch, tmp_path):
    pid = _designed_project(client)
    made = []; _fake_voice(monkeypatch, tmp_path, calls=made)
    st = _poll(client, client.post(f"/api/projects/{pid}/narration").json()["id"])
    studio.narrations.clear()                                                   # what a restart does: every running job is forgotten
    assert client.get(st["urls"][1][0]).status_code == 200                     # the audio address still works
    again = client.post(f"/api/projects/{pid}/narration").json()
    assert again["id"] is None and again["ready"]["status"] == "done" and len(made) == 1       # nothing was made twice
    stale = client.get("/api/narration/gone")
    assert stale.status_code == 404 and "Press Studio voice again" in stale.json()["detail"]


def test_an_unvoiced_sentence_is_not_found_rather_than_an_error(client, monkeypatch, tmp_path):
    pid = _designed_project(client)
    monkeypatch.setattr(studio.cli, "CACHE", tmp_path / "empty-cache")
    r = client.get(f"/api/projects/{pid}/narration/audio/0/0")
    assert r.status_code == 404 and "hasn't been voiced" in r.json()["detail"]


def test_old_modules_are_served_with_the_current_player(client):
    pid = _designed_project(client)
    old = (__import__("pathlib").Path(__file__).parent / "fixtures" / "module_player_v1.html").read_text()
    (projects.folder(pid) / "versions" / "v1.html").write_text(old, encoding="utf-8")
    served = client.get(f"/api/projects/{pid}/module.html").text
    assert 'id="studiovoice"' in served and "h2m:player-js" in served and served.count('id="bar"') == 1
    assert 'id="studiovoice"' in client.get(f"/api/projects/{pid}/download").text


def test_inserting_or_removing_a_slide_keeps_the_designs_of_the_others():
    base = script.EXAMPLE
    mid = base.replace("## The SBI model", "## A new idea\nSay: Something new.\n\n## The SBI model")
    remap, changed = studio.align_slides(base, mid)
    assert changed == ["s2"] and remap == {"s1": "s1", "s3": "s2", "s4": "s3"}
    assert studio.changed_slides(base, mid) == ["s2"]
    remap, changed = studio.align_slides(mid, base)                                  # and removing it again
    assert changed == [] and remap == {"s1": "s1", "s2": "s3", "s3": "s4"}
    remap, changed = studio.align_slides(base, base.replace("Feedback is how good teams get better.", "Feedback helps teams grow."))
    assert changed == ["s1"] and remap["s1"] == "s1"                                  # an edited slide starts from its old design


def test_a_moved_design_follows_its_slide_id():
    d = {"layout": "cards", "summary": "x", "html": '<svg><defs><linearGradient id="s3-g"/></defs><path fill="url(#s3-g)"/></svg><div class="s3-box"><i class="x s3-vs"></i></div><p>s3 buckets</p>', "css": "#s3 .a{color:red}\n#s3 .s3-box{margin:0}\n#s3-g{opacity:1}"}
    moved = studio.remap_design(d, "s3", "s5")
    assert moved["css"] == "#s5 .a{color:red}\n#s5 .s3-box{margin:0}\n#s5-g{opacity:1}" and 'id="s5-g"' in moved["html"] and "url(#s5-g)" in moved["html"]
    assert 'class="s3-box"' in moved["html"] and 'class="x s3-vs"' in moved["html"] and "<p>s3 buckets</p>" in moved["html"]      # class names stay as they are
    assert moved["layout"] == "cards" and studio.remap_design(d, "s3", "s3") == d


def test_apply_runs_one_design_for_a_script_edit_and_visual_requests_together(client, monkeypatch):
    from test_design import FakeClaude
    from html2mp4 import ai
    config.set_api_key("sk-ant-test-key-1234567890")
    monkeypatch.setattr(ai, "structured", FakeClaude())
    r = client.post("/api/write/generate", json={"script": script.EXAMPLE, "mode": "design"}).json()
    assert wait(client, r["job"], 240)["status"] == "done"
    pid = r["project"]; before = projects.slides(pid)
    fake = FakeClaude(); monkeypatch.setattr(ai, "structured", fake)
    mid = script.EXAMPLE.replace("## The SBI model", "## A new idea\nShow: One · Two\nSay: Something new.\n\n## The SBI model")
    out = client.post(f"/api/projects/{pid}/apply", json={"script": mid, "requests": [{"slides": ["s3", "s99"], "request": "make it a flow"}]}).json()
    assert out["changed"] == ["s2"] and wait(client, out["job"], 240)["status"] == "done"
    sent = fake.of("revise")
    assert sorted(re.search(r"from: ([^.]*)\.", r["text"]).group(1) for r in sent) == ["s2", "s3"]      # side by side, one call per slide
    assert all("make it a flow" in r["text"] and "Visual changes" in r["text"] for r in sent)
    assert not fake.of("design")                                                   # nothing else was designed
    shown = [b["text"] for b in fake.of("check")[0]["content"] if b["type"] == "text"]                        # and the slide the request named was looked at, before and after
    assert len(fake.of("check")) == 1 and any("BEFORE, slide s3" in x for x in shown) and any("AFTER, slide s3" in x for x in shown) and not any("slide s2" in x for x in shown)
    after = projects.slides(pid)
    assert after["s1"] == before["s1"] and after["s4"]["html"] == before["s3"]["html"]      # the slide after the insert kept its design
    p = client.get(f"/api/projects/{pid}").json()
    assert p["current"] == 2 and p["versions"][-1]["note"].startswith("Assistant: script edited (1 slide) and 1 visual change") and "A new idea" in p["script"]
    # a visual request alone leaves the script alone and touches only the slide it names
    fake2 = FakeClaude(); monkeypatch.setattr(ai, "structured", fake2)
    out = client.post(f"/api/projects/{pid}/apply", json={"requests": [{"slides": ["s1"], "request": "bigger title"}]}).json()
    assert out["changed"] == [] and wait(client, out["job"], 240)["status"] == "done" and re.search(r"from: s1\.", fake2.of("revise")[0]["text"])
    assert client.post(f"/api/projects/{pid}/apply", json={}).json() == {"job": None, "changed": []}


def test_apply_refuses_visual_changes_on_a_quick_layout(client):
    config.set_api_key("sk-ant-test-key-1234567890")
    r = client.post("/api/write/generate", json={"script": script.EXAMPLE, "mode": "basic"}).json(); wait(client, r["job"])
    bad = client.post(f"/api/projects/{r['project']}/apply", json={"requests": [{"slides": ["s1"], "request": "bigger"}]})
    assert bad.status_code == 400 and "Design with Claude" in bad.json()["detail"]
    assert client.post("/api/projects/nope/apply", json={}).status_code == 404


def test_an_old_video_reopens_with_its_settings_and_the_same_video_is_never_made_twice(client, monkeypatch, tmp_path):
    """Opening a finished video brings back its module and settings (to try another voice or music on it); asking for a video that
    was already made, with the same module and settings, returns that video straight away."""
    import pathlib, inspect
    from html2mp4 import cli
    monkeypatch.setattr(studio, "save_jobs", lambda: None)
    queued = []
    monkeypatch.setattr(studio.queues["video"], "put", queued.append)
    html = (pathlib.Path(studio.__file__).parents[2] / "examples" / "example.html").read_bytes()
    up = client.post("/api/inspect", files={"file": ("example.html", html, "text/html")}).json()
    body = {"upload_id": up["upload_id"], "voice": "af_heart", "music": "bright-groove", "music_volume": "subtle", "quality": "1080p"}
    first = client.post("/api/jobs", json=body).json()
    assert queued == [first["id"]] and not first.get("reused")
    mp4 = tmp_path / "v.mp4"; mp4.write_bytes(b"x")
    studio.jobs[first["id"]].update(status="done", files={"mp4": str(mp4), "srt": str(mp4), "vtt": str(mp4)}, duration=10)
    again = client.post("/api/jobs", json=body).json()
    assert again["reused"] and again["id"] == first["id"] and len(queued) == 1                   # nothing voiced or rendered
    queued_p = []
    monkeypatch.setattr(studio.queues["preview"], "put", queued_p.append)
    pv = client.post("/api/jobs?kind=preview", json={**body, "music": "calm-focus" if "calm-focus" in studio.music_beds.STYLES else "none"}).json()
    studio.jobs[pv["id"]].update(status="done", files={"mp4": str(mp4), "srt": str(mp4), "vtt": str(mp4)}, duration=10)
    full = client.post("/api/jobs", json={**body, "music": pv["music"]}).json()
    assert not full.get("reused") and full["id"] != pv["id"] and full["kind"] == "video"          # a preview is never "the video already made"
    studio.jobs.pop(pv["id"], None); studio.jobs.pop(full["id"], None); queued.pop()
    other = client.post("/api/jobs", json={**body, "music": "upbeat-drive"}).json()
    assert not other.get("reused") and len(queued) == 2                                         # different music: a new video
    studio.jobs[first["id"]]["voice_note"] = "Google's free allowance for today is used up."
    assert not client.post("/api/jobs", json=body).json().get("reused")                         # made in a fallback voice: not it
    r = client.post(f"/api/jobs/{first['id']}/reopen").json()
    assert r["upload"]["title"] == up["title"] and r["upload"]["upload_id"] != up["upload_id"]
    assert r["settings"] == {"voice": "af_heart", "speed": 0.9, "music": "bright-groove", "music_volume": "subtle", "quality": "1080p", "burn": False, "cast": {}}
    studio.jobs[first["id"]]["html_path"] = str(tmp_path / "gone.html")
    assert client.post(f"/api/jobs/{first['id']}/reopen").status_code == 410
    src = inspect.getsource(cli.render_video)
    assert 'work / f"video-{key[:16]}.mp4"' in src and "KEEP_RENDERS" in src and cli.KEEP_RENDERS >= 3   # a few voices kept to switch back to
    for j in (first["id"], other["id"]): studio.jobs.pop(j, None)


def test_a_video_package_has_everything_and_opens_again_without_a_voice_service(client, monkeypatch, tmp_path):
    """Every video is saved in its own folder with its page, module file, script, settings and voice clips; opening that folder
    (or a .zip of it) brings the module back, puts the clips back in the voice cache and returns the settings."""
    import json as js, pathlib, zipfile, io
    from html2mp4 import cli, package
    monkeypatch.setattr(cli, "CACHE", tmp_path / "cache")
    page = (pathlib.Path(studio.__file__).parents[2] / "examples" / "example.html").read_text()
    src = tmp_path / "up" / "example.html"; src.parent.mkdir(); src.write_text(page)
    clip = tmp_path / "clips" / "gq-hannah_0.9_abc123.wav"; clip.parent.mkdir(); clip.write_bytes(b"RIFFfake"); clip.with_suffix(".json").write_text("[]")
    folder = tmp_path / "out" / "Example"; folder.mkdir(parents=True); (folder / "Example.mp4").write_bytes(b"mp4")
    job = {"html_path": str(src), "voice": "gq:hannah", "voice_requested": "gq:hannah", "speed": 0.9, "music": "tech-pulse", "music_volume": "subtle",
           "quality": "1080p", "title": "Example"}
    res = {"mp4": folder / "Example.mp4", "title": "Example", "duration": 61.2, "voice": "gq:hannah", "narration": [str(clip)]}
    package.write(folder, job, res, module_doc=None)
    names = sorted(p.name for p in folder.iterdir())
    assert names == ["Example.html", "Example.mp4", "README.txt", "narration", "video.json"]                 # (a page made outside the Studio has no script inside)
    how = js.loads((folder / "video.json").read_text())
    assert how["format"] == package.FORMAT and how["voice"] == "gq:hannah" and how["music"] == "tech-pulse" and how["narration"] == [clip.name]
    assert "the Hannah voice (Groq)" in (folder / "README.txt").read_text() and (folder / "narration" / clip.name).read_bytes() == b"RIFFfake"
    z = package.zip_bytes(folder)
    assert "Example/narration/gq-hannah_0.9_abc123.wav" in zipfile.ZipFile(io.BytesIO(z)).namelist()
    r = client.post("/api/packages/open", files=[("files", ("Example.zip", z, "application/zip"))])
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["clips_added"] == 1 and (cli.CACHE / "tts" / clip.name).read_bytes() == b"RIFFfake"            # no voice service needed again
    assert got["settings"] == {"voice": "gq:hannah", "speed": 0.9, "music": "tech-pulse", "music_volume": "subtle", "quality": "1080p", "burn": False, "cast": {}}
    assert got["project"] is None and got["upload"]["title"]                       # not made in the Studio: no module, but it can be made again
    files = [("files", (f"Example/{p.relative_to(folder)}", p.read_bytes(), "application/octet-stream")) for p in folder.rglob("*") if p.is_file()]
    assert client.post("/api/packages/open", files=files).status_code == 200                                    # the folder itself
    bad = client.post("/api/packages/open", files=[("files", ("x/notes.txt", b"hi", "text/plain"))])
    assert bad.status_code == 422 and "isn't a video package" in bad.json()["detail"]


def test_the_image_prefetches_every_kokoro_voice_the_studio_offers():
    from html2mp4 import cli, prefetch
    assert set(prefetch.VOICES) == set(cli.VOICES) | {v[2] for v in cli.CHARACTER_VOICES.values()}


def test_the_server_listens_where_the_container_says_and_has_a_health_check(monkeypatch):
    import inspect
    src = inspect.getsource(studio.main)
    assert 'os.environ.get("HOST", "127.0.0.1")' in src and 'os.environ["PORT"]' in src         # local: 127.0.0.1 and a free port
    assert TestClient(studio.app).get("/healthz").json() == {"ok": True}


def test_a_preview_is_made_in_1080p_whatever_the_videos_quality(client, monkeypatch):
    import pathlib
    monkeypatch.setattr(studio, "save_jobs", lambda: None)
    monkeypatch.setattr(studio.queues["preview"], "put", lambda j: None)
    html = (pathlib.Path(studio.__file__).parents[2] / "examples" / "example.html").read_bytes()
    up = client.post("/api/inspect", files={"file": ("example.html", html, "text/html")}).json()
    pv = client.post("/api/preview", json={"upload_id": up["upload_id"], "voice": "af_heart", "music": "none", "quality": "1440p"}).json()
    assert pv["kind"] == "preview" and pv["quality"] == "1080p"
    studio.jobs.pop(pv["id"], None)


def test_a_characters_voice_can_be_chosen_for_one_video(client, monkeypatch, tmp_path):
    """The Create page lists who speaks besides the narrator, with the voice the module gives them; a voice chosen there is used for
    that video only, counts as a different video, and an unknown voice is refused."""
    import numpy as np
    from html2mp4 import cli
    page = ('<meta name="generator" content="html2mp4 0.3"><title>T</title><div id="stage"><div id="s1"></div></div><script>'
            'var voices = {"Spotter": "am_puck|6|1.1", "Owl": "gq:daniel|2|1"};\nvar scenes = [\n'
            '  {id:\'s1\', who:{"1": "Spotter", "2": "Spotter", "3": "Owl"}, chunks:["Hi.", "Woof!", "Ask me.", "Hoot."]}\n];</script>')
    up = client.post("/api/inspect", files={"file": ("m.html", page.encode(), "text/html")}).json()
    assert up["cast"] == [{"name": "Spotter", "lines": 2, "choice": "puppy", "pitch": "0", "sex": "male", "picture": None},
                          {"name": "Owl", "lines": 1, "choice": "gq:daniel", "pitch": "+2", "sex": "male", "picture": None}]
    monkeypatch.setattr(studio, "save_jobs", lambda: None); monkeypatch.setattr(studio.queues["video"], "put", lambda j: None)
    body = {"upload_id": up["upload_id"], "voice": "af_heart", "music": "none"}
    a = client.post("/api/jobs", json=body).json()
    b = client.post("/api/jobs", json={**body, "cast": {"Spotter": "gq:troy +2"}}).json()
    assert a["sig"] != b["sig"] and studio.jobs[b["id"]]["cast_specs"] == {"Spotter": "gq:troy|2|1"} and b["cast"] == {"Spotter": "gq:troy +2"}
    assert client.post("/api/jobs", json={**body, "cast": {"Spotter": "nobody"}}).status_code == 400
    for j in (a, b): studio.jobs.pop(j["id"], None)
    seen = []                                                             # the video is voiced with the chosen voice; the others keep theirs
    monkeypatch.setattr(cli, "synthesize", lambda scenes, voice, *x, **k: seen.append(dict(scenes[0]["voices"])) or [[np.zeros(2400, np.float32) for _ in sc["chunks"]] for sc in scenes])
    monkeypatch.setattr(cli, "measure_page", lambda *x, **k: ([{}], [[]]))
    monkeypatch.setattr(cli, "render_video", lambda *x, **k: (_ for _ in ()).throw(RuntimeError("stop")))
    html = tmp_path / "m.html"; html.write_text(page)
    with pytest.raises(RuntimeError): cli.convert(html, tmp_path / "o.mp4", voice="af_heart", music="none", cast={"Spotter": "gq:troy|2|1"})
    assert seen[-1] == {1: "gq:troy|2|1", 2: "gq:troy|2|1", 3: "gq:daniel|2|1"}


def test_whats_new_matches_this_version(client):
    """The What's new window shows this version's notes (shown once after an update): the notes and the version never drift apart."""
    from html2mp4 import __version__
    w = client.get("/api/whatsnew").json()
    assert w["version"] == __version__ == w["studio"] and w["sections"] and all(len(i) == 2 and all(i) for s in w["sections"] for i in s["items"])
    assert f"## [{__version__}]" in (pathlib.Path(studio.__file__).parents[2] / "CHANGELOG.md").read_text()


def test_the_studio_voice_preview_never_uses_a_paid_voice(monkeypatch):
    monkeypatch.setattr(studio.config, "narrator_voice", lambda: "gq:hannah")
    assert studio.narration_voice() == studio.config.KOKORO_DEFAULT
    scenes = studio.preview_scenes([{"chunks": ["a", "b"], "voices": {1: "gq:austin", 0: "bm_daniel"}}, {"chunks": ["c"]}])
    assert scenes[0]["voices"][1] == studio.cli.join_voice("am_puck", 0, 1.10) and scenes[0]["voices"][0] == "bm_daniel"
    assert not studio.cloudvoice.online(scenes[0]["voices"][1])


def test_the_studio_voice_uses_the_real_voice_only_when_it_is_already_saved(client, monkeypatch, tmp_path):
    """Listening while writing never spends a paid voice: voices on this computer stand in. Once a video has been made, its clips are
    there and cost nothing, so the real voices are heard. A page that started with one of them keeps it."""
    import numpy as np, soundfile as sf
    from html2mp4 import cli
    monkeypatch.setattr(cli, "CACHE", tmp_path / "cache"); (tmp_path / "cache" / "tts").mkdir(parents=True)
    monkeypatch.setattr(studio.config, "narrator_voice", lambda: "gg:Puck")
    page = ('<div id="stage"><div id="s1"></div></div><script>var voices = {"Owl": "gq:daniel|2|1"};\nvar scenes = [\n'
            '  {id:\'s1\', who:{"1": "Owl"}, chunks:["Hi.", "Hoot."]}\n];</script>')
    monkeypatch.setattr(studio.projects, "get", lambda pid: {"current": 1}); monkeypatch.setattr(studio.projects, "version_html", lambda pid, v: page)
    plan = studio.narration_plan("x", None)
    assert plan[4] == "am_michael" and not studio.cloudvoice.online(plan[0][0]["voices"][1])                  # a man's voice stands in for a man's
    for f in studio.narration_plan("x", None, real=True)[3][0]: sf.write(f, np.zeros(2400, np.float32), 24000); f.with_suffix(".json").write_text("[]")
    plan = studio.narration_plan("x", None)
    assert plan[4] == "gg:Puck" and plan[0][0]["voices"][1] == "gq:daniel|2|1"
    assert "real=1" in studio.narration_ready("x", None, plan)["urls"][0][0] and studio.narration_plan("x", None, real=False)[4] == "am_michael"


def test_redesigning_one_slide_keeps_what_was_said_about_the_others():
    p = {"current": 2, "versions": [{"n": 1, "issues": []}, {"n": 2, "issues": [{"slide": "s1", "message": "too small"}, {"slide": "s2", "message": "overlap"}, {"slide": "s3", "message": "low contrast"}]}]}
    assert studio.kept_issues(p, ["s2"], None, []) == [{"slide": "s1", "message": "too small"}, {"slide": "s3", "message": "low contrast"}]
    assert studio.kept_issues(p, ["s2"], {"s1": "s1", "s3": "s2", "s4": "s3"}, []) == [{"slide": "s1", "message": "too small"}, {"slide": "s3", "message": "overlap"}, {"slide": "s4", "message": "low contrast"}]
