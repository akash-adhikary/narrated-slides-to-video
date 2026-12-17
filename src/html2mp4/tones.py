"""A module's script in every writing tone, written ahead in the background so switching tone is instant.

The script the author has is the *base*, in the module's tone. The other tones are written from it (only the narration changes; titles,
on-screen text, images and maps stay) and kept in the module folder as `tones.json`. Switching to a tone puts its version in the editor;
switching back to the base tone puts the base back. Editing the script by hand makes a new base, and the tones are written again from it."""
import hashlib, json, threading

from html2mp4 import ai, chat, config, projects, script

LOCK = threading.Lock()
RUNNING = set()                         # (module id, base hash, tone) being written now


def START(f, *args):                                   # how a tone is written in the background, as whoever asked
    from html2mp4 import workspace
    workspace.thread(f, *args)


def digest(text): return hashlib.sha1((text or "").strip().encode()).hexdigest()[:16]


def _file(pid): return projects.folder(pid) / "tones.json"


def _load(pid):
    try: return json.loads(_file(pid).read_text())
    except (FileNotFoundError, ValueError): return None


def _save(pid, data):
    _file(pid).parent.mkdir(parents=True, exist_ok=True)
    _file(pid).write_text(json.dumps(data, indent=1))


def family(pid, text):
    """The tone versions `text` belongs to (it is the base or one of the versions), or None."""
    d, h = _load(pid), digest(text)
    if d and (d["base_hash"] == h or any(digest(v["script"]) == h for v in d["variants"].values())): return d
    return None


def script_for(d, tone):
    """The script in `tone`: its written version, else the base when the base is in that tone."""
    if tone in d["variants"]: return d["variants"][tone]["script"]
    return d["base"] if tone == d["base_tone"] else None


def status(pid, text):
    """{base_tone, current, tones: {tone: ready | working | failed | waiting}} for the script as it is in the editor."""
    d = family(pid, text)
    if not d: return {"base_tone": None, "current": None, "tones": {t: "waiting" for t in config.TONES}, "cost": 0}
    h = digest(text)
    current = next((t for t in config.TONES if script_for(d, t) is not None and digest(script_for(d, t)) == h), None)
    tones = {}
    for t in config.TONES:
        if (pid, d["base_hash"], t) in RUNNING: tones[t] = "working"
        elif script_for(d, t) is not None: tones[t] = "ready"
        elif t in d.get("failed", {}): tones[t] = "failed"
        else: tones[t] = "waiting"
    return {"base_tone": d["base_tone"], "current": current, "tones": tones, "errors": d.get("failed", {}),
            "cost": round(sum(v.get("cost", 0) for v in d["variants"].values()), 4)}


def prepare(pid, text, tone_of_text, only=None, force=False):
    """Write the tones not written yet for this script (or only `only`, again when `force`). Returns the status straight away."""
    with LOCK:
        d = family(pid, text)
        if d is None:
            d = {"base": text, "base_hash": digest(text), "base_tone": tone_of_text, "variants": {}, "failed": {}}
            _save(pid, d)
        todo = [only] if only else [t for t in config.TONES if script_for(d, t) is None and t not in d.get("failed", {})]
        for t in todo:
            if t not in config.TONES or (pid, d["base_hash"], t) in RUNNING: continue
            if script_for(d, t) is not None and not force: continue
            RUNNING.add((pid, d["base_hash"], t))
            START(write, pid, d["base_hash"], d["base"], t)
    return status(pid, text)


ASK = ("Rewrite the narration of this whole script in the “{name}” tone. Change only how the lines are said: keep every slide, title, "
       "on-screen line (Show:/On screen:), Note:, Image:, Map:, Hold:, character action and every fact exactly as they are, and keep "
       "the same number of narration lines on each slide, each one rewritten in place, so the slides still match. Keep it on the topic. Pause, pace "
       "and tone markers may be added or moved where they help the delivery.")


def same_shape(old, new):
    """Why `new` isn't the same slides as `old` with only the narration reworded, or '' when it is."""
    try: a, b = script.parse(old), script.parse(new)
    except script.ScriptError as e: return str(e)
    if len(a.slides) != len(b.slides): return f"it has {len(b.slides)} slides instead of {len(a.slides)}"
    if len(a.intro) != len(b.intro): return "the title slide has a different number of narration lines"
    for i, (x, y) in enumerate(zip(a.slides, b.slides), 1):
        if len(x.say) != len(y.say): return f"slide s{i} has {len(y.say)} narration lines instead of {len(x.say)}"
        if (x.title, x.show, x.screen, x.images, x.image_cues, x.maps) != (y.title, y.show, y.screen, y.images, y.image_cues, y.maps):
            return f"slide s{i}'s title, on-screen text, images or maps changed"
    return ""


def write(pid, base_hash, base, tone, turn=None):
    """Write one tone's version of `base` and keep it (unless the base has changed meanwhile)."""
    name = config.TONES[tone][0]
    msgs = [{"role": "user", "content": ASK.format(name=name)}]
    cost, new, why = 0.0, None, ""
    try:
        for _ in range(2):
            res = (turn or chat.turn)(msgs, base, False, {}, module={"tone": tone})
            cost += res.get("cost", 0) or 0
            new = res.get("script")
            why = "it came back unchanged" if not new else same_shape(base, new)
            if not why: break
            msgs = msgs + [{"role": "assistant", "content": res.get("reply") or "Done."},
                           {"role": "user", "content": f"That version can't be used because {why}. Rewrite it again with only the narration changed."}]
    except ai.AIError as e: why = str(e)
    except Exception as e: why = f"{type(e).__name__}: {e}"  # noqa: BLE001 — a failed tone shows as failed, the Studio keeps running
    finally:
        with LOCK:
            RUNNING.discard((pid, base_hash, tone))
            d = _load(pid)
            if d and d["base_hash"] == base_hash:
                if why: d.setdefault("failed", {})[tone] = why[:200]
                else:
                    d["variants"][tone] = {"script": new, "cost": round(cost, 4)}
                    d.get("failed", {}).pop(tone, None)
                _save(pid, d)

