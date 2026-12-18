"""Hear one script in every voice engine, sound only: no slides are designed and no frames are made, so the only cost is the voicing.

    python -m html2mp4.voicetrial script.txt -o out/                       what each step would voice and where it stops; nothing is sent
    python -m html2mp4.voicetrial script.txt -o out/ --run kokoro,groq     voice those steps, in that order
    python -m html2mp4.voicetrial script.txt -o out/ --run groq --plain    the same step with the script's direction taken out, to compare

A step is one engine and model, with a narrator and a voice for the characters from that same engine. A step never changes engine and never
uses a paid backup key: when its service has nothing left it stops and says so. What it sends is counted, and it stops at its own limit.
Clips go to the usual voice cache, so a step that stopped carries on where it was, and a video made later with that voice reuses them.
Each step leaves out/<step>/ laid out like a video's package (video.json, the narration as a page, narration/) with voice.wav and step.json;
out/listen.html plays the steps one after another.
In step.json a breath with negative seconds is silence taken out of a pause the voice held too long, not one added."""
import argparse, contextlib, html, json, pathlib, re, shutil, sys, time
from unittest import mock

import numpy as np
import soundfile as sf

from html2mp4 import cli, cloudvoice, compose, config, elevenlabs, googlevoice, groqvoice, script, usage

SPEED = 0.9                                 # the Studio's own narration speed
JESSICA, LIAM = "el:cgSgspJ2msm6clMCkdW9", "el:TX3LPaxmHKxFdv7VOQHJ"
# Weakest to strongest, as this Studio has them: step -> (narrator, the characters' voice, model, most requests, most characters).
# The narrator is each engine's default bright female voice and the character gets its lively male one, so the engines are compared like for like.
# "own": the voice the media library gives the character.
LADDER = {
    "kokoro":       ("af_heart",  "Male",                    None, 0, 0),
    "kokoro-puck":  ("af_heart",  "Puck",                    None, 0, 0),
    "groq":         ("gq:hannah", "gq:troy",                 None, 16, 1000),
    "groq-own":     ("gq:hannah", "own",                     None, 8, 400),
    "eleven-turbo": (JESSICA,     LIAM,                      "eleven_turbo_v2_5", 9, 500),
    "eleven-v2":    (JESSICA,     LIAM,                      "eleven_multilingual_v2", 9, 500),
    "eleven-v3":    (JESSICA,     LIAM,                      "eleven_v3", 9, 500),
    "google-lite":  ("gg:Zephyr", "gg:Puck",                 "gemini-3.8-flash-lite-tts", 5, 1200),
    "google-flash": ("gg:Zephyr", "gg:Puck",                 "gemini-3.8-flash-tts", 5, 1200),
}
SERVICE = {"groq": (groqvoice, "/audio/speech", lambda b: b["input"], groqvoice.GroqVoiceError),
           "google": (googlevoice, ":generateContent", lambda b: b["contents"][0]["parts"][0]["text"], googlevoice.GoogleVoiceError),
           "elevenlabs": (elevenlabs, "/v1/text-to-speech/", lambda b: b["text"], elevenlabs.ElevenLabsError)}


def undirected(text):
    """The same script with its direction taken out: no Feel: lines, no tone markers, no stressed words. Pauses and pace stay, so only the acting differs."""
    tone = lambda m: "" if (script._marker(m.group(1)) or ("",))[0] == "tone" else m.group(0)
    lines = [script.STRESS.sub(r"\1", script.TAG.sub(tone, l)) for l in text.splitlines() if not re.match(r"\s*feel\s*:", l, re.I)]
    return "\n".join(re.sub(r"(?<=\S)  +", " ", l) for l in lines) + "\n"


def page_of(text, cast):
    """The least page that carries the script's narration as a video would voice it (who says what, in which voice, with its delivery): no slides
    are made. `cast`: {character: voice spec}."""
    m = script.parse(text); m.voices = {**(m.voices or {}), **cast}
    return '<div id="stage">' + "".join(f'<i id="{i}"></i>' for i in compose.scene_ids(m)) + "</div>\n<script>\n" + compose.scenes_js(m) + "\n</script>\n"


class Meter:
    """What a step has sent to its service. It refuses the request that would pass the step's limit."""
    def __init__(self, engine, requests, letters): self.engine, self.most, self.sent = engine, (requests, letters), []
    @property
    def letters(self): return sum(map(len, self.sent))
    def ask(self, text):
        if len(self.sent) + 1 > self.most[0] or self.letters + len(text) > self.most[1]:
            raise SERVICE[self.engine][3](f"The trial's limit for this step was reached ({self.most[0]} requests, {self.most[1]} characters): nothing more was asked for.", fatal=True)
        self.sent.append(text)


@contextlib.contextmanager
def only(engine, model, meter):
    """While this is open: there is no paid backup key, the engine uses `model`, and every voicing request goes through `meter` first."""
    with contextlib.ExitStack() as st:
        st.enter_context(mock.patch.object(config, "groq_backup_key", lambda: None))
        st.enter_context(mock.patch.object(config, "google_fallback_keys", lambda: [None] * config.GOOGLE_FALLBACKS))
        if model: st.enter_context(mock.patch.object(config, "elevenlabs_model" if engine == "elevenlabs" else "google_model", lambda: model))
        if engine in SERVICE:
            mod, mark, said, _ = SERVICE[engine]; real = mod._request
            def request(path, body=None, *a, **k):
                if body is not None and mark in path: meter.ask(said(body))
                return real(path, body, *a, **k)
            st.enter_context(mock.patch.object(mod, "_request", request))
        yield


def left(engine, need):
    """'' when the service's free allowance covers `need` (requests, characters), else why not. Groq and Google: from what the Studio last saw (nothing
    is asked); ElevenLabs is asked for its count, which is free."""
    d, now = usage._load(), time.time()
    if engine == "groq":
        if not groqvoice.first_key(): return "No Groq key is saved (Settings > Voice)."
        q = d.get("groq", {})
        have = min(q["limit"], q["left"] + int((now - q["at"]) // (86400 / q["limit"]))) if q.get("limit") else None
        if have is not None and have < need[0]: return f"Groq has about {have} free requests left today; this step may need {need[0]}."
    if engine == "google":
        if not googlevoice.first_key(): return "No Google key is saved (Settings > Voice)."
        g = d.get("google", {}); today = g.get("day") == usage.pacific_day(); have = usage.GOOGLE_FREE_PER_DAY - (g.get("requests", 0) if today else 0)
        if today and g.get("used_up_at"): return f"Google's free allowance for today is used up. It comes back {usage._when(usage.next_pacific_midnight())}."
        if have < need[0]: return f"Google has about {have} free requests left today; this step may need {need[0]}. It comes back {usage._when(usage.next_pacific_midnight())}."
    if engine == "elevenlabs":
        if not elevenlabs.key(): return "No ElevenLabs key is saved (Settings > Voice)."
        a = elevenlabs.account(); have = a["limit"] - (a["used"] or 0) if a.get("limit") else None
        if have is not None and have < need[1]: return f"ElevenLabs has {have:,} characters left this month; this step may need {need[1]:,}."
    return ""


def plan(step, text):
    """(narrator, cast, engine, model, limits, page) of a step for this script. ValueError when a character's voice is from another engine."""
    narrator, theirs, model, requests, letters = LADDER[step]
    cast = {n: compose._voice_of(n, None) if theirs == "own" else script.voice_id(theirs) for n in script.voices_in(text)}
    engine = cloudvoice.engine(narrator)
    other = [f"{n} has {cloudvoice.NAMES[cloudvoice.engine(v)]}'s" for n, v in cast.items() if cloudvoice.engine(v) != engine]
    if other: raise ValueError(f"This step is {cloudvoice.NAMES[engine]} only, and {', '.join(other)}.")
    return narrator, cast, engine, model, (requests, letters), page_of(text, cast)


def run(step, text, out, cache=None, check=left, name=None):
    """Voice the script as `step` says and keep the result in out/<name or step>/: voice.wav (the voice track as a video would place it, pauses
    and all, before music and mastering), narration/ (each line's clip and word times), video.json and the narration as a page (so the folder
    reads like a video's package) and step.json (what was sent, what it used, where each line is). Returns step.json's content. `check(engine, limits)`: why the step can't be afforded, or ''."""
    cache = pathlib.Path(cache or cli.CACHE / "tts"); folder = pathlib.Path(out) / (name or step); t0 = time.time()
    info = {"step": name or step, "status": "skipped", "why": "", "requests": 0, "characters": 0, "sent": [], "lines": []}
    def done(): folder.mkdir(parents=True, exist_ok=True); (folder / "step.json").write_text(json.dumps(info, indent=1, ensure_ascii=False), encoding="utf-8"); return info
    try: narrator, cast, engine, model, limits, page = plan(step, text)
    except ValueError as e: info["why"] = str(e); return done()
    scenes = cli.load_scenes(page)
    info.update(engine=engine, model=model or {"groq": groqvoice.MODEL, "kokoro": "Kokoro-82M"}.get(engine), narrator=narrator, cast=cast, limits=list(limits))
    meter, pron, paid = Meter(engine, *limits), config.glossary()["pronunciations"], usage.backup_spent() + usage.google_fallback_spent()
    with only(engine, model, meter):
        info["new"] = cli.pending(scenes, narrator, SPEED, cache, pron, True)                    # lines not in the cache yet: the rest cost nothing
        try: why = check(engine, limits) if engine != "kokoro" and info["new"] else ""
        except cloudvoice.VoiceServiceError as e: why = str(e)
        if why: info["why"] = why; return done()
        try: audio = cli.synthesize(scenes, narrator, SPEED, cache, pronounce=pron, timings=True); info["status"] = "done"
        except cloudvoice.VoiceServiceError as e: audio = None; info.update(status="stopped", why=str(e))
        info.update(requests=len(meter.sent), characters=meter.letters, sent=meter.sent, seconds=round(time.time() - t0, 1),
                    paid=round(usage.backup_spent() + usage.google_fallback_spent() - paid, 6))                  # what the paid backup keys were used for meanwhile: nothing
        if audio is None: return done()
        times = cli.word_times(scenes, narrator, SPEED, cache, pron)
        cuts = cli.sentence_cuts(scenes, audio, times, pron, narrator); _, clips, _ = cli.build_timeline(scenes, audio, [{}] * len(scenes), cuts=cuts)
        files = [cli.clip_path(cli.voiced(sc, ci, narrator), cli.chunk_voice(sc, ci, narrator), SPEED, cache, pron) for sc in scenes for ci in range(len(sc["chunks"]))]
    shutil.rmtree(folder / "narration", ignore_errors=True); (folder / "narration").mkdir(parents=True)
    for f in files: shutil.copy2(f, folder / "narration" / f.name); shutil.copy2(f.with_suffix(".json"), folder / "narration" / f.with_suffix(".json").name)
    track = np.zeros(int((clips[-1][0] + 0.6) * cli.TTS_SR) + len(clips[-1][1]), np.float32)
    for t, a, *_ in clips: i = int(round(t * cli.TTS_SR)); track[i:i + len(a)] += a
    sf.write(folder / "voice.wav", track, cli.TTS_SR); at = iter(clips)
    (folder / f"{folder.name}.html").write_text(page, encoding="utf-8")                                   # with video.json and narration/, the folder reads like a video's package
    (folder / "video.json").write_text(json.dumps({"format": "html2mp4.voice-trial", "title": folder.name, "voice": narrator, "voice_used": narrator, "voice_note": "", "speed": SPEED,
                                                   "music": "none", "narration": list(dict.fromkeys(f.name for f in files)), "cast": cast}, indent=1), encoding="utf-8")
    for (si, ci), f in zip([(si, ci) for si, sc in enumerate(scenes) for ci in range(len(sc["chunks"]))], files):
        sc = scenes[si]; mine = [next(at) for _ in range(1 + sum(1 for _, secs, *_ in cuts.get((si, ci)) or [] if secs >= 0))]              # a line with a breath put inside it is several pieces
        info["lines"].append({"slide": sc["id"], "line": ci, "who": (sc.get("who") or {}).get(ci, ""), "text": sc["chunks"][ci], "voice": cli.chunk_voice(sc, ci, narrator), "clip": f.name,
                              "breaths": [[at_, secs] for at_, secs, _ in cuts.get((si, ci)) or []],
                              "pieces": [{"start": round(t, 3), "end": round(t + len(a) / cli.TTS_SR, 3), "text": x} for t, a, x, _ in mine]})
    info["duration"] = round(len(track) / cli.TTS_SR, 2)
    return done()


def listen_page(out):
    """out/listen.html: every step that has been voiced, weakest first, with a player each."""
    out = pathlib.Path(out); rows = []
    for d in sorted((p for p in out.iterdir() if (p / "step.json").exists()), key=lambda p: ([*LADDER].index(p.name.removesuffix("-plain")) if p.name.removesuffix("-plain") in LADDER else 99, p.name)):
        r = json.loads((d / "step.json").read_text(encoding="utf-8")); e = html.escape
        what = f"{cloudvoice.NAMES.get(r.get('engine'), '')} {r.get('model') or ''}: narrator {r.get('narrator', '')}, " + ", ".join(f"{k} {v}" for k, v in (r.get("cast") or {}).items())
        rows.append(f"<h3>{e(d.name)}</h3><p>{e(what)}<br>{r['requests']} requests, {r['characters']} characters. {e(r['status'])}{'. ' + e(r['why']) if r['why'] else ''}</p>"
                    + (f'<audio controls preload="none" src="{e(d.name)}/voice.wav"></audio>' if (d / "voice.wav").exists() else ""))
    (out / "listen.html").write_text("<!doctype html><meta charset=utf-8><title>Voice trial</title><body style='font:15px system-ui;max-width:720px;margin:40px auto'><h1>Voice trial</h1>"
                                     "<p>The same script in each voice, weakest first. Voice only: no music, not mastered.</p>" + "".join(rows), encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("script", type=pathlib.Path); ap.add_argument("-o", "--out", type=pathlib.Path, required=True)
    ap.add_argument("--run", default="", help=f"steps to voice, in order, separated by commas: {', '.join(LADDER)}. Without it, nothing is sent.")
    ap.add_argument("--plain", action="store_true", help="voice the script with its direction taken out (Feel:, tones, *stress*), into <step>-plain")
    a = ap.parse_args(argv); text = a.script.read_text(encoding="utf-8"); steps = [s.strip() for s in a.run.split(",") if s.strip()]
    if a.plain: text = undirected(text)
    bad = [s for s in steps if s not in LADDER]
    if bad: sys.exit(f"No step called {', '.join(bad)}. The steps: {', '.join(LADDER)}")
    if not steps:
        for step in LADDER:
            try: narrator, cast, engine, model, limits, page = plan(step, text)
            except ValueError as e: print(f"{step:13} can't run. {e}"); continue
            scenes = cli.load_scenes(page)
            with only(engine, model, Meter(engine, 0, 0)): new = cli.pending(scenes, narrator, SPEED, cli.CACHE / "tts", config.glossary()["pronunciations"], True)
            print(f"{step:13} {cloudvoice.NAMES[engine]:10} {model or '':26} {new} of {sum(len(s['chunks']) for s in scenes)} lines to voice; stops at {limits[0]} requests, {limits[1]} characters")
        return
    a.out.mkdir(parents=True, exist_ok=True)
    for step in steps:
        r = run(step, text, a.out, name=step + "-plain" if a.plain else None)
        print(f"{r['step']:19} {r['status']:8} {r['requests']:2} requests, {r['characters']:4} characters" + (f", {r['duration']} s" if r.get("duration") else "") + (f"  {r['why']}" if r["why"] else ""), flush=True)
        if r["status"] == "stopped": print("Stopped here: the steps after it were not started."); break
    listen_page(a.out)


if __name__ == "__main__": main()
