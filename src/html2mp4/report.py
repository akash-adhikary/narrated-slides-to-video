"""Report a problem: one file with what is needed to find out what went wrong in a module (the conversation with the assistant, the script and its
versions, recent errors), for the person to read first and then send to whoever looks after the Studio. It is only made and saved on this
computer: nothing is sent anywhere. Keys and the person's user name are taken out."""
import io, json, os, pathlib, platform, re, threading, time, traceback, zipfile

from html2mp4 import __version__, cli, config, projects, workspace

KEEP_ERRORS = 300
_lock = threading.Lock()
KEY_SHAPES = re.compile(r"\b(sk-ant-[\w-]{10,}|sk_[A-Za-z0-9]{20,}|gsk_[\w-]{16,}|AIza[\w-]{20,}|AQ\.[\w-]{20,}|Bearer\s+[\w.-]{16,})")
DATA_URI = re.compile(r"data:([\w/+.-]+);base64,[A-Za-z0-9+/=]{60,}")


def errors_file(): return cli.CACHE / "studio" / "errors.jsonl"


def note_error(where, message, project=None, exc=None):
    """Remember something that went wrong (the last few hundred, on this computer only). Never raises: noting a problem must not cause one."""
    try:
        row = {"at": time.time(), "where": where, "message": str(message)[:2000], **({"project": project} if project else {})}
        if (owner := workspace.owner()): row["owner"] = owner       # the hosted Studio: whose error it is
        if exc is not None: row["trace"] = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))[-6000:]
        with _lock:
            f = errors_file(); f.parent.mkdir(parents=True, exist_ok=True)
            lines = f.read_text(encoding="utf-8").splitlines() if f.exists() else []
            f.write_text("\n".join([*lines, json.dumps(row, ensure_ascii=False)][-KEEP_ERRORS:]) + "\n", encoding="utf-8")
    except Exception: pass                                                   # noqa: BLE001


def errors(project=None, days=14):
    """Recent problems: this module's, and those that belong to no module. In the hosted Studio only the person's own: the file is shared."""
    try: rows = [json.loads(x) for x in errors_file().read_text(encoding="utf-8").splitlines() if x.strip()]
    except (FileNotFoundError, ValueError): return []
    return [r for r in rows if r["at"] > time.time() - days * 86400 and (not r.get("project") or r["project"] == project)
            and (workspace.current() is None or r.get("owner") == workspace.owner())]


def clean(text):
    """Text with keys, embedded pictures and the person's user name taken out."""
    text = str(text)
    for v in [*(x for k, v in config.load().items() if "key" in k for x in (v if isinstance(v, list) else [v])), *(v for k, v in os.environ.items() if k.endswith(("_KEY", "_TOKEN")))]:
        if isinstance(v, str) and len(v) >= 12: text = text.replace(v, "[key removed]")
    text = KEY_SHAPES.sub("[key removed]", text)
    text = DATA_URI.sub(lambda m: f"[{m.group(1)}, {len(m.group(0)) * 3 // 4 // 1024} KB, left out]", text)
    home = str(pathlib.Path.home())
    if len(home) > 3: text = text.replace(home, "~")
    user = pathlib.Path.home().name
    return re.sub(rf"(/Users/|/home/|\\Users\\){re.escape(user)}\b", r"\1[user]", text) if user else text


def _when(t): return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) if t else "time not recorded"


def _setup():
    """How the Studio is set up: which services have a key (never the key), and the choices that change how things come out."""
    has = {n: bool(f()) for n, f in (("Anthropic", config.api_key), ("ElevenLabs", config.elevenlabs_key), ("Groq", config.groq_key), ("Google", config.google_key))}
    return [f"Studio {__version__}, Python {platform.python_version()}, {platform.system()} {platform.release()} ({platform.machine()})",
            "Keys saved: " + (", ".join(k for k, v in has.items() if v) or "none"), f"Narrator voice: {config.narrator_voice()}",
            f"Design model: {config.DESIGN_MODEL}; motion: {config.motion()}; extra hold: {config.hold_seconds()} s"]


def _talk(pid):
    """The whole conversation: what was said before turns were logged (no times then), then every logged turn."""
    log = projects.chat_history(pid); said = {t.get("said") for t in log}; rows = []
    old = projects.chat_load(pid)
    for k, i in enumerate(old):
        if i.get("role") == "user" and (i.get("said") or i.get("text")) in said: break                 # from here on the log has it, with times
        if i.get("text"): rows.append(f"**{'Person' if i.get('role') == 'user' else 'Assistant'}** (time not recorded)\n\n{i['text']}\n")
    for t in log:
        rows.append(f"**Person** ({_when(t.get('at'))})\n\n{t.get('said', '')}\n")
        if t.get("error"): rows.append(f"**The assistant failed**: {t['error']}\n"); continue
        did = [*(f"- {x}" for x in t.get("summary") or []), *(f"- asked the designer ({', '.join(v.get('slides') or [])}): {v.get('request', '')}" for v in t.get("visual_requests") or [])]
        rows.append(f"**Assistant** (after {t.get('seconds', 0):.0f} s, ${t.get('cost', 0):.3f})\n\n{t.get('reply', '')}\n" + ("\nWhat it changed:\n" + "\n".join(did) + "\n" if did else "\nIt changed nothing.\n"))
    return rows


def build(pid=None, note="", browser=None, chat=True, script=True, slides=False):
    """{file name: text} for the report. `report.md` is the part to read; the rest is the same in full, for whoever looks into it."""
    p = projects.get(pid) if pid else None; browser = browser or {}; files = {}
    errs = errors(pid) if p else errors()
    md = ["# Problem report", f"Made {_when(time.time())}. Keys, embedded pictures and the user name were taken out.", "## What went wrong", note.strip() or "(nothing written)",
          "## Setup", "\n".join(f"- {x}" for x in [*_setup(), *([f"Browser: {browser['agent']}"] if browser.get("agent") else []), *([f"Page: {browser['page']}"] if browser.get("page") else [])])]
    if p:
        md += ["## Module", f"“{p['name']}”, showing version {p['current']} of {len(p['versions'])}."]
        if p["versions"]:
            md.append("\n".join(f"- v{v['n']} · {_when(v.get('at'))} · {v.get('note', '')}" + "".join(f"\n  - check: {i.get('slide', '')} {i.get('message', '')}" for i in (v.get("issues") or [])[:8] if v["n"] == p["current"]) for v in p["versions"]))
        if script:
            md += ["## Script", "```\n" + projects.working_script(p).strip() + "\n```"]
            for v in p["versions"]:
                try: d = json.loads((projects.folder(pid) / "versions" / f"v{v['n']}.json").read_text())
                except (FileNotFoundError, ValueError): continue
                files[f"scripts/v{v['n']}.txt"] = d.get("script") or ""
                if v["n"] == p["current"] and d.get("slides"): files[f"slides-v{v['n']}.json"] = json.dumps(d["slides"], indent=1, ensure_ascii=False)
        if chat:
            md += ["## Conversation with the assistant", "\n".join(_talk(pid)) or "(none)"]
            if projects.chat_history(pid): files["conversation.json"] = json.dumps(projects.chat_history(pid), indent=1, ensure_ascii=False)
    md += ["## Recent errors (last 14 days)", "\n".join(f"- {_when(e['at'])} · {e['where']}: {e['message']}" for e in errs[-40:]) or "(none)"]
    if browser.get("errors"): md += ["## Errors in the browser", "\n".join(f"- {str(e)[:500]}" for e in browser["errors"][-20:])]
    if errs: files["errors.json"] = json.dumps(errs, indent=1, ensure_ascii=False)
    files = {"report.md": "\n\n".join(md) + "\n", **files}
    files = {k: clean(v) for k, v in files.items()}
    if slides and p and p["versions"]:                                       # the finished slides, pictures and all: to open the module itself
        from html2mp4 import modulefile
        files["module.h2m.json"] = modulefile.dumps(modulefile.build(pid), "json")
    return files


def zipped(files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items(): z.writestr(name, text)
    return b.getvalue()
