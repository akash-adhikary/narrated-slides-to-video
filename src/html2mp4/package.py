"""A video package: one folder per video, with everything needed to watch it, share it and make it again.

    <Title>/
      <Title>.mp4              the video
      <Title>.srt / .vtt       captions
      <Title>.html             the playable module (any browser; images included)
      <Title>.h2m.json         the module file: script, designed slides, every version (when it came from the Write page)
      script.txt               the script, in the script language
      video.json               how it was made: voice, music and level, quality, pacing, Studio version, date
      narration/               each sentence's voice clip and its word timings, named as the Studio's voice cache names them
      music/                   your own music track, when one was used
      README.txt               what each file is, and how to open it again

Opening a package (the folder, or a .zip of it) brings back the module, puts its voice clips back in the voice cache, and returns the
settings, so the same video can be made again on any computer without calling a voice service."""
import io, json, pathlib, re, shutil, time, zipfile

from html2mp4 import __version__, cli, compose

FORMAT = "html2mp4.video-package"

README = """{title}
{line}

Made with Narrated Slides Studio on {date}.

{rows}
To make it again, or to try another voice or music: in the Studio, Create video > Open a package, and choose this folder
(or a .zip of it). The module, its voice and its settings come back.
"""


def stem_of(mp4): return pathlib.Path(mp4).stem


def voice_label(v):
    """'gg:Zephyr' -> 'the Zephyr voice (Google)'; a voice on this computer by its own name."""
    from html2mp4 import cloudvoice
    base = cli.split_voice(v)[0]
    if cloudvoice.online(base): return f"the {base.split(':', 1)[1].capitalize()} voice ({cloudvoice.NAMES[cloudvoice.engine(base)]})" if not base.startswith("el:") else f"an ElevenLabs voice ({base[3:]})"
    return f"the {cli.VOICES.get(base, (base,))[0]} voice (on this computer)"


def write(folder, job, res, project=None, module_doc=None):
    """Fill the package folder around a finished video. `res` is what cli.convert returned; `module_doc` the module file text."""
    folder = pathlib.Path(folder); stem = stem_of(res["mp4"])
    src = pathlib.Path(job["html_path"])
    page = src.read_text(encoding="utf-8", errors="replace")
    (folder / f"{stem}.html").write_text(page, encoding="utf-8")
    if module_doc: (folder / f"{stem}.h2m.json").write_text(module_doc, encoding="utf-8")
    data = compose.read_project(page) or {}
    if data.get("script"): (folder / "script.txt").write_text(data["script"], encoding="utf-8")
    nar = folder / "narration"; nar.mkdir(exist_ok=True)
    clips = []
    for c in res.get("narration", []):
        c = pathlib.Path(c)
        for f in (c, c.with_suffix(".json")):
            if f.exists(): shutil.copy2(f, nar / f.name)
        if c.exists(): clips.append(c.name)
    music = None
    if str(job.get("music", "")).startswith("upload:") and pathlib.Path(job.get("music_arg", "")).exists():
        (folder / "music").mkdir(exist_ok=True); m = pathlib.Path(job["music_arg"]); shutil.copy2(m, folder / "music" / m.name); music = m.name
    how = {"format": FORMAT, "version": 1, "studio": __version__, "made": time.strftime("%Y-%m-%d %H:%M"),
           "title": res.get("title") or job.get("title"), "duration": round(res.get("duration", 0), 2),
           "voice": job.get("voice_requested") or job["voice"], "voice_used": res.get("voice", job["voice"]),
           "voice_note": res.get("voice_note", ""), "speed": job["speed"], "music": job["music"], "music_file": music,
           "music_volume": job.get("music_volume", "balanced"), "quality": job.get("quality", "1440p"), "burn": bool(job.get("burn")),
           "pacing_hold": job.get("hold"), "project": project, "narration": clips, "cast": job.get("cast") or {}}
    (folder / "video.json").write_text(json.dumps(how, indent=1), encoding="utf-8")
    d = int(how["duration"])
    rows = [(f"{stem}.mp4", f"the video ({d // 60}:{d % 60:02d})"), (f"{stem}.srt / .vtt", "captions, for your learning platform or video player"),
            (f"{stem}.html", "the playable module: open it in any browser (step through the slides, captions, full screen)")]
    if module_doc: rows.append((f"{stem}.h2m.json", "open it in the Studio (Write > Open a module file): script, slides and every version"))
    if data.get("script"): rows.append(("script.txt", "the script, in the script language"))
    rows += [("video.json", f"how this video was made: {voice_label(how['voice_used'])}, {how['music'] if not music else 'your music'} at {how['music_volume']} level, {how['quality']}"),
             ("narration/", "each sentence's voice clip, so the video can be made again without a voice service")]
    if music: rows.append(("music/", f"your music track ({music})"))
    w = max(len(a) for a, _ in rows) + 3
    (folder / "README.txt").write_text(README.format(title=how["title"], line="=" * len(how["title"]), date=time.strftime("%d %B %Y"),
        rows="".join(f"  {a.ljust(w)}{b}\n" for a, b in rows)), encoding="utf-8")
    return folder


def zip_bytes(folder):
    """The package as a .zip, to send to someone."""
    buf = io.BytesIO(); folder = pathlib.Path(folder)
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file(): z.write(f, f"{folder.name}/{f.relative_to(folder)}")
    return buf.getvalue()


class PackageError(ValueError):
    """Not a video package, or one that can't be opened. The message is for the person who chose it."""


def read(files):
    """`files`: {relative path: bytes} (a chosen folder, or a .zip's contents). Returns the parts: {how, page, module_doc, narration:
    {name: bytes}, music: (name, bytes) or None}."""
    if len(files) == 1 and next(iter(files)).lower().endswith(".zip"):
        try:
            with zipfile.ZipFile(io.BytesIO(next(iter(files.values())))) as z:
                files = {n: z.read(n) for n in z.namelist() if not n.endswith("/") and not n.startswith("__MACOSX")}
        except zipfile.BadZipFile: raise PackageError("That .zip couldn't be opened.")
    by_name = {pathlib.PurePosixPath(k.replace("\\", "/")): v for k, v in files.items()}
    how_path = next((p for p in by_name if p.name == "video.json"), None)
    if how_path is None: raise PackageError("This isn't a video package: there's no video.json in it. Choose the whole folder of one video.")
    try: how = json.loads(by_name[how_path])
    except ValueError: raise PackageError("This package's video.json can't be read.")
    if how.get("format") != FORMAT: raise PackageError("This isn't a video package made by the Studio.")
    root = how_path.parent
    inside = {p.relative_to(root): v for p, v in by_name.items() if root in p.parents or p.parent == root}
    module = next((v for p, v in inside.items() if p.name.endswith(".h2m.json") and len(p.parts) == 1), None)
    page = next((v for p, v in inside.items() if p.suffix.lower() in (".html", ".htm") and len(p.parts) == 1), None)
    if page is None: raise PackageError("This package has no module page (.html) in it.")
    narration = {p.name: v for p, v in inside.items() if p.parts[0] == "narration" and len(p.parts) == 2 and re.fullmatch(r"[\w.@~\-]+", p.name)}
    music = next(((p.name, v) for p, v in inside.items() if p.parts[0] == "music" and len(p.parts) == 2), None)
    return {"how": how, "page": page.decode("utf-8", "replace"), "module_doc": module.decode("utf-8", "replace") if module else None,
            "narration": narration, "music": music}


def restore_narration(narration):
    """Put a package's voice clips back in the voice cache (never overwriting one already there). Returns how many were added."""
    cache = cli.CACHE / "tts"; cache.mkdir(parents=True, exist_ok=True); n = 0
    for name, data in narration.items():
        f = cache / name
        if not f.exists(): f.write_bytes(data); n += f.suffix == ".wav"
    return n
