"""html2mp4 Studio — a local web app for turning narrated HTML modules into videos.

usage: html2mp4-studio            # opens http://127.0.0.1:8765 in your browser
Videos are saved to ~/Downloads/Narrated Videos (override with HTML2MP4_OUTPUT).
"""
import copy, dataclasses, functools, json, os, pathlib, queue, re, shutil, socket, subprocess, sys, threading, time, uuid, webbrowser

import uvicorn
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from html2mp4 import auth, workspace, chat, ai, brandkit, cli, cloudvoice, elevenlabs, googlevoice, groqvoice, compose, config, design, direct, documents, htmlimport, illustrate, look, media, modulefile, music as music_beds, package, projects, report, review, script, tones, usage, verify, watch

HOME = cli.CACHE / "studio"
UPLOADS, PREVIEWS = HOME / "uploads", HOME / "previews"
JOBS_FILE = HOME / "jobs.json"
OUTPUT = pathlib.Path(os.environ.get("HTML2MP4_OUTPUT", pathlib.Path.home() / "Downloads" / "Narrated Videos"))


BASE_PATH = os.environ.get("HTML2MP4_BASE_PATH", "").rstrip("/")      # e.g. /studio, behind https://bizapps.thoughtspot.dev/studio/


def url(path):
    """A link to one of the Studio's own addresses, for JSON: under the base path when the Studio is served under one (see basepath.py)."""
    return BASE_PATH + path


def uploads_dir():
    """Staged modules and music: the signed-in person's own folder in the hosted Studio, else UPLOADS."""
    return workspace.folder("uploads", UPLOADS)


def output_dir():
    """Where finished videos go: the signed-in person's own folder in the hosted Studio, else OUTPUT."""
    return workspace.folder("videos", OUTPUT)
WEB = pathlib.Path(__file__).with_name("web")
SAMPLE_TEXT = "Hi there. I'll be narrating your module, clearly and at a comfortable pace."
EL_SAMPLE = "Hi there! So, where do we go next? Let me show you, it's going to be fun."
MUSIC_INFO = {
    "bright-groove": ("Bright groove", "Upbeat and energetic: drums, bouncy bass, sunny chords"),
    "upbeat-drive":  ("Upbeat drive", "Driving four-on-the-floor beat with lift"),
    "happy-ukulele": ("Happy ukulele", "Cheerful strums, claps and glockenspiel: the classic explainer sound"),
    "inspiring-piano": ("Inspiring piano", "Piano and strings that build to a gentle beat; motivating"),
    "tech-pulse":    ("Tech pulse", "Modern synth arpeggio over a light pulse; product and tech"),
    "lofi-study":    ("Lo-fi study", "Laid-back, swung beat with jazzy keys; focused learning"),
    "gentle-pulse": ("Gentle pulse", "Soft chords with a light, steady rhythm"),
    "calm-pad":     ("Calm pad", "Warm, ambient and unobtrusive"),
    "warm-keys":    ("Warm keys", "Mellow electric piano"),
}

app = FastAPI(title="html2mp4 Studio", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.middleware("http")
async def remember_failures(request, call_next):
    """A request that fails unexpectedly is noted for Report a problem (a plain refusal, like a missing title, isn't a fault)."""
    try: response = await call_next(request)
    except Exception as e:
        report.note_error(f"{request.method} {request.url.path}", e, exc=e); raise
    if response.status_code >= 500 or response.status_code == 413: report.note_error(f"{request.method} {request.url.path}", f"answered {response.status_code}")
    return response


@app.middleware("http")
async def revalidate_static(request, call_next):
    """Browsers must check for a newer page and scripts, so an update (git pull) shows up on the next reload."""
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


@app.middleware("http")
async def sign_in_gate(request, call_next):
    """In login mode (HTML2MP4_LOGIN=1, the hosted Studio) every request passes auth.gate: signed in, the Studio's request header
    on writes, a new password chosen when one is due, admin rights for admin pages and Settings changes. Off: nothing changes."""
    if not auth.enabled(): return await call_next(request)
    from starlette.concurrency import run_in_threadpool
    path = request.url.path
    status, who = await run_in_threadpool(auth.gate, path, request.method, request.cookies.get(auth.COOKIE), request.headers)
    if status:
        if path.startswith("/api/") or request.method not in auth.SAFE:
            return JSONResponse({"detail": who, "signin": status == 401, "password_change": who == "Choose a new password first."}, status_code=status)
        not_admin = status == 403 and who == "Only an admin can do that."
        return RedirectResponse("/" if not_admin else "/login", status_code=303)       # signed out, or a new password due: the sign-in page
    request.state.user = who
    if not who: return await call_next(request)
    token = workspace.use(workspace.for_user(who))                      # their own modules, media, videos, uploads and settings
    team = who["is_admin"] and (request.headers.get(auth.SCOPE_HEADER, "").strip().lower() == "team" or auth.team_path(path))
    scope = config.use_scope("team" if team else "mine")               # an admin changing the team's defaults; everyone else, their own
    try: return await call_next(request)
    finally: config.reset_scope(scope); workspace.reset(token)


# ---------------------------------------------------------------- signing in (login mode only)

def _login_only():
    if not auth.enabled(): raise HTTPException(404)


def _client_ip(request):
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "")


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    _login_only()
    user = getattr(request.state, "user", None)
    if user and not user["must_change"]: return RedirectResponse("/", status_code=303)
    return HTMLResponse((WEB / "login.html").read_text(), headers={"Cache-Control": "no-store"})


class LoginIn(BaseModel):
    username: str = ""
    password: str = ""


def _set_session(response, token):
    response.set_cookie(auth.COOKIE, token, max_age=auth.SESSION_SECONDS, httponly=True, secure=auth.secure_cookie(), samesite="lax", path="/")


@app.post("/api/auth/login")
def auth_login(body: LoginIn, request: Request):
    _login_only()
    try: token, user = auth.login(body.username, body.password, _client_ip(request))
    except auth.TooMany as e: raise HTTPException(429, str(e))
    except auth.AuthError as e: raise HTTPException(401, str(e))
    response = JSONResponse({"user": user})
    _set_session(response, token)
    return response


@app.post("/api/auth/logout")
def auth_logout(request: Request):
    _login_only()
    auth.logout(request.cookies.get(auth.COOKIE))
    response = JSONResponse({"ok": True}); response.delete_cookie(auth.COOKIE, path="/")
    return response


@app.get("/api/auth/me")
def auth_me(request: Request):
    """Who is signed in. On a laptop (no login) the Studio has no users: {"enabled": false}."""
    if not auth.enabled(): return {"enabled": False, "user": None}
    return {"enabled": True, "user": getattr(request.state, "user", None)}


class PasswordIn(BaseModel):
    current: str = ""
    new: str = ""


@app.post("/api/auth/password")
def auth_password(body: PasswordIn, request: Request):
    _login_only()
    user = request.state.user
    try: return {"user": auth.change_password(user["id"], body.current, body.new, keep_token=request.cookies.get(auth.COOKIE))}
    except auth.AuthError as e: raise HTTPException(400, str(e))


# ---------------------------------------------------------------- the admin page (login mode, admins only: see auth.gate)

@app.get("/admin", response_class=HTMLResponse)
def admin_page():
    _login_only()
    return HTMLResponse((WEB / "admin.html").read_text(), headers={"Cache-Control": "no-store"})


@app.get("/api/admin/users")
def admin_users():
    _login_only()
    return {"users": auth.users()}


class NewUserIn(BaseModel):
    username: str
    admin: bool = False


@app.post("/api/admin/users")
def admin_add_user(body: NewUserIn):
    _login_only()
    try: user, temp = auth.add_user(body.username, body.admin)
    except auth.AuthError as e: raise HTTPException(400, str(e))
    return {"user": user, "temporary_password": temp}


@app.post("/api/admin/users/{uid}/reset")
def admin_reset_password(uid: int):
    _login_only()
    try: return {"temporary_password": auth.reset_password(uid)}
    except auth.AuthError as e: raise HTTPException(404, str(e))


class UserChangeIn(BaseModel):
    disabled: bool | None = None
    admin: bool | None = None


@app.patch("/api/admin/users/{uid}")
def admin_update_user(uid: int, body: UserChangeIn, request: Request):
    _login_only()
    try: return {"user": auth.update_user(uid, request.state.user["id"], disabled=body.disabled, is_admin=body.admin)}
    except auth.AuthError as e: raise HTTPException(400, str(e))
jobs: dict[str, dict] = {}
# two lanes so a quick preview never waits behind a full video; each lane does one job at a time
queues: dict[str, "queue.Queue[str]"] = {"video": queue.Queue(), "preview": queue.Queue()}
cancels: dict[str, threading.Event] = {}
PREVIEW_SECONDS = 10
ACTIVE = ("queued", "running", "cancelling")


# ---------------------------------------------------------------- helpers

def save_jobs():
    HOME.mkdir(parents=True, exist_ok=True)
    keep = {k: j for k, j in jobs.items() if j.get("kind") != "preview"}      # previews are throwaway
    JOBS_FILE.write_text(json.dumps(keep, indent=1, default=str))


def load_jobs():
    if JOBS_FILE.exists():
        for j in json.loads(JOBS_FILE.read_text()).values():
            if j["status"] in ACTIVE:                         # interrupted by a restart
                j.update(status="failed", error="The studio was closed before this video finished.")
            jobs[j["id"]] = j


def unique_path(folder, stem, ext):
    stem = re.sub(r"\s*:\s*", " - ", stem)                          # "Module 4: Intro" -> "Module 4 - Intro"
    stem = re.sub(r'[\\/*?"<>|]+', "-", stem).strip(" .-")[:90] or "video"
    p, n = folder / f"{stem}{ext}", 2
    while p.exists(): p, n = folder / f"{stem} ({n}){ext}", n + 1
    return p


def to_m4a(src, dst, seconds=None):
    cmd = [cli.FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", src]
    if seconds: cmd += ["-t", seconds, "-af", f"afade=t=in:d=0.5,afade=t=out:st={seconds - 2}:d=2"]
    cli.run(cmd + ["-c:a", "aac", "-b:a", "160k", dst])


def public(job):
    j = {k: v for k, v in job.items() if k not in ("html_path", "music_arg", "ws")}
    if job.get("kind") != "preview" and job["status"] == "running" and cli.RENDER_PAUSE.is_set() \
            and job.get("label") == "Animating the slides":
        j["label"] = "Paused for a moment while your preview is made"
        j["eta"] = None
    if job["status"] == "queued":       # say what it's waiting for, so a wait never looks like a hang
        ahead = [o for o in jobs.values() if o.get("kind") == job.get("kind") and o["status"] in ("running", "cancelling")]
        j["waiting_for"] = ahead[0]["title"] if ahead else None
    if job["status"] == "running" and job.get("started"):
        elapsed, p = time.time() - job["started"], job.get("progress", 0)
        # the voice step's speed varies a lot, so trust the measured rate only once animating is under way
        j["eta"] = elapsed * (1 - p) / p if p > 0.3 else max(20, job.get("estimate", 120) - elapsed)
    return j


# ---------------------------------------------------------------- worker

def worker(lane):
    while True:
        jid = queues[lane].get()
        job = jobs.get(jid)
        if not job or job["status"] != "queued": continue          # cancelled (or removed) while waiting
        job.update(status="running", started=time.time(), progress=0.0, label="Getting ready")
        as_owner = workspace.use(job.get("ws"))                        # the folders of whoever asked for this video
        if lane == "preview": cli.RENDER_PAUSE.set()
        def progress(f, label): job.update(progress=round(f, 4), label=label)
        try:
            preview = job.get("kind") == "preview"
            if preview: out = PREVIEWS / f"preview-{jid}.mp4"
            else:                                                   # each video in its own folder: its package
                folder = unique_path(output_dir(), job["title"], ""); folder.mkdir(parents=True)
                out = folder / f"{folder.name}.mp4"
            try:                                                      # look at a character's talking frames once, so its mouth follows the voice
                page = pathlib.Path(job["html_path"]).read_text(encoding="utf-8", errors="replace")
                media.ensure_jaws(page=page); media.page_jaws(page, measure=True)
            except Exception: pass                                    # noqa: BLE001
            res = cli.convert(job["html_path"], out, job["voice"], job["speed"], job["music_arg"],
                              music_volume=job.get("music_volume", "balanced"), quality=job.get("quality", "1440p"),
                              preview_seconds=PREVIEW_SECONDS if preview else None, progress=progress,
                              cancel=cancels.setdefault(jid, threading.Event()),
                              nice=0 if preview else 10, pausable=not preview,   # full videos yield to previews
                              hold=config.hold_seconds(), cast=job.get("cast_specs") or None, burn=bool(job.get("burn")))
            if not preview:
                try: make_package(folder, job, res)
                except Exception as e: cli.log(f"couldn't finish the video's package ({type(e).__name__}: {e}); the video itself is fine")  # noqa: BLE001
            job.update(status="done", progress=1.0, label="Done", finished=time.time(), voice_note=res.get("voice_note", ""),
                       duration=res["duration"], files={k: str(res[k]) for k in ("mp4", "srt", "vtt")}, **({} if preview else {"folder": str(folder)}))
        except cli.Cancelled:
            job.update(status="cancelled", label="Cancelled", finished=time.time())
        except cli.ConversionError as e:
            job.update(status="failed", error=str(e)); report.note_error("video", e, job.get("project"))
        except Exception as e:  # noqa: BLE001 — surface anything unexpected to the user, keep serving
            job.update(status="failed", error=f"Something went wrong while creating the video ({type(e).__name__}: {e})."); report.note_error("video", e, job.get("project"), e)
        cancels.pop(jid, None)
        workspace.reset(as_owner)
        if lane == "preview" and queues["preview"].empty(): cli.RENDER_PAUSE.clear()
        save_jobs()


def make_package(folder, job, res):
    """Everything about a finished video, next to it in its folder (see package.py)."""
    doc = None
    if job.get("project") and projects.get(job["project"]):
        try: doc = modulefile.dumps(modulefile.build(job["project"], history=True), "json")
        except Exception: doc = None  # noqa: BLE001 — the module file is a bonus; the page itself is always there
    package.write(folder, {**job, "hold": config.hold_seconds()}, res, project=job.get("project"), module_doc=doc)


def mine(table, jid):
    """A job from `table` if it belongs to whoever is asking (in the hosted Studio, its owner only; ids can be guessed), else None."""
    job = table.get(jid)
    return job if job and workspace.mine(job) else None


def cancel_job(jid):
    job = mine(jobs, jid)
    if not job or job["status"] not in ACTIVE: return
    if job["status"] == "queued": job.update(status="cancelled", label="Cancelled")
    else:
        job.update(status="cancelling", label="Stopping")
        cancels.setdefault(jid, threading.Event()).set()


def warm_up():
    """Prepare the music beds and previews in the background so the first click is instant."""
    PREVIEWS.mkdir(parents=True, exist_ok=True)
    for style in music_beds.STYLES:
        dst = PREVIEWS / f"music-{style}.m4a"
        if not dst.exists(): to_m4a(music_beds.ensure(style, cli.CACHE / "music"), dst, seconds=24)
    for voice in cli.VOICES:
        if any(j["status"] in ACTIVE for j in jobs.values()): return   # don't slow a render
        voice_sample(voice, 0.9)


# ---------------------------------------------------------------- API

@app.get("/", response_class=HTMLResponse)
def index(): return (WEB / "index.html").read_text()


def voice_options():
    """The narrator voices to choose from: ElevenLabs' (when a key is set) first, then the ones on this computer."""
    out = []
    if elevenlabs.key():
        out += [{"id": f"el:{v['id']}", "name": v["name"], "desc": v["desc"], "engine": "ElevenLabs"} for v in elevenlabs.voices()]
    if googlevoice.key():
        out += [{"id": f"gg:{v['id']}", "name": v["name"], "desc": v["desc"], "engine": "Google (Gemini)",
                 "heard": sample_file(f"gg:{v['id']}", EL_SAMPLE).exists()} for v in googlevoice.voices()]      # (heard: its sample is saved, so Listen is free)
    if groqvoice.key():
        out += [{"id": f"gq:{v['id']}", "name": v["name"], "desc": v["desc"], "engine": "Groq"} for v in groqvoice.voices()]
    out += [{"id": k, "name": n, "desc": d, "engine": "Kokoro (on this computer)"} for k, (n, d) in cli.VOICES.items()]
    return out


def known_voice(voice):
    return (voice in cli.VOICES or (voice.startswith("el:") and re.fullmatch(r"el:[A-Za-z0-9]{8,40}", voice) is not None)
            or (voice.startswith("gg:") and voice[3:] in googlevoice.VOICES) or (voice.startswith("gq:") and voice[3:] in groqvoice.VOICES))


@app.get("/healthz")
def healthz():
    """For the container's health check and the hosting proxy: the server is up. Needs no sign-in and says nothing else."""
    return {"ok": True}


@app.get("/api/options")
def options():
    return {"voices": voice_options(), "default_voice": config.narrator_voice(), "default_music": music_beds.DEFAULT,
            "music": [{"id": k, "name": n, "desc": d, "group": music_beds.GROUP.get(k, "Upbeat & lively")} for k, (n, d) in MUSIC_INFO.items()],
            "preview_seconds": PREVIEW_SECONDS,
            "output": str(output_dir()) if not auth.enabled() else "your private workspace"}


def register_upload(filename, data):
    """Stage a module for the Create video page and describe it."""
    uid = uuid.uuid4().hex[:12]
    folder = uploads_dir() / uid; folder.mkdir(parents=True)
    path = folder / re.sub(r"[^\w.\- ]+", "_", filename)
    try: data = compose.refresh_media(data.decode("utf-8")).encode("utf-8")     # an older page's characters, drawn the current way
    except UnicodeDecodeError: pass
    path.write_bytes(data)
    text = path.read_text(encoding="utf-8", errors="replace")
    try:
        scenes = cli.load_scenes(text)
    except cli.ConversionError as e:
        shutil.rmtree(folder); raise HTTPException(422, str(e))
    words = sum(len(c.split()) for s in scenes for c in s["chunks"])
    sentences = sum(len(s["chunks"]) for s in scenes)
    return {"upload_id": uid, "filename": filename, "title": cli.page_title(text, path.stem),
            "scenes": scenes, "sentences": sentences, "words": words, "cast": cast_of(text, scenes)}


def cast_of(text, scenes):
    """The characters who speak in a module, each with the voice the page gives them, as the Create page offers them:
    [{name, lines, choice (a voice id, or a character preset), pitch ("0", "+4"…), sex, picture (library id or None)}]."""
    m = re.search(r"var voices = (\{.*?\});", text)
    try: voices = json.loads(m.group(1)) if m else {}
    except ValueError: voices = {}
    lines = {}
    for sc in scenes:
        for who in (sc.get("who") or {}).values(): lines[who] = lines.get(who, 0) + 1
    out = []
    for name, spec in voices.items():
        if name not in lines: continue
        preset = next((pid for pid, (_n, _d, base, st, pace) in cli.CHARACTER_VOICES.items() if cli.join_voice(base, st, pace) == spec), None)
        base, st, _pace = cli.split_voice(spec)
        it = media.actor(name)
        out.append({"name": name, "lines": lines[name], "choice": preset or base, "pitch": "0" if preset or not st else f"{st:+g}",
                    "sex": compose.voice_sex(spec), "picture": it["id"] if it else None})
    return out


@app.post("/api/inspect")
async def inspect(file: UploadFile = File(...)):
    if not re.search(r"\.html?$", file.filename or "", re.I):
        raise HTTPException(400, "Please choose an .html file.")
    return register_upload(file.filename, await file.read())


@app.post("/api/music-upload")
async def music_upload(file: UploadFile = File(...)):
    ext = pathlib.Path(file.filename or "").suffix.lower()
    if ext not in (".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg", ".aiff", ".aif"):
        raise HTTPException(400, "Please choose an audio file (MP3, M4A, WAV, AAC, FLAC or OGG).")
    uid = uuid.uuid4().hex[:12]
    folder = uploads_dir() / "music"; folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{uid}{ext}").write_bytes(await file.read())
    return {"music_id": f"upload:{uid}{ext}", "name": file.filename}


CHARACTER_SAMPLE = "Hi, I'm Spotter! Ask me anything about your data, and I'll fetch the answer for you."


@app.get("/api/voices/characters")
def character_voices():
    """The voices made for characters, to choose from for a character in the media library."""
    made = [{"id": k, "name": v[0], "description": v[1], "group": "Character voices (on this computer)", "pitched": True} for k, v in cli.CHARACTER_VOICES.items()]
    try: narrators = voice_options()
    except Exception: narrators = [{"id": k, "name": n, "desc": d, "engine": "Kokoro (on this computer)"} for k, (n, d) in cli.VOICES.items()]  # noqa: BLE001 — an online list failing must not hide the rest
    return {"voices": made + [{"id": v["id"], "name": v["name"], "description": v["desc"], "group": v["engine"], "pitched": False} for v in narrators],
            "default": cli.voice_spec("puppy")}


SAMPLES = HOME / "voice-samples"          # kept for good: an online voice's sample is asked for once, ever


def sample_file(voice, text):
    """Where a voice's sample is kept. An online voice's depends only on the voice and its model, not on the pace chosen or on how
    narration clips are made, so nothing but a new model asks for it again. A sample saved under an older name is moved here."""
    import hashlib
    words = hashlib.sha1(text.encode()).hexdigest()[:12]
    model = {"google": config.google_model, "elevenlabs": config.elevenlabs_model}.get(cloudvoice.engine(voice), lambda: groqvoice.MODEL.split("/")[-1])()
    f = SAMPLES / f"{voice.replace(':', '-')}~{model}-{words}.wav"
    if not f.exists():
        old = [o for root in (PREVIEWS, cli.CACHE / "tts") for o in root.glob(f"*{voice.replace(':', '-')}~{model}*_0.9_{words}.*") if o.suffix in (".m4a", ".wav")
               and (not voice.startswith("gg:") or "~w2" in o.name or "~p3" in o.name)]     # (older Google ones end in a burst of noise)
        if old:
            SAMPLES.mkdir(parents=True, exist_ok=True); src = max(old, key=lambda o: (o.suffix == ".wav", o.stat().st_mtime))
            subprocess.run([cli.FFMPEG, "-v", "error", "-y", "-i", str(src), "-ac", "1", "-ar", str(cli.TTS_SR), str(f)], check=False)
    return f


_SAMPLE_LOCK = threading.Lock()


@app.get("/api/voice-sample/{voice}")
def voice_sample(voice: str, speed: float = 0.9):
    """A voice saying a sentence or two. Online voices: from the saved sample; only the very first listen asks the service."""
    import soundfile as sf
    m = re.fullmatch(r"(\S+) ([+-]\d{1,2})", voice)                         # a voice lifted for a character: "el:<id> +4"
    base, lift = (m.group(1), float(m.group(2))) if m else (voice, 0.0)
    if not known_voice(base) and base not in cli.CHARACTER_VOICES: raise HTTPException(404)
    PREVIEWS.mkdir(parents=True, exist_ok=True)
    if cloudvoice.online(base):
        kept = sample_file(base, EL_SAMPLE)
        with _SAMPLE_LOCK:                                                # two quick clicks are one request
            if not kept.exists():
                try: [[a]] = cli.synthesize([{"chunks": [EL_SAMPLE]}], base, 0.9, cli.CACHE / "tts")
                except cloudvoice.VoiceServiceError as e: raise HTTPException(502, str(e))
                SAMPLES.mkdir(parents=True, exist_ok=True); sf.write(kept, a, cli.TTS_SR)
        dst = PREVIEWS / f"sample-{kept.stem}{f'{lift:+g}' if lift else ''}.m4a"
        if not dst.exists():
            a = sf.read(kept, dtype="float32")[0]; tmp = PREVIEWS / f"{dst.stem}-{threading.get_ident()}.wav"
            sf.write(tmp, cli.pitch_shift(a, lift, cli.TTS_SR) if lift else a, cli.TTS_SR); to_m4a(tmp, dst); tmp.unlink()
        return FileResponse(dst, media_type="audio/mp4")
    spec = script.voice_id(voice) if m else base if known_voice(base) else cli.voice_spec(base)
    text = SAMPLE_TEXT if known_voice(base) and not m else CHARACTER_SAMPLE
    dst = PREVIEWS / f"voice-{cli.clip_path(text, spec, speed, cli.CACHE / 'tts').stem}.m4a"
    if not dst.exists():
        [[a]] = cli.synthesize([{"chunks": [text]}], spec, speed, cli.CACHE / "tts")
        tmp = PREVIEWS / f"{dst.stem}-{threading.get_ident()}.wav"; sf.write(tmp, a, cli.TTS_SR); to_m4a(tmp, dst); tmp.unlink()
    return FileResponse(dst, media_type="audio/mp4")


@app.get("/api/music-preview/{style}")
def music_preview(style: str):
    if style not in music_beds.STYLES: raise HTTPException(404)
    dst = PREVIEWS / f"music-{style}.m4a"
    if not dst.exists(): to_m4a(music_beds.ensure(style, cli.CACHE / "music"), dst, seconds=24)
    return FileResponse(dst, media_type="audio/mp4")


class JobRequest(BaseModel):
    upload_id: str
    voice: str = ""                                   # "" = the default narrator voice from Settings
    speed: float = 0.9
    music: str = music_beds.DEFAULT
    music_volume: str = "balanced"
    quality: str = "1440p"
    burn: bool = False                                # captions printed into the picture, for places that play videos muted
    cast: dict[str, str] = {}                         # a character's voice for this video ({"Spotter": "gq:troy +2"}); others keep their own


PREVIEW_QUALITY = "1080p"                  # a preview is for hearing and checking: Full HD is quicker to make, whatever the video's quality


@app.post("/api/preview")
def create_preview(req: JobRequest):
    req.quality = PREVIEW_QUALITY
    return create_job(req, kind="preview")


@app.post("/api/jobs")
def create_job(req: JobRequest, kind: str = "video"):
    folder = uploads_dir() / re.sub(r"\W", "", req.upload_id)
    htmls = list(folder.glob("*.htm*"))
    if not htmls: raise HTTPException(404, "That upload has expired — please choose the file again.")
    asked = req.voice                                       # the voice chosen on the page (it may fall back, below or while voicing)
    cast_specs = {}
    for name, choice in (req.cast or {}).items():
        try: cast_specs[str(name)[:40]] = script.voice_id(choice)
        except script.ScriptError: raise HTTPException(400, f"There's no voice “{choice}” for {name}.")
    req.cast = {k: v for k, v in (req.cast or {}).items() if k in cast_specs}
    req.voice = req.voice or config.narrator_voice()
    if not known_voice(req.voice): raise HTTPException(400, "Unknown voice.")
    if {"el:": elevenlabs, "gg:": googlevoice, "gq:": groqvoice}.get(req.voice[:3], None) and not {"el:": elevenlabs, "gg:": googlevoice, "gq:": groqvoice}[req.voice[:3]].key():
        req.voice = config.KOKORO_DEFAULT
    if req.music_volume not in cli.MUSIC_VOLUMES or req.quality not in cli.QUALITIES:
        raise HTTPException(400, "Unknown music volume or quality.")
    if req.music.startswith("upload:"):
        music_arg = str(uploads_dir() / "music" / pathlib.Path(req.music[7:]).name)
    elif req.music in music_beds.STYLES or req.music == "none":
        music_arg = req.music
    else: raise HTTPException(400, "Unknown music choice.")
    text = htmls[0].read_text(encoding="utf-8", errors="replace")
    sig = video_signature(text, req, music_arg)
    if kind == "video":                                     # this exact video was made already (and is still there): show it, nothing to redo
        for other in sorted(jobs.values(), key=lambda o: -o["created"]):
            if workspace.mine(other) and other.get("kind") != "preview" and other.get("sig") == sig and other["status"] == "done" and not other.get("voice_note") and not voice_replaced(other) and all(pathlib.Path(f).exists() for f in (other.get("files") or {"x": "/nonexistent"}).values()):
                return {**public(other), "reused": True}
    words = sum(len(c.split()) for s in cli.load_scenes(text) for c in s["chunks"])
    jid = uuid.uuid4().hex[:10]
    seconds = words / (2.4 * req.speed)                     # rough video length
    work = PREVIEW_SECONDS * 2.2 + 15 if kind == "preview" else 40 + seconds * (1.4 if req.quality == "1080p" else 2.2)
    jobs[jid] = {"id": jid, "kind": kind, "title": cli.page_title(text, htmls[0].stem), "filename": htmls[0].name,
                 "voice": req.voice, "speed": req.speed, "music": req.music, "music_arg": music_arg,
                 "music_volume": req.music_volume, "quality": req.quality, "burn": req.burn, "upload_id": req.upload_id, "voice_requested": asked or req.voice, "sig": sig, "cast": req.cast, "cast_specs": cast_specs, "owner": workspace.owner(), "ws": workspace.current(),
                 "project": (folder / "project.txt").read_text().strip() if (folder / "project.txt").exists() else None,
                 "html_path": str(htmls[0]), "status": "queued", "progress": 0.0, "label": "Waiting to start",
                 "created": time.time(), "estimate": work}
    if kind == "preview":       # a new preview replaces any older one that's still waiting or running
        for other in list(jobs.values()):
            if other.get("kind") == "preview" and other["id"] != jid and workspace.mine(other): cancel_job(other["id"])
    save_jobs(); queues[kind].put(jid)
    return public(jobs[jid])


def voice_replaced(job):
    """Was a finished video made with recordings that have been voiced again since, or that turned out to be damaged? Then the same request makes a
    better video, so it isn't "already made". (A video keeps copies of its recordings in its package.)"""
    d = pathlib.Path(job.get("folder") or "/nonexistent") / "narration"
    for f in d.glob("*.wav") if d.exists() else []:
        now = cli.CACHE / "tts" / f.name
        if now.exists() and now.read_bytes() != f.read_bytes(): return True
        if f.name.startswith("gq-") and cli._damaged(str(f), f.stat().st_mtime): return True
    return False


def video_signature(text, req, music_arg):
    """What a finished video depends on: the module, the voice, pace, music and its level, quality and the Studio's pacing."""
    import hashlib
    m = pathlib.Path(music_arg)
    track = hashlib.sha1(m.read_bytes()).hexdigest()[:12] if req.music.startswith("upload:") and m.exists() else req.music
    return hashlib.sha256(json.dumps([text, req.voice, req.speed, track, req.music_volume, req.quality, config.hold_seconds(),
                                      sorted((req.cast or {}).items()), *(["burn"] if req.burn else [])]).encode()).hexdigest()[:24]


@app.post("/api/jobs/{jid}/reopen")
def reopen_job(jid: str):
    """The module a finished video was made from, staged again on the Create page, with the settings it was made with, so another
    voice or music can be tried on it."""
    job = mine(jobs, jid)
    if not job: raise HTTPException(404)
    src = pathlib.Path(job.get("html_path", ""))
    if not src.exists():
        raise HTTPException(410, "The module this video was made from is no longer here. Open it from the Write page, or upload it again.")
    u = register_upload(src.name, src.read_bytes())
    return {"upload": u, "settings": {"voice": job.get("voice_requested") or job["voice"], "speed": job["speed"], "music": job["music"],
                                      "music_volume": job.get("music_volume", "balanced"), "quality": job.get("quality", "1440p"), "burn": bool(job.get("burn")), "cast": job.get("cast") or {}}}


@app.get("/api/jobs/{jid}/package.zip")
def package_zip(jid: str):
    """A finished video's whole package (its folder) as one .zip, to send to someone."""
    job = jobs.get(jid)
    folder = pathlib.Path(job.get("folder", "")) if job else None
    if not folder or not folder.is_dir(): raise HTTPException(404, "This video was made before videos were saved as packages.")
    return Response(package.zip_bytes(folder), media_type="application/zip", headers={"Content-Disposition": attachment(f"{folder.name}.zip")})


@app.post("/api/packages/open")
def open_package(files: list[UploadFile] = File(...)):
    """Open a video package (its folder, or a .zip of it): the module comes back as a project, its voice clips go back in the voice
    cache, and it is staged on the Create page with the settings it was made with, so it can be made again without a voice service.
    (A plain `def`: importing checks the page in a browser.)"""
    got = {}
    for f in files:
        data = f.file.read()
        if sum(len(v) for v in got.values()) + len(data) > 400 * 1024 * 1024: raise HTTPException(413, "That package is too large.")
        got[f.filename or "file"] = data
    try: pk = package.read(got)
    except package.PackageError as e: raise HTTPException(422, str(e))
    try: imported = import_text(pk["module_doc"] or pk["page"], foreign=False)
    except HTTPException: imported = None                                 # a page not made in the Studio: it can still be made into a video
    added = package.restore_narration(pk["narration"])
    how = pk["how"]; music = how.get("music") or music_beds.DEFAULT
    if pk["music"]:
        (uploads_dir() / "music").mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^\w.\- ]+", "_", pk["music"][0]); (uploads_dir() / "music" / name).write_bytes(pk["music"][1]); music = f"upload:{name}"
    elif music.startswith("upload:"): music = music_beds.DEFAULT
    u = register_upload(f"{how.get('title') or 'module'}.html", pk["page"].encode("utf-8"))
    if imported: (uploads_dir() / u["upload_id"] / "project.txt").write_text(imported["project"])
    return {"project": imported and imported["project"], "name": imported["name"] if imported else u["title"], "upload": u, "clips_added": added,
            "settings": {"voice": how.get("voice"), "speed": how.get("speed", 0.9), "music": music,
                         "music_volume": how.get("music_volume", "balanced"), "quality": how.get("quality", "1440p"), "burn": bool(how.get("burn")), "cast": how.get("cast") or {}}}


@app.get("/api/jobs")
def list_jobs(): return sorted((public(j) for j in list(jobs.values()) if j.get("kind") != "preview" and workspace.mine(j)), key=lambda j: -j["created"])


@app.get("/api/active")
def active_jobs():
    """Everything queued or running, previews included, oldest first, so a reloaded page can reconnect."""
    return sorted((public(j) for j in list(jobs.values()) if j["status"] in ACTIVE and workspace.mine(j)), key=lambda j: j["created"])


@app.post("/api/jobs/{jid}/cancel")
def cancel(jid: str):
    if not mine(jobs, jid): raise HTTPException(404)
    cancel_job(jid); save_jobs()
    return public(jobs[jid])


@app.get("/api/jobs/{jid}")
def get_job(jid: str):
    if not mine(jobs, jid): raise HTTPException(404)
    return public(jobs[jid])


@app.delete("/api/jobs/{jid}")
def forget_job(jid: str):
    if mine(jobs, jid) and jobs[jid]["status"] not in ACTIVE:
        del jobs[jid]; save_jobs()
    return {"ok": True}


@app.get("/api/jobs/{jid}/file/{kind}")
def job_file(jid: str, kind: str, download: bool = False):
    job = mine(jobs, jid)
    if not job or job["status"] != "done" or kind not in ("mp4", "srt", "vtt"): raise HTTPException(404)
    p = pathlib.Path(job["files"][kind])
    if not p.exists(): raise HTTPException(410, "This file has been moved or deleted.")
    types = {"mp4": "video/mp4", "srt": "application/x-subrip", "vtt": "text/vtt"}
    return FileResponse(p, media_type=types[kind], filename=p.name if download else None)


@app.post("/api/jobs/{jid}/reveal")
def reveal(jid: str):
    if auth.enabled(): raise HTTPException(404)                          # the hosted Studio's folders are on the server, not your computer
    job = mine(jobs, jid)
    if not job or job["status"] != "done": raise HTTPException(404)
    p = job["files"]["mp4"]
    if sys.platform == "darwin": subprocess.run(["open", "-R", p])
    elif sys.platform == "win32": subprocess.run(["explorer", "/select,", p])
    else: subprocess.run(["xdg-open", str(pathlib.Path(p).parent)])
    return {"ok": True}


# ---------------------------------------------------------------- settings

BRAND_PREVIEW = script.parse("""Title: Your Module Title
Subtitle: Programme name · Module 1
Say: This is how a title slide looks.

## How content slides look
Show: Clear headings · Your colours and fonts · Your logo and footer
Say: Content slides use your colours and fonts.
Say: Points appear one by one as the narrator speaks.
""")


def anthropic_client(key=None):
    import anthropic
    return anthropic.Anthropic(api_key=key or config.api_key(), max_retries=1, timeout=20)


def verify_key(key=None):
    """Make one free metadata call to check the key works; raise HTTPException with a plain message if not."""
    import anthropic
    try:
        anthropic_client(key).models.retrieve(config.DESIGN_MODEL)
    except anthropic.AuthenticationError:
        raise HTTPException(400, "Anthropic didn't accept that key. Check it was copied completely.")
    except anthropic.PermissionDeniedError:
        raise HTTPException(400, "That key doesn't have access to the model used for designing slides.")
    except anthropic.APIConnectionError:
        raise HTTPException(503, "Couldn't reach Anthropic. Check your internet connection.")
    except anthropic.APIStatusError as e:
        raise HTTPException(502, f"Anthropic returned an error ({e.status_code}). Try again in a moment.")
    except TypeError:          # no credentials anywhere: the SDK can't build a request
        raise HTTPException(400, "No API key is set. Paste one in Settings.")


class KeyIn(BaseModel):
    key: str


@app.get("/api/settings")
def get_settings():
    return {"api_key": config.api_key_status(), "brand": config.brand(), "fonts": config.available_fonts(),
            "design_quality": config.design_quality(), "motion": config.motion(), "transition": config.transition(), "background": config.background(), "hold": config.hold(), "voice": voice_settings(),
            "tone": tone_settings()} | settings_scope()


def settings_scope():
    """In the hosted Studio: whose settings these are (your own over the team's, or the team's defaults an admin is editing), and what you changed."""
    if not auth.enabled(): return {}
    return {"scope": config.scope(), "overridden": config.overridden() if config.scope() == "mine" else []}


@app.post("/api/settings/reset")
def reset_own_settings(body: dict | None = None):
    """Back to the team's defaults: everything you changed goes, your own API keys stay unless asked."""
    if not auth.enabled() or config.scope() == "team": raise HTTPException(400, "These are the team's defaults: there is nothing to reset them to.")
    config.reset_own_settings(keep_keys=not (body or {}).get("keys")); return get_settings()


def tone_settings():
    return {"tone": config.writing_tone(), "house_style": config.house_style(), "max": config.HOUSE_STYLE_MAX,
            "tones": [{"id": k, "name": n, "desc": d} for k, (n, d, _) in config.TONES.items()]}


@app.get("/api/whatsnew")
def whats_new():
    """This version's release notes in plain words, for the What's new window (shown once after an update, and from its link)."""
    from html2mp4 import __version__
    data = json.loads((pathlib.Path(__file__).parent / "whatsnew.json").read_text(encoding="utf-8"))
    return {**data, "studio": __version__}


@app.get("/api/settings/usage")
def usage_settings():
    """What each AI service has used and has left (Settings > Usage)."""
    from html2mp4 import usage
    return {"services": usage.summary()}


@app.put("/api/settings/tone")
def put_tone(body: dict):
    """The default writing tone (and the team's house style notes) for the assistant and the slide designer."""
    try:
        if "tone" in body: config.set_writing_tone(str(body["tone"]))
        if "house_style" in body: config.set_house_style(body["house_style"])
    except ValueError as e: raise HTTPException(400, str(e))
    return tone_settings()


def voice_settings():
    return {"elevenlabs_key": config.elevenlabs_key_status(), "narrator": config.narrator_voice(), "chosen": config.chosen_voice(),
            "model": config.elevenlabs_model(), "models": [{"id": k, "name": n, "desc": d} for k, (n, d) in elevenlabs.MODELS.items()],
            "voices": voice_options(),
            "google_key": config.google_key_status(), "google_model": config.google_model(), "google_fallback": config.google_fallback() | {"spent": round(usage.google_fallback_spent(), 2)}, "groq_key": config.groq_key_status(), "groq_backup": config.groq_backup() | {"spent": round(usage.backup_spent(), 2)},
            "google_models": [{"id": m, "name": googlevoice.MODELS.get(m, (m.replace("-preview-tts", "").replace("gemini-", "Gemini "),))[0],
                               "desc": googlevoice.MODELS.get(m, ("", "A Gemini voice model"))[1]} for m in config.google_models()]}


@app.put("/api/settings/google-key")
def put_google_key(body: KeyIn):
    key = body.key.strip()
    if not re.fullmatch(r"[A-Za-z0-9_.\-]{30,200}", key): raise HTTPException(400, "That doesn't look like a Gemini API key (get one at aistudio.google.com → API keys; it starts with AIza or AQ.).")
    try: acct = googlevoice.account(key)
    except googlevoice.GoogleVoiceError as e: raise HTTPException(400, str(e))
    if not acct["models"]: raise HTTPException(400, "That key works, but it can't use any of Google's voice models.")
    config.set_google_key(key, acct["models"])
    googlevoice._RESTING.clear()
    return voice_settings() | {"account": acct}


@app.post("/api/settings/google-key/test")
def test_google_key():
    if not googlevoice.key(): raise HTTPException(400, "No Google key is set yet. Paste one above.")
    try: acct = googlevoice.account()
    except googlevoice.GoogleVoiceError as e: raise HTTPException(400, str(e))
    return {"ok": True, "account": acct}


@app.put("/api/settings/groq-key")
def put_groq_key(body: KeyIn):
    key = body.key.strip()
    if not re.fullmatch(r"[A-Za-z0-9_.\-]{30,200}", key): raise HTTPException(400, "That doesn't look like a Groq API key (console.groq.com → API keys; it starts with gsk_).")
    try: acct = groqvoice.account(key)
    except groqvoice.GroqVoiceError as e: raise HTTPException(400, str(e))
    config.set_groq_key(key); groqvoice._RESTING.clear()
    return voice_settings() | {"account": acct, "terms": groqvoice.terms_accepted(key), "terms_url": groqvoice.TERMS_URL}


@app.post("/api/settings/groq-key/test")
def test_groq_key(request: Request, backup: bool = False):
    if backup and auth.enabled() and not (getattr(request.state, "user", None) or {}).get("is_admin"): raise HTTPException(403, "Only an admin can do that.")   # the team's backup key
    key = config.groq_backup_key() if backup else groqvoice.first_key()
    if not key: raise HTTPException(400, "No Groq key is set yet. Paste one above.")
    try: acct = groqvoice.account(key)
    except groqvoice.GroqVoiceError as e: raise HTTPException(400, str(e))
    return {"ok": True, "account": acct, "terms": groqvoice.terms_accepted(key), "terms_url": groqvoice.TERMS_URL}


class BackupIn(BaseModel):
    key: str | None = None
    limit: float | None = None


@app.put("/api/settings/groq-backup")
def put_groq_backup(body: BackupIn):
    """A second Groq key, from a paid account, for when the first has nothing left, and what it may cost a month."""
    if body.limit is not None and not 0.1 <= body.limit <= 1000: raise HTTPException(400, "Choose a limit between $0.10 and $1,000 a month.")
    out = {}
    if body.key is not None:
        key = body.key.strip()
        if not re.fullmatch(r"[A-Za-z0-9_.\-]{30,200}", key): raise HTTPException(400, "That doesn't look like a Groq API key (it starts with gsk_).")
        if key == groqvoice.first_key(): raise HTTPException(400, "That's the same key as the one above. The backup has to come from another, paid account.")
        try: acct = groqvoice.account(key)
        except groqvoice.GroqVoiceError as e: raise HTTPException(400, str(e))
        out = {"account": acct, "terms": groqvoice.terms_accepted(key), "terms_url": groqvoice.TERMS_URL}
    config.set_groq_backup(body.key, body.limit)
    return voice_settings() | out


@app.delete("/api/settings/groq-backup")
def delete_groq_backup():
    config.clear_groq_backup()
    return voice_settings()


@app.delete("/api/settings/groq-key")
def delete_groq_key():
    config.clear_groq_key()
    return voice_settings()


class FallbackIn(BaseModel):
    slot: int | None = None
    key: str | None = None
    limit: float | None = None


@app.put("/api/settings/google-fallback")
def put_google_fallback(body: FallbackIn):
    """One of the two fallback Google keys (from a project with billing on), or what they may cost a month."""
    if body.limit is not None and not 0.1 <= body.limit <= 1000: raise HTTPException(400, "Choose a limit between $0.10 and $1,000 a month.")
    if body.key is not None:
        key, others = body.key.strip(), config.google_fallback_keys()
        if body.slot not in range(config.GOOGLE_FALLBACKS): raise HTTPException(400, "There are two fallback keys.")
        if not re.fullmatch(r"[A-Za-z0-9_.\-]{30,200}", key): raise HTTPException(400, "That doesn't look like a Gemini API key (it starts with AIza or AQ.).")
        if key == googlevoice.first_key() or key in [k for i, k in enumerate(others) if i != body.slot]: raise HTTPException(400, "That key is already used here. A fallback has to come from another project.")
        try: googlevoice.account(key)
        except googlevoice.GoogleVoiceError as e: raise HTTPException(400, str(e))
        paid = googlevoice.billed(key)
        if paid is False: raise HTTPException(400, "That key works, but its project is on Google's free plan. A fallback needs billing turned on: in aistudio.google.com open API keys, choose “Set up billing” beside the project, then save the key here again.")
        if paid is None: raise HTTPException(400, "Couldn't check that key's plan just now. Try again in a minute.")
        config.set_google_fallback(body.slot, key); googlevoice._RESTING.pop(key, None)
    config.set_google_fallback(limit=body.limit)
    return voice_settings()


@app.post("/api/settings/google-fallback/{slot}/test")
def test_google_fallback(slot: int):
    key = config.google_fallback_keys()[slot] if slot in range(config.GOOGLE_FALLBACKS) else None
    if not key: raise HTTPException(400, "No key is saved there.")
    try: googlevoice.account(key)
    except googlevoice.GoogleVoiceError as e: raise HTTPException(400, str(e))
    paid = googlevoice.billed(key)
    if paid is False: raise HTTPException(400, "The key works, but its project is on the free plan now: turn billing on, or remove it.")
    return {"ok": True, "billed": paid}


@app.delete("/api/settings/google-fallback/{slot}")
def delete_google_fallback(slot: int):
    if slot in range(config.GOOGLE_FALLBACKS): config.set_google_fallback(slot, None)
    return voice_settings()


@app.delete("/api/settings/google-key")
def delete_google_key():
    config.clear_google_key()
    return voice_settings()


@app.put("/api/settings/elevenlabs-key")
def put_elevenlabs_key(body: KeyIn):
    key = body.key.strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-]{20,120}", key): raise HTTPException(400, "That doesn't look like an ElevenLabs API key (Profile → API keys at elevenlabs.io).")
    try: acct = elevenlabs.account(key)
    except elevenlabs.ElevenLabsError as e: raise HTTPException(400, str(e))
    config.set_elevenlabs_key(key); elevenlabs._VOICES["list"] = None
    return voice_settings() | {"account": acct}


@app.post("/api/settings/elevenlabs-key/test")
def test_elevenlabs_key():
    if not elevenlabs.key(): raise HTTPException(400, "No ElevenLabs key is set yet. Paste one above.")
    try: acct = elevenlabs.account()
    except elevenlabs.ElevenLabsError as e: raise HTTPException(400, str(e))
    return {"ok": True, "account": acct}


@app.delete("/api/settings/elevenlabs-key")
def delete_elevenlabs_key():
    config.clear_elevenlabs_key(); elevenlabs._VOICES["list"] = None
    return voice_settings()


@app.put("/api/settings/voice")
def put_voice(body: dict):
    """The default narrator voice and the ElevenLabs model."""
    if "voice" in body:
        v = str(body["voice"] or "")
        if v and not known_voice(v): raise HTTPException(400, "Unknown voice.")
        if v.startswith("el:") and not elevenlabs.key(): raise HTTPException(400, "Add an ElevenLabs API key first.")
        if v.startswith("gg:") and not googlevoice.key(): raise HTTPException(400, "Add a Google (Gemini) API key first.")
        if v.startswith("gq:") and not groqvoice.key(): raise HTTPException(400, "Add a Groq API key first.")
        config.set_narrator_voice(v or None)
    if "model" in body:
        try: config.set_elevenlabs_model(str(body["model"]))
        except ValueError as e: raise HTTPException(400, str(e))
    if "google_model" in body:
        try: config.set_google_model(str(body["google_model"]))
        except ValueError as e: raise HTTPException(400, str(e))
    return voice_settings()


@app.put("/api/settings/hold")
def put_hold(body: dict):
    """How long a finished slide stays up before the next one (standard, comfortable or relaxed)."""
    try: config.set_hold(body.get("value", ""))
    except ValueError as e: raise HTTPException(400, str(e))
    return {"hold": config.hold()}


@app.put("/api/settings/background")
def put_background(body: dict):
    """What is behind the slides: living (slow light and specks) or still."""
    try: config.set_background(body.get("value", ""))
    except ValueError as e: raise HTTPException(400, str(e))
    return {"background": config.background()}


@app.put("/api/settings/transition")
def put_transition(body: dict):
    """How one slide gives way to the next (push, zoom or fade), for slides put together from now on."""
    try: config.set_transition(body.get("value", ""))
    except ValueError as e: raise HTTPException(400, str(e))
    return {"transition": config.transition()}


@app.put("/api/settings/motion")
def put_motion(body: dict):
    try: config.set_motion(body.get("value", ""))
    except ValueError as e: raise HTTPException(400, str(e))
    return {"motion": config.motion()}


@app.put("/api/settings/design-quality")
def put_design_quality(body: dict):
    try: config.set_design_quality(body.get("value", ""))
    except ValueError as e: raise HTTPException(400, str(e))
    return {"design_quality": config.design_quality()}


@app.put("/api/settings/api-key")
def put_api_key(body: KeyIn):
    key = body.key.strip()
    if not key.startswith("sk-ant-"): raise HTTPException(400, "That doesn't look like an Anthropic key. Keys start with sk-ant-.")
    verify_key(key)
    config.set_api_key(key)
    return config.api_key_status()


@app.post("/api/settings/api-key/test")
def test_api_key():
    if not config.api_key_status()["set"]: raise HTTPException(400, "No API key is set yet. Paste one above.")
    verify_key()
    return {"ok": True}


@app.delete("/api/settings/api-key")
def delete_api_key():
    config.clear_api_key()
    return config.api_key_status()


@app.put("/api/settings/brand")
def put_brand(changes: dict):
    try: return config.update_brand(changes)
    except ValueError as e: raise HTTPException(400, str(e))


@app.post("/api/settings/brand/reset")
def reset_brand(): return config.reset_brand()


@app.post("/api/settings/logo")
async def post_logo(file: UploadFile = File(...), slot: str = "logo_on_dark"):
    if slot not in ("logo_on_dark", "logo_on_light"): raise HTTPException(400, "Unknown logo slot.")
    types = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".svg": "image/svg+xml", ".webp": "image/webp"}
    mime = types.get(pathlib.Path(file.filename or "").suffix.lower())
    if not mime: raise HTTPException(400, "Please choose a PNG, JPG, SVG or WebP image.")
    data = await file.read()
    if len(data) > config.LOGO_MAX_BYTES: raise HTTPException(400, "That image is larger than 512 KB. Try a smaller or compressed version.")
    import base64
    config.set_logo(f"data:{mime};base64,{base64.b64encode(data).decode()}", slot)
    return config.brand()


@app.delete("/api/settings/logo")
def delete_logo(slot: str = "logo_on_dark"):
    if slot not in ("logo_on_dark", "logo_on_light"): raise HTTPException(400, "Unknown logo slot.")
    config.set_logo("", slot)
    if not config.brand().get("logo_on_dark") and not config.brand().get("logo_on_light"): config.set_logo("", "logo")
    return config.brand()


@app.post("/api/brandkit/analyze")
async def brandkit_analyze(files: list[UploadFile] = File(...)):
    """Read a dropped brand kit (folder, zip, PDF, logos, fonts, module) and propose a brand to review."""
    from starlette.concurrency import run_in_threadpool
    items = [(f.filename or "file", await f.read()) for f in files]
    if sum(len(d) for _, d in items) > 200 * 1024 * 1024: raise HTTPException(400, "That's more than 200 MB. Drop just the brand files.")
    try:
        p = await run_in_threadpool(brandkit.analyze, items)
    except Exception as e:  # noqa: BLE001 — a malformed file shouldn't take the Studio down
        raise HTTPException(400, f"Couldn't read those files ({type(e).__name__}: {e}).")
    if not (p["palette"] or p["logos"] or p["fonts"]):
        raise HTTPException(400, "Nothing usable was found. Drop a brand guidelines PDF, logos, font files, or a module (.html).")
    return p


class KitApply(BaseModel):
    id: str
    choices: dict = {}


@app.post("/api/brandkit/apply")
def brandkit_apply(body: KitApply):
    try: return brandkit.apply(body.id, body.choices)
    except ValueError as e: raise HTTPException(400, str(e))


@app.post("/api/brandkit/remove")
def brandkit_remove(): return brandkit.remove_kit()


@app.get("/api/settings/brand-preview", response_class=HTMLResponse)
def brand_preview(): return compose.basic_module(BRAND_PREVIEW, config.brand())


# ---------------------------------------------------------------- write: script -> module

design_jobs: dict[str, dict] = {}
check_lock = threading.Lock()             # one look through a module's slides at a time (watching, timing by hand): each opens a browser
design_lock = threading.Lock()            # one design at a time: each uses the machine and the API heavily


def outline(m):
    return {"title": m.title, "subtitle": m.subtitle, "sentences": m.sentences, "words": m.words,
            "seconds": round(m.words / 2.2 + m.sentences * 0.45 + len(m.slides) * 0.9 + 2.2),
            "intro": m.intro, "slides": [dataclasses.asdict(x) | {"id": f"s{i + 1}"} for i, x in enumerate(m.slides)], "hints": script.hints(m)}


def parse_or_422(text, title=None, subtitle=None):
    try: return script.parse(text, title or None, subtitle or None)
    except script.ScriptError as e: raise HTTPException(422, str(e))


class ScriptIn(BaseModel):
    script: str
    title: str = ""
    subtitle: str = ""


class ParseIn(ScriptIn):
    project_id: str = ""


@app.post("/api/write/parse")
def write_parse(body: ParseIn):
    out = outline(parse_or_422(body.script, body.title, body.subtitle)); p = projects.get(body.project_id) if body.project_id else None
    if p and p["versions"]: out["redesigns"] = len(redesigned_by(p["script"], body.script, []))          # so the page can say what updating costs, before it is pressed
    return out


@app.get("/api/write/example")
def write_example(): return {"script": script.EXAMPLE}


@app.post("/api/write/look")
def write_look(body: ScriptIn):
    """Is this text a Studio script already? (Pasted from somewhere else it often isn't, or would be misread.)"""
    from html2mp4 import importer
    return importer.look(body.script)


class FormatIn(ScriptIn):
    mode: str = "format"                    # "format": the same words, in the Studio's lines; "write": a new script from notes
    project_id: str | None = None
    wish: str = ""                        # direct: how it should feel, in the person's words


format_jobs = {}


@app.post("/api/write/format")
def write_format(body: FormatIn):
    """Turn text written elsewhere into a script, in the background; poll /api/write/format/{id}. Nothing is saved here: the page puts
    the result in the editor, where it can be undone."""
    from html2mp4 import importer
    if body.mode not in ("format", "write", "direct"): raise HTTPException(400, "Unknown mode.")
    if not config.api_key_status()["set"] and not (body.mode == "format" and importer.look(body.script)["free"]):
        raise HTTPException(400, "This needs an Anthropic API key. Add one in Settings.")
    p = projects.get(body.project_id) if body.project_id else None
    for k in [k for k, j in format_jobs.items() if time.time() - j["created"] > 3600]: format_jobs.pop(k, None)
    jid = uuid.uuid4().hex[:10]; job = format_jobs[jid] = {"id": jid, "status": "running", "letters": 0, "created": time.time(), "owner": workspace.owner()}
    def work():
        try:
            if body.mode == "direct": job.update(result=direct.direct(body.script, body.wish, p.get("tone") if p else None, progress=lambda n: job.update(letters=n)), status="done"); return
        except ai.AIError as e: job.update(status="failed", error=str(e)); return
        except script.ScriptError as e: job.update(status="failed", error=f"Fix this first: {e}"); return
        except Exception as e: job.update(status="failed", error=f"Something went wrong ({type(e).__name__}). Your script hasn't been changed."); report.note_error("direct the narration", e, body.project_id, e); return  # noqa: BLE001
        try: job.update(result=importer.convert(body.script, body.mode, p.get("tone") if p else None, progress=lambda n: job.update(letters=n)), status="done")
        except ai.AIError as e: job.update(status="failed", error=str(e))
        except Exception as e: job.update(status="failed", error=f"Something went wrong ({type(e).__name__}). Your text hasn't been changed.")  # noqa: BLE001
    workspace.thread(work)
    return {"id": jid}


@app.get("/api/write/format/{jid}")
def write_format_job(jid: str):
    if jid not in format_jobs or not workspace.mine(format_jobs[jid]): raise HTTPException(404, "That result is no longer available. Try again.")
    return {k: v for k, v in format_jobs[jid].items() if k not in ("created", "owner")}


@app.get("/api/write/ai-guide")
def write_ai_guide(download: bool = False):
    """The script format as instructions for another AI (ChatGPT, Gemini, Copilot…): paste it there and it writes scripts that fit."""
    from html2mp4 import importer
    return Response(importer.ai_guide(), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": attachment("narrated-slides-script-guide.md")} if download else {})


# ---------------------------------------------------------------- hear one slide in the real voices, before making the video

hear_jobs: dict[str, dict] = {}


class HearIn(BaseModel):
    script: str
    slide: str = "s0"


def slide_scene(text, sid):
    """The narration of one slide as it will be told (its feeling, marks and speakers), from the script as it is right now."""
    m = parse_or_422(text); scenes = cli.load_scenes(compose.basic_module(m, config.brand()))
    sc = next((s for s in scenes if s["id"] == sid), None)
    if sc is None: raise HTTPException(404, "That slide has no narration.")
    return sc, (m.title if sid == "s0" else m.slides[int(sid[1:]) - 1].title)


def hear_view(job): return {k: v for k, v in job.items() if k != "owner"}


@app.post("/api/write/hear")
def hear_slide(body: HearIn):
    """Voice one slide with the voices the video will use, pauses and all. The clips are kept, so the video uses them and nothing is paid twice."""
    sc, title = slide_scene(body.script, body.slide); voice, pron, cache = config.narrator_voice(), config.glossary().get("pronunciations", {}), cli.CACHE / "tts"
    todo = cli.pending([sc], voice, NARRATION_SPEED, cache, pron)
    for k in [k for k, j in hear_jobs.items() if time.time() - j["created"] > 3600]: hear_jobs.pop(k, None)
    jid = uuid.uuid4().hex[:10]; job = hear_jobs[jid] = {"id": jid, "status": "running", "title": title, "voice": package.voice_label(voice), "new": todo, "created": time.time(), "error": "", "owner": workspace.owner()}
    def work():
        try:
            audio = cli.synthesize([sc], voice, NARRATION_SPEED, cache, pronounce=pron); times = cli.word_times([sc], voice, NARRATION_SPEED, cache, pron)
            _, clips, total = cli.build_timeline([sc], audio, [{}], cuts=cli.sentence_cuts([sc], audio, times, pron))
            out = cli.np.zeros(int((clips[-1][0] + 0.6) * cli.TTS_SR) + len(clips[-1][1]), "float32")
            for t, a, *_ in clips: i = int(t * cli.TTS_SR); out[i:i + len(a)] += a
            PREVIEWS.mkdir(parents=True, exist_ok=True); wav, dst = PREVIEWS / f"hear-{jid}.wav", PREVIEWS / f"hear-{jid}.m4a"
            cli.sf.write(wav, out, cli.TTS_SR); to_m4a(wav, dst); wav.unlink(); job.update(status="done", seconds=round(len(out) / cli.TTS_SR, 1))
        except cloudvoice.VoiceServiceError as e: job.update(status="failed", error=str(e))
        except Exception as e: job.update(status="failed", error=f"It couldn't be voiced ({type(e).__name__})."); report.note_error("hear a slide", e, exc=e)  # noqa: BLE001
    workspace.thread(work)
    return hear_view(job)


@app.get("/api/write/hear/{jid}")
def hear_status(jid: str):
    if not mine(hear_jobs, jid): raise HTTPException(404, "That preview is no longer available.")
    return hear_view(hear_jobs[jid])


@app.get("/api/write/hear/{jid}/audio")
def hear_audio(jid: str):
    f = PREVIEWS / f"hear-{jid}.m4a"
    if not mine(hear_jobs, jid) or not f.exists(): raise HTTPException(404, "That preview is no longer available.")
    return FileResponse(f, media_type="audio/mp4")


@app.post("/api/write/review")
async def write_review(body: ScriptIn):
    from starlette.concurrency import run_in_threadpool
    parse_or_422(body.script, body.title, body.subtitle)
    if not config.api_key_status()["set"]: raise HTTPException(400, "Checking your script needs an Anthropic API key. Add one in Settings.")
    try: found, cost = await run_in_threadpool(review.review, body.script)
    except ai.AIError as e: raise HTTPException(400, str(e))
    return {"suggestions": found, "cost": round(cost, 3)}


# ---------------------------------------------------------------- write: talk to Claude to build the script

chat_jobs: dict[str, dict] = {}


class ChatIn(BaseModel):
    messages: list[dict]
    script: str = ""
    project_id: str | None = None
    attachments: list[str] = []           # media-library ids of images attached to the last message
    documents: list[str] = []             # documents dropped in this conversation (ids from /api/write/documents)
    viewing: dict | None = None           # the slide in the player right now: {"slide": "s2", "step": 1}


@app.post("/api/write/documents")
def add_documents(files: list[UploadFile] = File(...)):
    """Documents for the assistant to work from. Each one that can't be read is named, with why."""
    out, errors = [], []
    for f in files[:10]:
        try: out.append(documents.add(f.file.read(documents.MAX_FILE + 1), f.filename or "document"))
        except documents.DocumentError as e: errors.append(str(e))
    return {"items": out, "errors": errors}


MAX_ATTACHED = 12                       # pictures the assistant can look at in one message (they are small, scaled-down copies)


def chat_images(body):
    """Images Claude should see with this message: the attached ones, and up to two library images the message names."""
    last = str(body.messages[-1].get("content", "")) if body.messages else ""
    picks = [media.get(i) for i in body.attachments[:MAX_ATTACHED]]
    for it in media.listing():
        if len(picks) >= MAX_ATTACHED + 2: break
        if it["id"] not in body.attachments and (it["name"].casefold() in last.casefold() or it["id"] in last):
            if sum(1 for p in picks if p and p["id"] not in body.attachments) < 2: picks.append(it)
    out = []
    for it in picks:
        if it:
            try: out.append((it["id"], it["name"] + (" (an SVG, shown on a light and a dark background)" if it["format"] == "svg" else " (a video clip: this is one moment of it)" if it["format"] in media.VIDEO_FORMATS else ""), media.jpeg_for_claude(it)))
            except Exception: pass
    return out


def run_image_ops(job, ops):
    """Carry out the assistant's image edits in order ("previous" is the result of the one before). Each makes a new library item."""
    done, prev, cost = [], None, 0.0
    for k, op in enumerate(ops):
        if op["op"] == "draw":
            try:
                job.update(stage=f"Drawing {str(op.get('name') or '')[:40]}"); it, c = illustrate.draw(op.get("name")); cost += c; done.append({"op": "draw", "item": media_view(it)}); prev = it["id"]
            except (media.MediaError, ai.AIError) as e: done.append({"op": "draw", "error": str(e)}); prev = None
            continue
        target = prev if op.get("asset") == "previous" else op.get("asset")
        if not target: done.append({"op": op["op"], "error": "There was no earlier result to work on."}); continue
        params = {k2: op[k2] for k2 in ("box", "format", "direction", "kind") if op.get(k2) is not None}
        if op.get("size"): params["max"] = int(op["size"])
        if op.get("degrees") is not None: params["degrees"] = int(op["degrees"])
        if op["op"] == "crop" and not params.get("box"): done.append({"op": "crop", "error": "No area to keep was given."}); continue
        try:
            it, c = media.smart_edit(target, op["op"], params, op.get("name"), status=lambda t, k=k: job.update(stage=f"{t} ({k + 1} of {len(ops)})" if len(ops) > 1 else t))
            if op.get("kind") in media.KINDS: it = media.update(it["id"], kind=op["kind"])
            done.append({"op": op["op"], "item": media_view(it)}); prev = it["id"]; cost += c
        except (media.MediaError, ai.AIError) as e: done.append({"op": op["op"], "error": str(e)}); prev = None
        except Exception as e:  # noqa: BLE001
            done.append({"op": op["op"], "error": f"{type(e).__name__}: {e}"}); prev = None
    return done, cost


def run_chat(job, body, designed, slides, module=None):
    turn = {"at": time.time(), "said": str(body.messages[-1].get("content", "")), "script": body.script, "pictures": body.attachments}
    helper = None; res_media = []
    try:
        p = projects.get(body.project_id) if body.project_id and designed else None
        helper = look.Helper(body.script, projects.version_html(p["id"], p["current"]) if p else None, p["script"] if p else None,
                             on_stage=lambda st: job.update(stage=st)) if body.script.strip() else None
        res = chat.turn(body.messages, body.script, designed, slides, on_reply=lambda t: job.update(reply=t), on_web=lambda items: res_media.extend(items), module=module, helper=helper, viewing=body.viewing, documents=documents.for_assistant(body.documents),
                        library=media.catalog_text(), images=chat_images(body), on_stage=lambda st: job.update(stage="Writing the changes into your script…", writing=True))
        if res_media: res["media"] = [{"op": "web", "item": media_view(it)} for it in res_media]
        if res.get("image_ops"):
            job.update(reply=res["reply"], stage="Editing images…")
            done, c = run_image_ops(job, res["image_ops"]); res["media"] = res.get("media", []) + done; res["cost"] = round(res["cost"] + c, 4)
        if p and (res.get("script") or res.get("visual_requests")):           # what pressing Apply will really redesign, whatever the reply says
            try: res["redesigns"] = redesigned_by(p["script"], res.get("script") or body.script, res.get("visual_requests") or [])
            except script.ScriptError: pass
        turn.update({k: res.get(k) for k in ("reply", "summary", "visual_requests", "cost") if res.get(k)}, **({"new_script": res["script"]} if res.get("script") else {}))
        job.update(status="done", result=res, reply=res["reply"])
    except ai.AIError as e:
        job.update(status="failed", error=str(e)); report.note_error("assistant", e, body.project_id)
    except Exception as e:  # noqa: BLE001 — surface anything unexpected, keep the Studio running
        job.update(status="failed", error=f"Something went wrong ({type(e).__name__}: {e})."); report.note_error("assistant", e, body.project_id, e)
    if helper:
        helper.close()
        if helper.used: turn["looked"] = helper.used
    if body.project_id:
        if job.get("error"): turn["error"] = job["error"]
        try: projects.chat_log(body.project_id, {**turn, "seconds": round(time.time() - turn["at"], 1)})
        except OSError: pass


@app.post("/api/write/chat")
def write_chat(body: ChatIn):
    """Start one assistant turn in the background; poll /api/write/chat/{id} for the reply as it streams in."""
    if not config.api_key_status()["set"]: raise HTTPException(400, "The assistant needs an Anthropic API key. Add one in Settings.")
    if not body.messages or body.messages[-1].get("role") != "user" or not str(body.messages[-1].get("content", "")).strip():
        raise HTTPException(400, "Write a message first.")
    p = projects.get(body.project_id) if body.project_id else None
    designed = bool(p and p["versions"])
    slides = {k: {"layout": v.get("layout", "")} for k, v in projects.slides(p["id"]).items()} if designed else {}
    for k in [k for k, j in chat_jobs.items() if time.time() - j["created"] > 3600]: chat_jobs.pop(k, None)
    jid = uuid.uuid4().hex[:10]
    job = chat_jobs[jid] = {"id": jid, "status": "running", "reply": "", "created": time.time(), "owner": workspace.owner()}
    module = {"name": p["name"], "version": p["current"] or None, "tone": p.get("tone")} if p else {"tone": None}
    workspace.thread(run_chat, job, body, designed, slides, module)
    return {"id": jid}


@app.get("/api/write/chat/{jid}")
def write_chat_job(jid: str):
    if not mine(chat_jobs, jid): raise HTTPException(404, "That reply is no longer available.")
    return {k: v for k, v in chat_jobs[jid].items() if k not in ("created", "owner")}


def moment_note(m):
    """Approximate start times, so feedback like "at 2:51" can be matched to a slide."""
    t, rows = 0.6, []
    for i, sl in enumerate(m.slides):
        rows.append(f"s{i + 1} ({sl.title}) starts at about {int(t // 60)}:{int(t % 60):02d}")
        t += sum(len(x.split()) / 2.2 + 0.45 for x in sl.say) + 0.9 + sum(1.6 if a['who'] else 0.5 if not a['do'].startswith('wait') else float(a['do'][6:]) for a in sl.acts)       # (an action takes a second or two)
    return "Times in the feedback (like 2:51) refer to the finished video. Approximate slide start times: " + "; ".join(rows) + "."


def history_note(p, only, current_feedback):
    """Earlier requests that still apply to these slides, so a new change doesn't quietly undo them."""
    entries = [f for f in p.get("feedback", []) if f["text"] != current_feedback]
    keep = [f for f in entries if f["scope"] in ("all", [], None) or (isinstance(f["scope"], list) and (not only or any(x in only for x in f["scope"])))]
    if not keep: return ""
    return ("Earlier changes the author asked for. Keep them in effect unless the new feedback says otherwise:\n"
            + "\n".join(f"- {f['text']}" + (f" (slides {', '.join(f['scope'])})" if isinstance(f["scope"], list) and f["scope"] else "") for f in keep[-8:]))


def phase_of(label):
    """Which stage of a design a progress label belongs to: plan, write, check, fix or review."""
    for key, phase in (("Checking", "check"), ("Fixing", "fix"), ("Reviewing", "review"), ("Applying", "plan"), ("planning", "plan"),
                       ("written", "write"), ("Designing", "write"), ("Done", "done")):
        if key in label: return phase
    return "plan"


def eta_for(job):
    """A rough time left, from the stage a design is in (nothing can be measured while Claude is planning, so no number is guessed)."""
    phase, label = job.get("phase", "plan"), job.get("label", "")
    m = re.search(r"\((\d+) of (\d+)", label)
    left = (int(m.group(2)) - int(m.group(1))) if m else 0
    return {"plan": None, "write": left * 12 + 90, "check": 75, "fix": 60, "review": 30}.get(phase)


def run_design(job, project_id, only=None, feedback="", note="", mode="design", remap=None, check=None):
    """Design, revise or just re-check slides in the background, then save the result as a new version."""
    def progress(f, label): job.update(progress=round(f, 3), label=label, phase=phase_of(label))
    def activity(kind, text): job["activity"].append({"t": round(time.time() - job["started"], 1), "kind": kind, "text": text})
    def thought(key, label, text):
        if text: job["thoughts"][key] = {"label": label, "text": text, "at": time.time()}
        else: job["thoughts"].pop(key, None)
    with design_lock:
        job.update(status="running", started=time.time(), label="Getting ready")
        try:
            p = projects.get(project_id)
            m = script.parse(p["script"])
            brand = config.brand()
            ref = brandkit.reference_file().read_text() if brandkit.reference_file().exists() else None
            prev = projects.slides(project_id) if p["versions"] else {}
            if remap is not None: prev = {new: remap_design(prev[old], old, new) for new, old in remap.items() if old in prev}   # reuse designs after slides moved
            if mode == "reassemble":                      # nothing a slide shows changed (title, timing, order): put the page together again, no Claude
                job.update(progress=0.3, label="Checking every slide, step by step")
                page, found, _ = design._check(m, brand, prev, config.glossary()["banned"], config.motion(), p["script"], config.glossary())
                if not page: raise script.ScriptError("Some slides have no saved design to reuse: " + "; ".join(i.message for i in found[:2]))
                projects.save_version(project_id, page, prev, note or "Script edited", issues=found)
                job.update(status="done", progress=1.0, label="Done", cost=0)
                return
            if mode == "improve":                         # watch the slides as they are, and let the designer improve what a viewer would notice
                res = design.design(m, brand, reference=ref, previous=prev, progress=progress, tone=p.get("tone"), activity=activity, thought=thought, effort={"design": config.design_effort()},
                                    motion=config.motion(), script_text=p["script"], polish="always", watching=True, locked=locked_slides(prev))
                projects.save_version(project_id, res["html"], res["slides"], note or "Improved after watching it", cost=res["cost"], issues=res["issues"])
                job.update(status="done", progress=1.0, label="Done", cost=round(res["cost"], 2)); return
            if mode == "basic":
                page = compose.basic_module(m, brand, motion=config.motion(), script_text=p["script"])
                job.update(progress=0.3, label="Checking every slide, step by step")
                found = verify.inspect(page, m, config.glossary()["banned"], shots=False)["issues"]
                projects.save_version(project_id, page, None, note or "Quick layout", issues=found, mode="basic")
                job.update(status="done", progress=1.0, label="Done", cost=0)
                return
            res = design.design(m, brand, reference=ref, previous=prev, only=only, feedback=feedback, progress=progress, tone=p.get("tone"), watching=not feedback, locked=locked_slides(prev),
                                activity=activity, thought=thought, effort={"design": config.design_effort()},
                                motion=config.motion(), script_text=p["script"],
                                timing_note=(moment_note(m) + "\n" + history_note(p, only, feedback)).strip() if feedback else "")
            asked = [x for x in only or [] if check and (re.search(rf"\b{x}\b", check) or not re.search(r"\bs\d+\b", check))]               # the slides the request is about
            if asked and prev and len(asked) <= look.MAX_CHECKED and p["versions"]:             # `check`: how it was asked to look, in the person's words
                res = checked_design(job, p, m, brand, ref, res, asked, check, remap, progress, activity, thought)
            problems = [i for i in res["issues"] if i.kind != "invented"] + [i for i in res["issues"] if i.kind == "invented"]
            if only and p["versions"]: problems += kept_issues(p, only, remap, problems)
            projects.save_version(project_id, res["html"], res["slides"], note, cost=res["cost"], issues=problems)
            job.update(status="done", progress=1.0, label="Done", cost=round(res["cost"], 2))
        except (ai.AIError, script.ScriptError) as e:
            job.update(status="failed", error=str(e)); report.note_error("design", e, project_id)
        except Exception as e:  # noqa: BLE001 — surface anything unexpected, keep the Studio running
            job.update(status="failed", error=f"Something went wrong while designing the slides ({type(e).__name__}: {e})."); report.note_error("design", e, project_id, e)


def checked_design(job, p, m, brand, ref, res, only, feedback, remap, progress, activity, thought):
    """Look at the changed slides and compare them with what was asked. If it isn't there, the designer gets one more go, told exactly what is missing.
    The answer is kept on the job ("checked"), so the person is told what was seen instead of just "done"."""
    request = feedback[:4000]
    try:
        old = (projects.version_html(p["id"], p["current"]), script.parse(json.loads((projects.folder(p["id"]) / "versions" / f"v{p['current']}.json").read_text()).get("script") or p["script"]))
        for go in range(2):
            job.update(progress=0.96, label="Checking the change against what you asked")
            got, cost = look.check_change(request, m, old, res["html"], only, remap); res["cost"] += cost
            activity("check", ("Done as asked: " if got["done"] else "Not there yet: ") + got["seen"]); job["checked"] = {"done": got["done"], "seen": got["seen"]}
            if got["done"] or go or not got["fix"].strip(): break
            again = design.design(m, brand, reference=ref, previous=res["slides"], only=only, feedback=f"{feedback}\n\nA first attempt was made, but this is still missing. Do exactly this: {got['fix']}", progress=lambda f, l: progress(0.9, l),
                                  tone=p.get("tone"), activity=activity, thought=thought, effort={"design": config.design_effort()}, motion=config.motion(), script_text=p["script"], polish=False)
            res = {**again, "cost": res["cost"] + again["cost"]}
    except Exception as e: report.note_error("checking a change", e, p["id"], e)                          # noqa: BLE001 — the change itself stands
    return res


def kept_issues(p, only, remap, found):
    """When only some slides were redesigned only those were measured: what the last check said about the others still holds (under their
    new ids, if slides moved), so it stays listed instead of looking fixed."""
    last = next((v for v in p["versions"] if v["n"] == p["current"]), p["versions"][-1])
    now = {(i.slide, i.message) for i in found}; moved = {}
    for new, old in (remap or {i["slide"]: i["slide"] for i in last["issues"]}).items(): moved.setdefault(old, new)
    moved.setdefault("s0", "s0"); out = []
    for i in last["issues"]:
        to = moved.get(i["slide"])
        if to and to not in only and (to, i["message"]) not in now: out.append({**i, "slide": to})
    return out


def start_design(project_id, **kw):
    jid = uuid.uuid4().hex[:10]
    job = design_jobs[jid] = {"id": jid, "project": project_id, "status": "queued", "progress": 0.0, "label": "Waiting to start", "created": time.time(), "owner": workspace.owner(),
                              "phase": "plan", "activity": [], "thoughts": {}}
    workspace.thread(run_design, job, project_id, **kw)
    return job


class GenerateIn(ScriptIn):
    mode: str = "design"


@app.post("/api/write/generate")
def write_generate(body: GenerateIn):
    m = parse_or_422(body.script, body.title, body.subtitle)
    if body.mode == "design" and not config.api_key_status()["set"]:
        raise HTTPException(400, "Designing slides needs an Anthropic API key. Add one in Settings, or choose the quick layout.")
    p = projects.create(m.title, body.script)
    job = start_design(p["id"], note="First design" if body.mode == "design" else "Quick layout", mode=body.mode)
    return {"job": job, "project": p["id"]}


@app.get("/api/write/jobs/{jid}")
def write_job(jid: str):
    job = mine(design_jobs, jid)
    if not job: raise HTTPException(404)
    j = dict(job)
    j["activity"] = list(job["activity"])[-80:]                                       # snapshots: calls run side by side and keep adding
    j["thoughts"] = sorted((dict(v) for v in list(job["thoughts"].values())), key=lambda v: v["at"])[-3:]
    if j["status"] == "running": j["eta"] = eta_for(job)
    return j


@app.get("/api/write/active")
def write_active():
    """Designs still running or waiting, so a reloaded page can pick them up again."""
    return [dict(j) for j in list(design_jobs.values()) if j["status"] in ("queued", "running") and workspace.mine(j)]


def project_view(pid, version=None):
    """A module as the Write page shows it: the current version, or (`version`) an earlier one, whole: its script, slides and checks."""
    p = projects.get(pid)
    if not p: raise HTTPException(404, "That module wasn't found.")
    if version is not None and version not in [v["n"] for v in p["versions"]]: raise HTTPException(404, "That version doesn't exist.")
    viewing = version is not None and version != p["current"]
    n = version if viewing else p["current"]
    shown = (projects.version_script(pid, n) or p["script"]) if viewing else projects.working_script(p)
    try: m = script.parse(shown); outl, title = outline(m), m.title
    except script.ScriptError: outl, title = None, p["title"]
    cur = next((v for v in p["versions"] if v["n"] == n), None)
    return {**{k: p[k] for k in ("id", "name", "created", "updated", "current", "feedback")}, "title": title, "script": shown,
            "tone": p.get("tone") or "", "default_tone": config.writing_tone(),
            "version": n, "viewing": viewing, "has_draft": p.get("draft") is not None,
            "designed_script": p["script"] if p["versions"] else "",
            "versions": [{k: v[k] for k in ("n", "at", "note", "cost", "mode")} | {"label": v.get("label", ""), "kind": projects.kind_of(v.get("note"))} for v in p["versions"]],
            "issues": (cur or {}).get("issues", []), "outline": outl,
            "locks": list(locked_slides(projects.slides(pid, n))),
            "slides": {k: {"layout": v["layout"], "summary": v["summary"]} for k, v in projects.slides(pid, n).items()}}


@app.get("/api/projects")
def list_projects(): return projects.listing()


class NewModuleIn(BaseModel):
    name: str


@app.post("/api/projects")
def create_project(body: NewModuleIn):
    """Start a module: a name, and a script that begins with the video's title (the name without its number)."""
    try: name = projects.clean_name(body.name)
    except ValueError as e: raise HTTPException(400, str(e))
    if projects.name_taken(name): raise HTTPException(409, f"You already have a module called “{name}”.")
    title = projects.video_title(name)
    p = projects.create(title, f"Title: {title}\n", name=name)
    return project_view(p["id"])


class PatchIn(BaseModel):
    name: str | None = None
    script: str | None = None
    tone: str | None = None                       # "" = the Studio's default tone


@app.patch("/api/projects/{pid}")
def patch_project(pid: str, body: PatchIn):
    """Rename a module (its id and address stay the same) and/or save the script as it is being written."""
    if not projects.get(pid): raise HTTPException(404, "That module wasn't found.")
    if body.name is not None:
        try: projects.rename(pid, body.name)
        except ValueError as e: raise HTTPException(409 if "already have" in str(e) else 400, str(e))
    if body.script is not None:
        if len(body.script) > 400_000: raise HTTPException(413, "That script is too long.")
        projects.save_draft(pid, body.script)
    if body.tone is not None:
        if body.tone and body.tone not in config.TONES: raise HTTPException(400, "Unknown tone.")
        projects.set_tone(pid, body.tone or None)
    p = projects.get(pid)
    return {"id": pid, "name": p["name"], "updated": p["updated"], "tone": p.get("tone") or ""}


@app.get("/api/projects/{pid}/chat")
def get_chat(pid: str):
    if not projects.get(pid): raise HTTPException(404)
    return {"items": projects.chat_load(pid)}


class ChatSaveIn(BaseModel):
    items: list[dict]


@app.put("/api/projects/{pid}/chat")
def put_chat(pid: str, body: ChatSaveIn):
    if not projects.get(pid): raise HTTPException(404)
    projects.chat_save(pid, body.items); return {"ok": True}


@app.get("/api/projects/{pid}")
def get_project(pid: str, v: int | None = None): return project_view(pid, v)


@app.post("/api/projects/{pid}/copy")
def copy_project(pid: str):
    """Make a copy of a module, to try something without touching the original."""
    try: p = projects.copy(pid)
    except ValueError as e: raise HTTPException(404, str(e))
    return {"id": p["id"], "name": p["name"]}


@app.delete("/api/projects/{pid}")
def delete_project(pid: str):
    projects.delete(pid); return {"ok": True}


@app.get("/api/projects/{pid}/module.html", response_class=HTMLResponse)
def project_module(pid: str, v: int | None = None):
    p = projects.get(pid)
    if not p: raise HTTPException(404)
    page = projects.version_html(pid, v or p["current"])
    if page is None: raise HTTPException(404, "That version doesn't exist.")
    return HTMLResponse(compose.with_hold(compose.refresh_player(page), config.hold_seconds()), headers={"Cache-Control": "no-store"})


def attachment(filename):
    """A Content-Disposition for a file name that may hold characters like "·": a plain fallback plus the UTF-8 form browsers prefer."""
    from urllib.parse import quote
    plain = re.sub(r'[^\x20-\x7e]', "", filename).replace('"', "").strip() or "module"
    return f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(filename)}"


@app.get("/api/projects/{pid}/download")
def download_module(pid: str, v: int | None = None):
    """The module as one HTML file to review or share: it plays with the browser's voice, works offline (fonts embedded) and can be
    opened again here as an editable project."""
    p = projects.get(pid)
    if not p: raise HTTPException(404)
    page = projects.version_html(pid, v or p["current"])
    if page is None: raise HTTPException(404, "That version doesn't exist.")
    name = re.sub(r'[^\w\-· ]+', "", p["name"]).strip() or "module"
    return HTMLResponse(compose.embed_fonts(compose.with_hold(compose.refresh_player(page), config.hold_seconds())), headers={"Content-Disposition": attachment(f"{name}.html"), "Cache-Control": "no-store"})


MAX_MODULE_FILE = 1024 ** 3             # an export with its history carries every version's pictures: nine versions can be 200 MB


@app.post("/api/projects/import")
def import_module(file: UploadFile = File(...)):
    """Open a module file made by the Studio (here or on another computer) as an editable project.
    (A plain `def`, so it runs in a worker thread: the checker drives a browser.)"""
    raw = file.file.read()
    if len(raw) > MAX_MODULE_FILE: raise HTTPException(413, f"That file is too large (the limit is {MAX_MODULE_FILE // 1024 ** 3} GB).")
    try: page = raw.decode("utf-8")
    except UnicodeDecodeError: raise HTTPException(422, "That doesn't look like a module file.")
    return import_text(page)


def import_text(page, foreign=True):
    """A module page (.html) or module file (.h2m.json / .yaml) made in the Studio, opened as a new project. `foreign`: also open a narrated
    page made elsewhere (the Write page does; opening a video package doesn't, as that page is only made into a video again)."""
    if modulefile.sniff(page): return import_module_file(page)
    data = compose.read_project(page)
    if not data and foreign: return import_foreign_page(page)
    if not data:
        raise HTTPException(422, "This file wasn't made in the Studio, so it can't be opened for editing here. "
                                 "You can still turn it into a video: use Create video.")
    try: m = script.parse(data["script"])
    except script.ScriptError as e: raise HTTPException(422, f"The script inside this file couldn't be read: {e}")
    slides = data.get("slides") if isinstance(data.get("slides"), dict) else None
    p = projects.create(m.title, data["script"], name=m.title)
    media.adopt_from_page(page, [x for sl in m.slides for x in sl.images])
    found = verify.inspect(page, m, config.glossary()["banned"], shots=False)["issues"]
    note = "Imported from a file" + (" (changed outside the Studio)" if data["edited"] else "")
    projects.save_version(p["id"], page, slides, note, issues=found, mode="design" if slides else "basic")
    added = {}
    for word, said in (data.get("pronunciations") or {}).items():         # only words this computer doesn't have yet; nothing is overwritten
        if isinstance(word, str) and isinstance(said, str) and word not in config.glossary()["pronunciations"]: added[word] = said
    if added: config.set_glossary({"pronunciations": {**config.glossary()["pronunciations"], **added}})
    return {"project": p["id"], "name": p["name"], "title": m.title, "edited": data["edited"], "pronunciations_added": len(added)}


def import_foreign_page(page):
    """Open a narrated HTML module the Studio didn't make (written elsewhere, say in a Claude chat) as a project: its slides stay exactly as
    they are, and the script is rebuilt from their narration and headings."""
    try: text, title = htmlimport.script_from_page(page)
    except (cli.ConversionError, script.ScriptError) as e:
        raise HTTPException(422, f"This file wasn't made in the Studio, and it couldn't be read as a narrated slide module either: {e} "
                                 "You can still try Create video.")
    p = projects.create(title, text, name=title)
    projects.save_version(p["id"], htmlimport.adopt_studio_player(page), None, "Imported from an HTML file (slides kept as they are)", mode="basic")
    return {"project": p["id"], "name": p["name"], "title": title, "edited": False, "pronunciations_added": 0, "foreign": True}


def import_module_file(text):
    """Open a module file (.h2m.json or .h2m.yaml) as a new project, with its versions if it has them."""
    try: got = modulefile.loads(text)
    except modulefile.ModuleFileError as e: raise HTTPException(422, str(e))
    doc = got["doc"]
    versions = sorted((v for v in doc.get("versions") or [] if isinstance(v.get("html"), str)), key=lambda v: v["n"])
    try: m = script.parse(doc["script"]); title = m.title
    except script.ScriptError as e:
        if versions: raise HTTPException(422, f"The script inside this file couldn't be read: {e}")
        m, title = None, str(doc.get("title") or doc.get("name") or "Module")             # a module that is only a name and a title so far
    current = next((v["html"] for v in versions if v["n"] == doc.get("current")), "")
    if current: media.adopt_from_page(current, [x for sl in (m.slides if m else []) for x in sl.images])           # its pictures come along
    p = projects.create(title, doc["script"], name=doc.get("name") or title)             # a name you already use gets "(2)" rather than a second copy of it
    for v in versions:
        slides = v.get("slides") if isinstance(v.get("slides"), dict) else None
        is_current = v["n"] == doc.get("current")
        found = verify.inspect(v["html"], m, config.glossary()["banned"], shots=False)["issues"] if is_current else []   # the others are history
        note = (v.get("note") or "Imported from a file") if len(versions) > 1 else "Imported from a file" + (" (changed outside the Studio)" if got["edited"] else "")
        projects.save_version(p["id"], v["html"], slides, note, issues=found, script_text=v.get("script") or doc["script"], label=v.get("label") if isinstance(v.get("label"), str) else None,
                              mode=v.get("mode") if v.get("mode") in ("design", "basic") else ("design" if slides else "basic"),
                              at=v.get("at") if isinstance(v.get("at"), (int, float)) else None)
    if versions:
        saved = projects.get(p["id"])["versions"]
        projects.set_current(p["id"], saved[[v["n"] for v in versions].index(doc["current"])]["n"])
        projects.set_script(p["id"], doc["script"])                      # the file's own script wins: a hand edit there is the person's intent
    added = {}
    for word, said in (doc.get("pronunciations") or {}).items():
        if isinstance(word, str) and isinstance(said, str) and word not in config.glossary()["pronunciations"]: added[word] = said
    if added: config.set_glossary({"pronunciations": {**config.glossary()["pronunciations"], **added}})
    return {"project": p["id"], "name": p["name"], "title": title, "edited": got["edited"], "pronunciations_added": len(added),
            "versions": len(versions), "designed": bool(versions)}


@app.get("/api/projects/{pid}/export")
def export_module(pid: str, format: str = "json", history: bool = False, v: int | None = None, inline: bool = False):
    """The module as one file you can share: script, slide designs, the finished page and (optionally) every version.
    JSON by default; format=yaml gives the same data for reading. `inline` shows it instead of downloading it."""
    if format not in ("json", "yaml"): raise HTTPException(400, "format must be json or yaml")
    try: doc = modulefile.build(pid, version=v, history=history)
    except modulefile.ModuleFileError as e: raise HTTPException(404, str(e))
    body = modulefile.dumps(doc, format)
    if inline:                                 # reading, not downloading: an embedded image is a line, not pages of encoded data
        body = re.sub(r"data:(image|font|video)/[\w.+-]+;base64,[A-Za-z0-9+/=]{200,}", lambda m: f"<embedded {m.group(1)}, {len(m.group(0)) * 3 // 4 // 1024} KB>", body)
    head = {"Cache-Control": "no-store"}
    if not inline: head["Content-Disposition"] = attachment(modulefile.filename(doc["name"], format))
    return Response(body, media_type="text/plain; charset=utf-8" if inline else ("application/x-yaml" if format == "yaml" else "application/json"), headers=head)


# ---------------------------------------------------------------- report a problem

class ReportIn(BaseModel):
    project: str | None = None
    note: str = ""
    chat: bool = True
    script: bool = True
    slides: bool = False
    browser: dict = {}
    preview: bool = False


@app.post("/api/report")
def make_report(body: ReportIn):
    """What a problem report holds (preview), or the report itself as one zip to save. Nothing is sent anywhere."""
    if body.project and not projects.get(body.project): raise HTTPException(404, "That module wasn't found.")
    files = report.build(body.project, body.note, body.browser, body.chat, body.script, body.slides and not body.preview)
    if body.preview: return {"text": files["report.md"], "files": [{"name": k, "kb": max(1, len(v.encode()) // 1024)} for k, v in files.items()]}
    name = (projects.get(body.project)["name"] if body.project else "Studio") + " problem report " + time.strftime("%Y-%m-%d %H%M")
    return Response(report.zipped(files), media_type="application/zip", headers={"Content-Disposition": attachment(f"{name}.zip"), "Cache-Control": "no-store"})


# ---------------------------------------------------------------- the media library

media_jobs = {}                       # id -> an edit running in the background (removing a background can take a while the first time)


def media_view(it):
    view = {**it, "url": url(f"/api/media/{it['id']}/file"), "preview": url(f"/api/media/{it['id']}/preview"), "video": it["format"] in media.VIDEO_FORMATS}
    if (it.get("animated") or {}).get("mode") == "character":
        view["actor"] = {"clips": {k: {"clip": c, "seconds": (media.get(c) or {}).get("seconds", 0)} for k, c in (it.get("actions") or {}).items() if media.get(c)},
                         "motions": list(media.MOTIONS)}
    return view


@app.get("/api/media")
def list_media(): return {"items": [media_view(i) for i in media.listing()], "kinds": list(media.KINDS)}


def _describe_later(ids):
    def run():
        for iid in ids:
            try: media.describe(iid)
            except Exception: pass                                     # a description is a nicety; the image is there either way
    if config.api_key_status()["set"]: workspace.thread(run)


class DrawIn(BaseModel):
    what: str


@app.post("/api/media/draw")
def draw_media(body: DrawIn):
    """Have Claude draw an illustration in the brand's colours; it goes into the library."""
    if not config.api_key_status()["set"]: raise HTTPException(400, "Add your Anthropic API key in Settings first.")
    try: it, cost = illustrate.draw(body.what)
    except media.MediaError as e: raise HTTPException(422, str(e))
    except ai.AIError as e: raise HTTPException(502, str(e))
    return {"item": media_view(it), "cost": round(cost, 3)}


@app.post("/api/media")
def upload_media(files: list[UploadFile] = File(...)):
    """Add one or more images to the library. Claude writes a description of each in the background (when an API key is set)."""
    out, errors = [], []
    for f in files[:20]:
        try: out.append(media.add(f.file.read(media.MAX_VIDEO_UPLOAD + 1), f.filename or "image"))
        except media.MediaError as e: errors.append(f"{f.filename}: {e}")
    if not out and errors: raise HTTPException(422, "; ".join(errors))
    _describe_later([i["id"] for i in out])
    return {"items": [media_view(i) for i in out], "errors": errors}


def _item(iid):
    it = media.get(iid)
    if it is None: raise HTTPException(404, "That image isn't in the library.")
    return it


@app.get("/api/media/{iid}/bundle")
def media_bundle(iid: str):
    """A character as one small file to share: the character, his action clips and the cut-out they came from."""
    _item(iid)
    try: name, data = media.export_bundle(iid)
    except media.MediaError as e: raise HTTPException(400, str(e))
    return Response(data, media_type="application/zip", headers={"Content-Disposition": attachment(name), "Cache-Control": "no-store"})


class MapIn(BaseModel):
    places: str


@app.post("/api/media/map")
def add_map(body: MapIn):
    """A real map of one or more places (“Mountain View, California · Bangalore, India”), pinned and labelled, added to the library."""
    from html2mp4 import maps
    try: it = maps.ensure(body.places[:300])
    except maps.MapError as e: raise HTTPException(422, str(e))
    return {"item": media_view(it)}


@app.post("/api/media/import")
def import_character(file: UploadFile = File(...)):
    """Bring in a character file made by Export this character, here or on another computer."""
    try: it, notes = media.import_bundle(file.file.read(media.MAX_VIDEO_UPLOAD + 1))
    except media.MediaError as e: raise HTTPException(422, str(e))
    return {"item": media_view(it), "notes": notes}


FILE_SAFETY = {"Content-Security-Policy": "sandbox; default-src 'none'; img-src data:; style-src 'unsafe-inline'; font-src data:; media-src 'self'",
               "X-Content-Type-Options": "nosniff"}      # a library file opened by itself (an SVG from the web, say) can never run a script as the person


@app.get("/api/media/{iid}/file")
def media_file(iid: str):
    it = _item(iid)
    return FileResponse(media.path(it), media_type=media.MIME[it["format"]], headers={"Cache-Control": "no-store", **FILE_SAFETY})


@app.get("/api/media/{iid}/preview")
def media_preview(iid: str):
    """What to show for the image in the Studio: an animation plays (as animated WebP); anything else is a small still."""
    it = _item(iid)
    try: data, mime = media.preview(it, 480 if not it.get("animated") else 420)    # a clip's still is its poster frame
    except media.MediaError as e: raise HTTPException(400, str(e))
    return Response(data, media_type=mime, headers={"Cache-Control": "no-store", **FILE_SAFETY})


@app.get("/api/media/{iid}/download")
def media_download(iid: str, format: str | None = None, row: int = 0):
    it = _item(iid)
    fmt = format or it["format"]
    if fmt == it["format"] and not it.get("animated"): data, mime = media.path(it).read_bytes(), media.MIME[it["format"]]
    else:
        try: data, mime = media.export(it, fmt, row)
        except media.MediaError as e: raise HTTPException(400, str(e))
    ext = {"image/jpeg": "jpg"}.get(mime, mime.split("/")[1].replace("svg+xml", "svg"))
    return Response(data, media_type=mime, headers={"Content-Disposition": attachment(f"{it['name']}{' (talking)' if row else ''}.{ext}"), "Cache-Control": "no-store"})


class MediaPatchIn(BaseModel):
    name: str | None = None
    kind: str | None = None
    description: str | None = None
    speaker: str | None = None                                         # a character speaks as this speaker in scripts ("" = the narrator)
    voice: str | None = None                                           # the voice a character speaks with ("" = the default character voice)


@app.patch("/api/media/{iid}")
def patch_media(iid: str, body: MediaPatchIn):
    _item(iid)
    try: return media_view(media.update(iid, body.name, body.kind, body.description, body.speaker, body.voice))
    except media.MediaError as e: raise HTTPException(400, str(e))


class ActionIn(BaseModel):
    name: str
    clip: str
    start: float | None = None                                         # use only this part of the clip (seconds)
    end: float | None = None


@app.post("/api/media/{iid}/actions")
def add_action(iid: str, body: ActionIn):
    """Make a clip (or a part of it) one of a character's actions, under a name like `wave` that scripts can ask for ("Spotter animate: wave").
    A clip filmed on a green screen is cut out to match the character, which takes a little while."""
    _item(iid)
    try: return media_view(media.link_action(iid, body.name, body.clip, body.start, body.end))
    except media.MediaError as e: raise HTTPException(400, str(e))


@app.delete("/api/media/{iid}/actions/{name}")
def remove_action(iid: str, name: str):
    _item(iid)
    try: return media_view(media.unlink_action(iid, name))
    except media.MediaError as e: raise HTTPException(400, str(e))


@app.delete("/api/media/{iid}")
def delete_media(iid: str):
    media.delete(iid); return {"ok": True}


class MediaEditIn(BaseModel):
    op: str
    params: dict = {}
    name: str | None = None


def run_media_edit(job, iid, body):
    try:
        it, cost = media.smart_edit(iid, body.op, body.params, body.name, status=lambda t: job.update(label=t))
        job.update(status="done", item=media_view(it), cost=round(cost, 4), label="Done")
    except (media.MediaError, ai.AIError) as e: job.update(status="failed", error=str(e))
    except Exception as e:  # noqa: BLE001
        job.update(status="failed", error=f"The edit didn't work ({type(e).__name__}: {e})."); report.note_error("picture edit", e, exc=e)


@app.post("/api/media/{iid}/edit")
def edit_media(iid: str, body: MediaEditIn):
    """Edit an image (crop, cut out, resize, convert, make it talk...). The result is a new library item; the original stays."""
    _item(iid)
    if body.op not in media.OPS: raise HTTPException(400, f"Unknown edit. Available: {', '.join(media.OPS)}.")
    if body.op == "talk" and not body.params.get("mouth") and not config.api_key_status()["set"]:
        raise HTTPException(400, "Finding the mouth needs Claude: add your Anthropic API key in Settings.")
    if body.op == "animate" and body.params.get("parts") is None and not config.api_key_status()["set"]:
        raise HTTPException(400, "Bringing a character to life needs Claude to find its parts: add your Anthropic API key in Settings.")
    jid = uuid.uuid4().hex[:10]
    job = media_jobs[jid] = {"id": jid, "status": "running", "label": "Starting…", "created": time.time(), "owner": workspace.owner()}
    workspace.thread(run_media_edit, job, iid, body)
    return {"id": jid}


@app.get("/api/media/jobs/{jid}")
def media_job(jid: str):
    if not mine(media_jobs, jid): raise HTTPException(404)
    return {k: v for k, v in media_jobs[jid].items() if k != "owner"}


@app.post("/api/media/{iid}/describe")
def describe_media(iid: str):
    _item(iid)
    if not config.api_key_status()["set"]: raise HTTPException(400, "Describing images needs an Anthropic API key. Add one in Settings.")
    try: it, cost = media.describe(iid)
    except (media.MediaError, ai.AIError) as e: raise HTTPException(400, str(e))
    return media_view(it) | {"cost": cost}


narrations = {}                       # id -> progress of a voice being made (only while it is being made)
NARRATION_SPEED = 0.90


def narration_voice():
    """The voice the review player's Studio voice is made with when the real one hasn't been: listening while writing must not use up a
    paid voice (ElevenLabs, Google, Groq), so it is a voice on this computer (Kokoro) of the same gender."""
    v = config.narrator_voice()
    return ("am_michael" if compose.voice_sex(v) == "male" else config.KOKORO_DEFAULT) if cloudvoice.online(v) else v


def preview_scenes(scenes):
    """The scenes with every speaker's paid voice swapped for a voice on this computer, at its natural pitch."""
    _, _d, male, _st, pace = cli.CHARACTER_VOICES[script.DEFAULT_CHARACTER_VOICE]
    for sc in scenes:
        v = sc.get("voices")
        if v: sc["voices"] = {ci: (cli.join_voice("af_bella" if compose.voice_sex(x) == "female" else male, 0, pace) if cloudvoice.online(x) else x) for ci, x in v.items()}
    return scenes


@functools.lru_cache(maxsize=2)
def _player_scenes(page): return cli.load_scenes(compose.refresh_media(page))


@functools.lru_cache(maxsize=2)
def player_jaws(page): return media.page_jaws(page)


def player_scenes(page):
    """A page's sentences as the player has them (an older page gets its pauses where the script has them). Remembered, as every sentence asks."""
    return copy.deepcopy(_player_scenes(page))


def narration_plan(pid, v, real=None):
    """(scenes, pronunciations, cache, files, voice): the sentences of a module version and where their voiced clips live. The addresses
    depend only on the module and the settings, never on a running job, so they stay valid when the Studio is restarted.
    The video's own voices are used when every one of their clips is already saved (a video was made: it costs nothing); otherwise voices
    on this computer stand in for the paid ones. `real`: which of the two, for a page that already has one of them."""
    p = projects.get(pid)
    page = projects.version_html(pid, v or p["current"]) if p else None
    if page is None: raise HTTPException(404, "That module wasn't found.")
    pron = config.glossary().get("pronunciations", {})
    cache = cli.CACHE / "tts"
    def plan(scenes, voice):
        return scenes, pron, cache, [[cli.clip_path(cli.voiced(sc, ci, voice), cli.chunk_voice(sc, ci, voice), NARRATION_SPEED, cache, pron) for ci in range(len(sc["chunks"]))] for sc in scenes], voice
    if real is not False:
        own = plan(player_scenes(page), config.narrator_voice())
        if real or narration_saved(own[3]): return own
    return plan(preview_scenes(player_scenes(page)), narration_voice())


def narration_saved(files): return all(f.exists() and f.with_suffix(".json").exists() for row in files for f in row)


def narration_cuts(scenes, files, times, pron):
    """Where the player holds a sentence for a pause written inside it: [[ [[seconds into the clip, pause], ...] per sentence ] per slide]."""
    audio = [[cli.sf.read(f, dtype="float32")[0] if cli.pauses(sc, ci) else None for ci, f in enumerate(row)] for sc, row in zip(scenes, files)]
    cuts = cli.sentence_cuts(scenes, audio, times, pron)
    return [[[[at, secs] for at, secs, _ in cuts.get((si, ci), ())] for ci in range(len(row))] for si, row in enumerate(files)]


def narration_mouths(scenes, files, jaws):
    """The talking picture a character is at while it speaks, 30 times a second (None for the narrator's sentences), as in the video."""
    talk = cli.speaker_jaws(jaws)
    def one(f, who): return cli.mouth_path(cli.mouth_levels(cli.sf.read(f, dtype="float32")[0]), talk[who]) if who in talk else None
    return [[one(f, (sc.get("who") or {}).get(ci)) for ci, f in enumerate(row)] for sc, row in zip(scenes, files)]


def narration_ready(pid, v, plan):
    scenes, pron, cache, files, voice = plan
    if not narration_saved(files): return None
    real = any(cloudvoice.online(x) for x in [voice, *(y for sc in scenes for y in (sc.get("voices") or {}).values())])      # (none is online: both are the same)
    q = f"?real={int(real)}" + (f"&v={v}" if v else "")
    return {"status": "done", "progress": 1.0, "label": "Ready", "error": "",
            "urls": [[url(f"/api/projects/{pid}/narration/audio/{si}/{ci}{q}") for ci in range(len(row))] for si, row in enumerate(files)],
            "times": (times := cli.word_times(scenes, voice, NARRATION_SPEED, cache, pron)), "cuts": narration_cuts(scenes, files, times, pron),
            "mouth": narration_mouths(scenes, files, player_jaws(projects.version_html(pid, v or projects.get(pid)["current"])))}


@app.post("/api/projects/{pid}/narration")
def make_narration(pid: str, v: int | None = None):
    """Make sure the module's sentences are voiced with the studio voice, so the review player can play what the video will sound like.
    Already voiced: the answer is immediate ("ready"). Otherwise a job reports honest progress. Never uses a paid voice."""
    plan = narration_plan(pid, v)
    ready = narration_ready(pid, v, plan)
    if ready: return {"id": None, "ready": ready}
    scenes, pron, cache, _, voice = plan
    jid = uuid.uuid4().hex[:10]
    total = cli.pending(scenes, voice, NARRATION_SPEED, cache, pron, timings=True)
    job = narrations[jid] = {"status": "running", "progress": 0.0, "label": "Starting…", "error": "", "done": 0, "total": total, "owner": workspace.owner()}

    def work():
        try:
            def status(what):
                job["label"] = ("Waiting for another voice job to finish (a video may be rendering)…" if what == "waiting"
                                else "Loading the voice…")
            def progress(f):
                done = min(total, int(round(f * total)))
                job.update(progress=round(f, 3), done=done, label=f"Making the voice: sentence {min(total, done + 1)} of {total}")
            cli.synthesize(scenes, voice, NARRATION_SPEED, cache, progress=progress, pronounce=pron, timings=True, status=status)
            job.update(narration_ready(pid, v, plan) or {"status": "failed", "error": "The voice files could not be found afterwards."})
        except Exception as e:  # noqa: BLE001
            job.update(status="failed", error=f"The studio voice couldn't be prepared ({type(e).__name__}: {e})."); report.note_error("studio voice", e, pid, e)
    workspace.thread(work)
    return {"id": jid, "ready": None}


@app.get("/api/narration/{jid}")
def narration_status(jid: str):
    job = mine(narrations, jid)
    if not job: raise HTTPException(404, "That voice job is no longer running. Press Studio voice again.")
    return {k: v for k, v in job.items() if k != "owner"}


@app.get("/api/projects/{pid}/narration/audio/{si}/{ci}")
def narration_audio(pid: str, si: int, ci: int, v: int | None = None, real: bool | None = None):
    files = narration_plan(pid, v, real)[3]
    try: path = files[si][ci]
    except IndexError: raise HTTPException(404)
    if not path.exists(): raise HTTPException(404, "That sentence hasn't been voiced yet.")
    return FileResponse(path, media_type="audio/wav", headers={"Cache-Control": "max-age=3600"})


class ReviseIn(BaseModel):
    feedback: str
    scope: list[str] = []


@app.post("/api/projects/{pid}/revise")
def revise(pid: str, body: ReviseIn):
    p = projects.get(pid)
    if not p or not p["versions"]: raise HTTPException(404, "Design the slides first.")
    if not config.api_key_status()["set"]: raise HTTPException(400, "Add your Anthropic API key in Settings first.")
    if not body.feedback.strip(): raise HTTPException(400, "Write what you'd like changed.")
    refuse_locked(pid, body.scope, parse_or_422(p["script"]))
    projects.add_feedback(pid, body.feedback.strip(), body.scope or "all")
    return {"job": start_design(pid, only=body.scope or None, feedback=body.feedback.strip(), note=f"Feedback: {body.feedback.strip()[:70]}", check=body.feedback.strip())}


def locked_slides(slides): return tuple(k for k, v in (slides or {}).items() if v.get("locked"))


def refuse_locked(pid, ids, m):
    """A locked slide is never redesigned: say which, instead of quietly changing it or quietly leaving it out."""
    held = [i for i in ids if i in locked_slides(projects.slides(pid))]
    if held: raise HTTPException(409, f"“{m.slides[int(held[0][1:]) - 1].title}” is locked, and this would redesign it. Unlock it under Slides first, or leave that slide out of the change.")


def edited_slides(pid, slides, note):
    """Save slides changed by hand as a new version: put together and checked, no Claude."""
    p = projects.get(pid); m = parse_or_422(p["script"])
    with check_lock: page, issues, _ = design._check(m, config.brand(), slides, config.glossary()["banned"], config.motion(), p["script"], config.glossary())
    wrong = [i.message for i in issues if i.severity == "error" and i.kind in ("rule", "narration", "missing")]
    if not page or wrong: raise HTTPException(422, "That change doesn't work: " + "; ".join(wrong[:2] or [i.message for i in issues[:2]]))
    projects.save_version(pid, page, slides, note, issues=issues); return projects.get(pid)["current"]


@app.get("/api/projects/{pid}/slides/{sid}/timing")
def slide_timing(pid: str, sid: str):
    """What appears on a slide, and at which word, for the timing editor."""
    p = projects.get(pid); sl = projects.slides(pid) if p else {}
    if sid not in sl: raise HTTPException(404, "That slide has no design to time (the title slide and the quick layout are timed by the Studio).")
    m = parse_or_422(json.loads((projects.folder(pid) / "versions" / f"v{p['current']}.json").read_text()).get("script") or p["script"]); s = m.slides[int(sid[1:]) - 1]
    return {"say": s.say, "parts": compose.timed_parts(sl[sid]["html"], s.say), "locked": bool(sl[sid].get("locked"))}


class TimingIn(BaseModel):
    changes: dict[int, dict]


@app.put("/api/projects/{pid}/slides/{sid}/timing")
def put_slide_timing(pid: str, sid: str, body: TimingIn):
    """Move things on a slide to another word. Free: the design stays as it is."""
    p = projects.get(pid); sl = projects.slides(pid) if p else {}
    if sid not in sl: raise HTTPException(404)
    if script_changed(p): raise HTTPException(409, "The script has changes that aren't in the slides yet. Update the slides first.")
    s = parse_or_422(p["script"]).slides[int(sid[1:]) - 1]
    try: new = compose.retime(sl[sid]["html"], s.say, body.changes)
    except (ValueError, KeyError) as e: raise HTTPException(422, str(e))
    return {"version": edited_slides(pid, {**sl, sid: {**sl[sid], "html": new}}, f"Timing changed by hand: {s.title}")}


@app.put("/api/projects/{pid}/slides/{sid}/lock")
def lock_slide(pid: str, sid: str, body: dict):
    """Keep a slide exactly as it is whatever else is redesigned (or let it go again). Kept with the current version's slides."""
    p = projects.get(pid); sl = projects.slides(pid) if p else {}
    if sid not in sl: raise HTTPException(404)
    f = projects.folder(pid) / "versions" / f"v{p['current']}.json"; data = json.loads(f.read_text())
    if body.get("locked"): data["slides"][sid]["locked"] = True
    else: data["slides"][sid].pop("locked", None)
    tmp = f.with_suffix(".tmp"); tmp.write_text(json.dumps(data)); tmp.replace(f)
    return {"locked": bool(body.get("locked"))}


@app.get("/api/projects/{pid}/watch")
def watch_project(pid: str):
    """Watch the current slides as a viewer would: still screens, empty space, small type, unreadable pictures. Measured, so it is free."""
    p = projects.get(pid)
    if not p or not p["versions"]: raise HTTPException(404, "Design the slides first.")
    v = json.loads((projects.folder(pid) / "versions" / f"v{p['current']}.json").read_text())
    with check_lock: r = watch.watch(compose.refresh_media(projects.version_html(pid, p["current"])), parse_or_422(v.get("script") or p["script"]))
    return {"issues": [i.to_dict() for i in r["issues"]], "still": r["still"], "seconds": r["seconds"], "slides": sorted({i.slide for i in r["issues"]}, key=lambda x: int(x[1:]))}


@app.post("/api/projects/{pid}/improve")
def improve_project(pid: str):
    """Watch the slides, and have Claude improve what a viewer would notice. Saved as a new version."""
    p = projects.get(pid)
    if not p or not p["versions"]: raise HTTPException(404, "Design the slides first.")
    if p["versions"][-1].get("mode") == "basic": raise HTTPException(400, "The quick layout can't be improved this way. Press 'Design with Claude' first.")
    if not config.api_key_status()["set"]: raise HTTPException(400, "Add your Anthropic API key in Settings first.")
    if script_changed(p): raise HTTPException(409, "The script has changes that aren't in the slides yet. Update the slides first.")
    return {"job": start_design(pid, mode="improve", note="Improved after watching it")}


def script_changed(p):
    """Does the saved script ask for something the current slides don't have yet?"""
    v = json.loads((projects.folder(p["id"]) / "versions" / f"v{p['current']}.json").read_text()).get("script")
    return bool(v) and bool(align_slides(v, p["script"])[1])


def align_slides(old_text, new_text):
    """Match the slides of an edited script to the ones before it by content. Returns (remap, changed): `remap` maps a new slide id to the
    old id whose design can be reused (unchanged slides, and edited ones, which start from their old design), and `changed` lists the new
    ids that need designing. Adding or removing a slide in the middle therefore doesn't redesign the slides after it."""
    import difflib
    old, new = script.parse(old_text), script.parse(new_text)
    key = script.design_key
    remap, changed = {}, []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [key(x) for x in old.slides], [key(x) for x in new.slides], autojunk=False).get_opcodes():
        if op == "equal":
            for k in range(j2 - j1): remap[f"s{j1 + k + 1}"] = f"s{i1 + k + 1}"
        elif op in ("replace", "insert"):
            for k in range(j2 - j1):
                changed.append(f"s{j1 + k + 1}")
                if op == "replace" and k < i2 - i1: remap[f"s{j1 + k + 1}"] = f"s{i1 + k + 1}"
    if old.intro != new.intro or old.title != new.title or old.subtitle != new.subtitle: changed.insert(0, "s0")
    return remap, changed


def changed_slides(old_text, new_text):
    """Slide ids whose script changed (or are new), so only those are redesigned after an edit."""
    return [i for i in align_slides(old_text, new_text)[1] if i != "s0"]


def redesigned_by(old_text, new_text, requests):
    """The slides a script edit and visual requests redesign when applied; None means all of them."""
    if any(not r.get("slides") for r in requests): return None
    return sorted({*changed_slides(old_text, new_text), *(i for r in requests for i in r["slides"] if i != "s0")}, key=lambda x: int(x[1:]))


def edit_note(old_text, new_text, ids, remap=None):
    """What to tell the designer when a script was edited: which slides, and what the narration used to say."""
    if not ids: return ""
    old, new = script.parse(old_text), script.parse(new_text)
    remap = remap if remap is not None else {f"s{i + 1}": f"s{i + 1}" for i in range(min(len(old.slides), len(new.slides)))}
    lines = [f"The script was edited, so update the design of {', '.join(ids)} to match the new narration and on-screen text. "
             "Keep the same look and feel. Keep everything the author's on-screen description still asks for, even if the narration "
             "no longer says it aloud (it can appear with the nearest sentence). Remove only what the edit removed."]
    for sid in ids:
        o = remap.get(sid)
        if o and int(o[1:]) <= len(old.slides): lines.append(f"The previous narration of {sid}:\n" + "\n".join(f"  {k}: {t}" for k, t in enumerate(old.slides[int(o[1:]) - 1].say)))
        else: lines.append(f"{sid} is a new slide: design it to match the other slides.")
    return "\n".join(lines)


def remap_design(design_, old, new):
    """A slide's saved design, moved from slide id `old` to `new`: its CSS selectors (#s3 ...) and the ids it declares and refers to
    (id="s3-glow", url(#s3-glow)) follow it. Class names that merely start with the old id (class="s3-card") are left alone: the CSS
    that styles them still uses them, scoped under the new id."""
    if old == new: return dict(design_)
    ref = re.compile(rf"(#{re.escape(old)})(?!\d)")
    decl = re.compile(rf"(\b(?:id|for|aria-labelledby|aria-describedby)\s*=\s*[\"']){re.escape(old)}(?!\d)")
    def fix(text): return decl.sub(lambda m: m.group(1) + new, ref.sub("#" + new, text))
    return {k: (fix(v) if isinstance(v, str) and k in ("html", "css") else v) for k, v in design_.items()}


@app.put("/api/projects/{pid}/script")
def update_script(pid: str, body: ScriptIn):
    """Save an edited script and bring the slides up to date, redesigning only the scenes that changed."""
    p = projects.get(pid)
    if not p: raise HTTPException(404)
    parse_or_422(body.script, body.title, body.subtitle)
    if body.script == p["script"]: return {"job": None, "changed": []}
    old = p["script"]
    remap, ids = align_slides(old, body.script) if p["versions"] else ({}, [])
    ids = [i for i in ids if i != "s0"]
    refuse_locked(pid, [remap.get(i, "") for i in ids], script.parse(old))
    projects.set_script(pid, body.script)
    if not p["versions"]: return {"job": None, "changed": []}
    if ids and not config.api_key_status()["set"] and p["versions"][-1].get("mode") != "basic":
        raise HTTPException(400, "Add your Anthropic API key in Settings to redesign the changed slides.")
    last_mode = p["versions"][-1].get("mode", "design")
    if last_mode == "basic":
        return {"job": start_design(pid, mode="basic", note="Script edited"), "changed": ids}
    if not ids:                                                            # only the title, a Hold: or the order changed: no slide needs redesigning
        return {"job": start_design(pid, mode="reassemble", remap=remap, note="Script edited (no slide redesigned)"), "changed": []}
    return {"job": start_design(pid, only=ids or None, feedback=edit_note(old, body.script, ids, remap), remap=remap,
                                note=f"Script edited ({len(ids)} slide{'s' if len(ids) != 1 else ''} redesigned)"), "changed": ids}


class TonesIn(BaseModel):
    script: str
    start: bool = True                  # write the tones not written yet
    tone: str = ""                      # with `force`: write this one again ("Rewrite again")
    force: bool = False


@app.post("/api/projects/{pid}/tones")
def tone_versions(pid: str, body: TonesIn):
    """The script in each writing tone: which are ready, which are being written; starts writing the missing ones."""
    p = projects.get(pid)
    if not p: raise HTTPException(404)
    if body.tone and body.tone not in config.TONES: raise HTTPException(400, "There's no such tone.")
    try: m = script.parse(body.script)
    except script.ScriptError: m = None
    if not m or not m.slides: return {**tones.status(pid, ""), "usable": False}
    if (body.start or body.force) and config.api_key_status()["set"]:
        return {**tones.prepare(pid, body.script, p.get("tone") or config.writing_tone(), only=body.tone or None, force=body.force), "usable": True}
    return {**tones.status(pid, body.script), "usable": True}


class TonePickIn(BaseModel):
    script: str
    tone: str


@app.post("/api/projects/{pid}/tones/pick")
def pick_tone(pid: str, body: TonePickIn):
    """Switch the module to a tone: its version of the script (to put in the editor), and the module's tone set to it."""
    if not projects.get(pid): raise HTTPException(404)
    d = tones.family(pid, body.script)
    text = tones.script_for(d, body.tone) if d and body.tone in config.TONES else None
    if text is None: raise HTTPException(409, "That tone isn't ready yet.")
    projects.set_tone(pid, body.tone)
    projects.save_draft(pid, text)
    return {"script": text, "tone": body.tone}


class AddSlideIn(BaseModel):
    request: str
    after: str = ""                     # "s0" = right after the title slide, "s3" = after that slide, "" = where the request says


@app.post("/api/projects/{pid}/add-slide")
def add_slide(pid: str, body: AddSlideIn):
    """Write a new slide (or a few) into the script at a place the author picks, then design only the new slide(s).
    Claude writes the narration in the module's tone; no other slide changes."""
    p = projects.get(pid)
    if not p: raise HTTPException(404)
    if not config.api_key_status()["set"]: raise HTTPException(400, "Adding a slide needs an Anthropic API key. Add one in Settings.")
    ask = re.sub(r"\s+", " ", body.request).strip()
    if not ask: raise HTTPException(400, "Say what the new slide should be about.")
    old = p["script"]; m = parse_or_422(old)
    if any(script.SCENE.match(l.strip()) for l in old.splitlines()):
        raise HTTPException(400, "This script uses the Scene format. Ask the assistant to add the slide, or convert the script first.")
    after = body.after.strip()
    if after and not (re.fullmatch(r"s\d+", after) and int(after[1:]) <= len(m.slides)): raise HTTPException(400, "There's no such slide to add after.")
    if after == "s0": where = "right after the title slide (an insert_after edit on s0)"
    elif after: where = f"right after {after} (“{m.slides[int(after[1:]) - 1].title}”), as an insert_after edit on {after}"
    else: where = ("where the person says in their request (their slide numbers follow the slide list, where the title slide is slide 1); "
                   "if they don't say, where it fits best in the story")
    msg = (f"Add a new slide {where}.\nWhat it should be about: {ask}\n\nUse an insert_after edit. Write its narration in this module's tone and "
           "about as long as the slides around it, with an on-screen line like theirs, and let it flow from the slide before it into the one after. "
           "If the request clearly asks for more than one slide, add them all at that place. Do not change any other slide, the title or the order.")
    try: res = chat.turn([{"role": "user", "content": msg}], old, bool(p["versions"]), {}, module={"name": p["name"], "tone": p.get("tone")},
                         library=media.catalog_text())
    except ai.AIError as e: raise HTTPException(502, str(e))
    new = res.get("script")
    if not new: raise HTTPException(422, res.get("reply") or "Claude didn't add a slide. Try saying a little more about it.")
    rows = chat.diff(old, new)
    added = [r for r in rows if r["kind"] == "added" and r["slide"] != "s0"]
    if not added or any(r["kind"] in ("changed", "removed") or r["slide"] == "s0" for r in rows):
        raise HTTPException(422, "Claude's version changed other slides too, so nothing was saved. Try again, or ask the assistant.")
    out = update_script(pid, ScriptIn(script=new))
    return {**out, "script": new, "added": added, "reply": res.get("reply", ""), "cost": res.get("cost", 0)}


class ApplyIn(BaseModel):
    script: str | None = None
    requests: list[dict] = []


@app.post("/api/projects/{pid}/apply")
def apply_changes(pid: str, body: ApplyIn):
    """Bring the slides up to date with a script edit and any visual requests together, in one design run that touches only what changed."""
    p = projects.get(pid)
    if not p or not p["versions"]: raise HTTPException(404, "Design the slides first.")
    text = body.script if body.script is not None else p["script"]
    m = parse_or_422(text)
    reqs = [{"slides": [x for x in r.get("slides", []) if re.fullmatch(r"s\d+", str(x)) and int(x[1:]) <= len(m.slides)], "request": str(r.get("request", "")).strip()}
            for r in body.requests if str(r.get("request", "")).strip()]
    last_mode = p["versions"][-1].get("mode", "design")
    if reqs and last_mode == "basic": raise HTTPException(400, "Visual changes need the Claude design. Press 'Design with Claude' first.")
    if not config.api_key_status()["set"] and (reqs or last_mode != "basic"): raise HTTPException(400, "Add your Anthropic API key in Settings first.")
    old = p["script"]
    remap, ids = align_slides(old, text) if text != old else ({f"s{i + 1}": f"s{i + 1}" for i in range(len(m.slides))}, [])
    ids = [i for i in ids if i != "s0"]
    refuse_locked(pid, [remap.get(i, "") for i in {*ids, *(x for r in reqs for x in r["slides"])}], script.parse(old))          # before anything is saved
    if text != old: projects.set_script(pid, text)
    if last_mode == "basic" and not reqs:
        return {"job": start_design(pid, mode="basic", note="Script edited"), "changed": ids} if text != old else {"job": None, "changed": []}
    if not reqs and not ids and text != old:                              # nothing a slide shows changed (a Hold:, the title, the order)
        return {"job": start_design(pid, mode="reassemble", remap=remap, note="Assistant: timing or order only"), "changed": []}
    scoped = sorted({i for r in reqs for i in r["slides"]}, key=lambda x: int(x[1:]))
    whole = any(not r["slides"] for r in reqs)
    only = None if whole else sorted(set(ids) | set(scoped), key=lambda x: int(x[1:]))
    if not whole and not only: return {"job": None, "changed": []}
    feedback = "\n".join(x for x in [edit_note(old, text, ids, remap) if ids else "",
        ("Visual changes the author asked for:\n" + "\n".join(f"- {('slides ' + ', '.join(r['slides'])) if r['slides'] else 'the whole module'}: {r['request']}" for r in reqs)) if reqs else ""] if x)
    for r in reqs: projects.add_feedback(pid, r["request"], r["slides"] or "all")
    parts = ([f"script edited ({len(ids)} slide{'s' if len(ids) != 1 else ''})"] if ids else []) + ([f"{len(reqs)} visual change{'s' if len(reqs) != 1 else ''}"] if reqs else [])
    return {"job": start_design(pid, only=only, feedback=feedback, remap=remap, note="Assistant: " + " and ".join(parts),
                                check="\n".join(f"{', '.join(x.get('slides') or []) or 'all slides'}: {x['request']}" for x in reqs) or None), "changed": ids}


@app.post("/api/projects/{pid}/design")
def design_project(pid: str, body: GenerateIn):
    """Design a module's slides for the first time (with Claude, or as the quick layout), or upgrade a quick layout to Claude's design."""
    p = projects.get(pid)
    if not p: raise HTTPException(404)
    parse_or_422(body.script, body.title, body.subtitle)
    if body.mode == "design" and not config.api_key_status()["set"]:
        raise HTTPException(400, "Designing slides needs an Anthropic API key. Add one in Settings, or choose the quick layout.")
    projects.set_script(pid, body.script)
    note = ("First design" if body.mode == "design" else "Quick layout") if not p["versions"] else "Designed with Claude"
    return {"job": start_design(pid, note=note, mode=body.mode), "changed": []}


class RestoreIn(BaseModel):
    version: int


@app.post("/api/projects/{pid}/restore")
def restore(pid: str, body: RestoreIn):
    try: projects.restore(pid, body.version)
    except ValueError as e: raise HTTPException(400, str(e))
    return project_view(pid)


class LabelIn(BaseModel):
    label: str = ""


@app.patch("/api/projects/{pid}/versions/{n}")
def label_version(pid: str, n: int, body: LabelIn):
    """Name a version ("Sent to legal"); an empty name clears it."""
    if not projects.get(pid): raise HTTPException(404, "That module wasn't found.")
    try: p = projects.set_label(pid, n, body.label)
    except ValueError as e: raise HTTPException(400, str(e))
    return {"n": n, "label": next(v for v in p["versions"] if v["n"] == n).get("label", "")}


def _diff_rows(old_lines, new_lines, context=2):
    """A readable line diff: lines only in the old text ("del"), only in the new ("add"), and a little context around them."""
    import difflib
    rows = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False).get_opcodes():
        if op == "equal":
            keep = old_lines[i1:i2]
            if len(keep) > 2 * context + 2:
                rows += [{"op": "same", "text": t} for t in keep[:context]] + [{"op": "gap", "n": len(keep) - 2 * context}] + [{"op": "same", "text": t} for t in keep[-context:]]
            else: rows += [{"op": "same", "text": t} for t in keep]
        else:
            rows += [{"op": "del", "text": t} for t in old_lines[i1:i2]] + [{"op": "add", "text": t} for t in new_lines[j1:j2]]
    return rows


def _slide_state(pid, a):
    """How the slides of version `a` relate to the current version's: each is the same, changed or gone since, and which can be taken back."""
    p = projects.get(pid)
    cur_text = projects.version_script(pid, p["current"]) or p["script"]
    a_text = projects.version_script(pid, a)
    if a_text is None: raise HTTPException(404, "That version doesn't exist.")
    old, new = script.parse(cur_text), script.parse(a_text)
    remap, changed = align_slides(cur_text, a_text)                       # version a's slide id -> the current one it matches
    reason = ""
    try: chat.slide_blocks(a_text); chat.slide_blocks(cur_text)
    except ValueError as e: reason = str(e)
    if not reason and not (projects.slides(pid, a) and projects.slides(pid, p["current"])): reason = "A quick layout has no separate slide designs to take back. Restore the whole version instead."
    rows = [{"id": "s0", "title": "Title slide", "status": "changed" if "s0" in changed else "same", "now": "s0"}]
    for i, sl in enumerate(new.slides, 1):
        sid = f"s{i}"
        rows.append({"id": sid, "title": sl.title, "status": "removed" if sid not in remap else "changed" if sid in changed else "same", "now": remap.get(sid)})
    mapped = set(remap.values())
    added = [{"id": f"s{i}", "title": sl.title} for i, sl in enumerate(old.slides, 1) if f"s{i}" not in mapped]
    return {"p": p, "cur_text": cur_text, "a_text": a_text, "remap": remap, "changed": changed, "rows": rows, "added": added, "reason": reason}


@app.get("/api/projects/{pid}/compare")
def compare_version(pid: str, a: int):
    """What differs between an earlier version and the current one: the script line by line, and slide by slide."""
    if not projects.get(pid): raise HTTPException(404, "That module wasn't found.")
    st = _slide_state(pid, a)
    return {"a": a, "b": st["p"]["current"], "script": _diff_rows(st["a_text"].splitlines(), st["cur_text"].splitlines()),
            "slides": [{**r, "restorable": not st["reason"] and r["status"] != "same"} for r in st["rows"]], "added": st["added"], "reason": st["reason"],
            "has_draft": st["p"].get("draft") is not None}


class RestoreSlideIn(BaseModel):
    version: int
    slide: str


@app.post("/api/projects/{pid}/restore-slide")
def restore_slide(pid: str, body: RestoreSlideIn):
    """Take one slide (its words and its design) back from an earlier version, as a new version. No Claude call: the slide's saved
    design comes back as it was, and the checker looks over the result."""
    if not projects.get(pid): raise HTTPException(404, "That module wasn't found.")
    st = _slide_state(pid, body.version); p = st["p"]
    if st["reason"]: raise HTTPException(400, st["reason"])
    if p.get("draft") is not None: raise HTTPException(409, "You have script changes that aren't in the slides yet. Update the slides (or undo those changes) first.")
    row = next((r for r in st["rows"] if r["id"] == body.slide), None)
    if row is None: raise HTTPException(400, "That slide isn't in that version.")
    if row["status"] == "same": raise HTTPException(400, "That slide is already the same in the current version.")
    head, blocks = chat.slide_blocks(st["a_text"])
    if body.slide == "s0": edits = [{"slide": "s0", "op": "header", "text": head}]
    elif row["status"] == "changed": edits = [{"slide": row["now"], "op": "replace", "text": blocks[int(body.slide[1:]) - 1]}]
    else:
        n = int(body.slide[1:])
        after = next((st["remap"][f"s{k}"] for k in range(n - 1, 0, -1) if f"s{k}" in st["remap"]), "s0")        # after the slide that came before it
        edits = [{"slide": after, "op": "insert_after", "text": blocks[n - 1]}]
    try: new_text = chat.apply_edits(st["cur_text"], edits); m = script.parse(new_text)
    except (ValueError, script.ScriptError) as e: raise HTTPException(400, f"That slide couldn't be put back: {e}")
    cur_slides, old_slides = projects.slides(pid), projects.slides(pid, body.version)
    remap, changed = align_slides(st["cur_text"], new_text)               # the new script's slide id -> the current one it was
    slides = {nid: remap_design(cur_slides[oid], oid, nid) for nid, oid in remap.items() if oid in cur_slides and nid not in changed}
    for nid in [c for c in changed if c != "s0"]:                         # the slide that came back brings its own design
        if body.slide not in old_slides: raise HTTPException(400, "That slide's design wasn't saved.")
        slides[nid] = remap_design(old_slides[body.slide], body.slide, nid)
    with design_lock:
        page, issues, _ = design._check(m, config.brand(), slides, config.glossary()["banned"], config.motion(), new_text, config.glossary())
        if not page: raise HTTPException(400, "The slides didn't assemble: " + "; ".join(i.message for i in issues[:3]))
        projects.save_version(pid, page, slides, f"Restored “{row['title']}” from version {body.version}", issues=issues, script_text=new_text, mode="design")
    return project_view(pid)


@app.post("/api/projects/{pid}/to-video")
def to_video(pid: str):
    p = projects.get(pid)
    if not p or not p["versions"]: raise HTTPException(404, "Design the slides first.")
    page = compose.refresh_media((projects.folder(pid) / "module.html").read_text(encoding="utf-8")).encode("utf-8")
    u = register_upload(f"{p['name']}.html", page)
    (uploads_dir() / u["upload_id"] / "project.txt").write_text(pid)          # a video made from it knows its module (for its package)
    return u | {"project": pid}


@app.get("/api/settings/glossary")
def get_glossary(): return config.glossary()


@app.put("/api/settings/glossary")
def put_glossary(changes: dict): return config.set_glossary(changes)


# ---------------------------------------------------------------- main

def free_port(start=8765):
    for port in range(start, start + 50):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)): return port
    raise SystemExit("No free port found between 8765 and 8815.")


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if auth.enabled():
        made = auth.bootstrap()
        sealed = config.seal_all()
        if sealed: print(f"  API keys in {sealed} settings file(s) are now stored encrypted.", flush=True)
        print(f"  Sign-in is on. {'First admin created: ' + made + ' (must choose a new password at first sign-in).' if made else ''}", flush=True)
    else:                                                          # (hosted: each library is a person's own, so there is none to add to at the start)
        for name, n in media.load_packs().items(): print(f"  {name}: {n} pictures added to the media library")
    load_jobs()
    for lane in queues: threading.Thread(target=worker, args=(lane,), daemon=True).start()
    threading.Thread(target=warm_up, daemon=True).start()
    # On this computer: 127.0.0.1 on the first free port from 8765. In a container (Coolify), HOST=0.0.0.0 and PORT come from the
    # environment, and that port is used as given.
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ["PORT"]) if os.environ.get("PORT", "").isdigit() else free_port()
    url = f"http://{'127.0.0.1' if host in ('0.0.0.0', '::') else host}:{port}"
    print(f"\n  html2mp4 Studio is running at {url}\n  Videos are saved to {OUTPUT}\n  Keep this window open while you work. Press Ctrl+C to quit.\n", flush=True)
    if not os.environ.get("HTML2MP4_NO_BROWSER"):
        threading.Timer(1.2, webbrowser.open, [url]).start()
    from html2mp4.basepath import BasePath
    served = BasePath(app, BASE_PATH) if BASE_PATH else app               # under a path such as /studio (HTML2MP4_BASE_PATH)
    uvicorn.run(served, host=host, port=port, log_level="warning", proxy_headers=True, forwarded_allow_ips="*")


if __name__ == "__main__":
    main()
