"""How the assistant sees a module: pictures of its slides at any moment (taken in the same browser page the video is made from), what is on a slide
and when it appears, and the timeline of what is said and shown. Also the check after a change: did the slide come out as asked?"""
import base64, pathlib, tempfile

from html2mp4 import cli, compose, config, script, verify

THINGS_JS = r"""(sid) => [...document.getElementById(sid).querySelectorAll('[data-c]')].map(e => {
  const r = e.getBoundingClientRect(), t = (e.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 70) || e.getAttribute('aria-label') || e.getAttribute('alt') || (e.querySelector('[aria-label]') || {getAttribute: () => ''}).getAttribute('aria-label') || e.tagName.toLowerCase();
  return {what: t, step: +e.dataset.c, cue: e.getAttribute('data-cue') || '', beat: e.getAttribute('data-beat') || '', fx: e.getAttribute('data-fx') || '',
          x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height), on: e.classList.contains('on')}; })"""


class Eyes:
    """Takes pictures of a module's slides. One browser for as long as it is needed (a picture then takes a moment), opened at the first one.
    Used from one thread; close() when done."""
    def __init__(self, page_html, module):
        self.html, self.module, self.ids = page_html, module, compose.scene_ids(module)
        self._p = self._b = self._page = self._tmp = None

    def _open(self):
        if self._page: return
        from playwright.sync_api import sync_playwright
        self._tmp = tempfile.TemporaryDirectory(); f = pathlib.Path(self._tmp.name) / "module.html"; f.write_text(self.html, encoding="utf-8")
        self._p = sync_playwright().start(); self._b, self._page = cli.open_page(self._p, f, 1280)
        self._page.add_style_tag(content="*,*::before,*::after{animation-play-state:paused}.slide,.slide-body{transform:none!important}")
        self._page.evaluate(cli.PAGE_JS, self.ids); self._page.evaluate("__html2mp4.reset()")

    def moments(self, sid):
        """Every state of a slide, in order: [(sentence index, beats done)]."""
        k = self.ids.index(sid) - bool(self.module.intro)
        return [(c, 0) for c in range(len(self.module.intro))] if k < 0 else verify.moments(self.module.slides[k], len(self.module.slides[k].say))

    def show(self, sid, ci, nb=0):
        self._open(); self._page.evaluate(f"__html2mp4.show({self.ids.index(sid)},{ci},0,{nb})"); self._page.evaluate("__html2mp4.frame(1000)")

    def picture(self, sid, ci=None, nb=None):
        """(jpeg, sentence index, beats done): the slide at that sentence, or at its fullest when no sentence is given."""
        all_ = self.moments(sid)
        if ci is None:
            best = None
            for m in all_:                                                   # the moment with the most on screen (a slide may hide things at its end)
                self.show(sid, *m); n = self._page.evaluate("(s) => document.getElementById(s).querySelectorAll('[data-c].on').length", sid)
                if best is None or n >= best[0]: best = (n, m)
            ci, nb = best[1]
        ci = max(0, min(ci, max(c for c, _ in all_)))
        if nb is None: nb = max(n for c, n in all_ if c == ci) if not self._beats_after(sid, ci) else min(n for c, n in all_ if c == ci)
        self.show(sid, ci, nb)
        return self._page.screenshot(type="jpeg", quality=72, clip={"x": 0, "y": 0, "width": 1280, "height": 720}), ci, nb

    def _beats_after(self, sid, ci):
        k = self.ids.index(sid) - bool(self.module.intro)
        return k >= 0 and any(at == ci + 1 for at, _, _ in script.beats(self.module.slides[k]))

    def things(self, sid): self._open(); return self._page.evaluate(THINGS_JS, sid)

    def close(self):
        for f in (lambda: self._b and self._b.close(), lambda: self._p and self._p.stop(), lambda: self._tmp and self._tmp.cleanup()):
            try: f()
            except Exception: pass                                            # noqa: BLE001
        self._p = self._b = self._page = self._tmp = None


def image(jpeg): return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(jpeg).decode()}}


def says(module, sid):
    k = int(sid[1:]) - 1
    return module.intro if k < 0 else module.slides[k].say


def describe(things):
    """What is on a slide and what makes each thing appear, in words."""
    rows = []
    for t in things:
        when = (f"timed by the script's Show now / Hide / Highlight / Focus “{t['beat']}”" if t["beat"] else f"with narration step {t['step']}" + (f", on the words “{t['cue']}”" if t["cue"] else ""))
        rows.append(f"- “{t['what']}”: {when}; at x {t['x']}, y {t['y']}, {t['w']}×{t['h']} (the slide is 1280×720){'' if t['on'] else '; not on screen in this picture'}")
    return "\n".join(rows) or "- nothing"


def timeline(module, only=None):
    """What is said and shown, second by second, as text. Sentences already voiced use their real length; the others an estimate."""
    page = compose.basic_module(module, config.brand()); scenes = cli.load_scenes(page); cache, pron = cli.CACHE / "tts", config.glossary().get("pronunciations", {})
    voice, real, audio = config.narrator_voice(), True, []
    for sc in scenes:
        row = []
        for ci, text in enumerate(sc["chunks"]):
            f = cli.clip_path(cli.voiced(sc, ci, voice), cli.chunk_voice(sc, ci, voice), 0.90, cache, pron)
            try: n = cli.sf.info(str(f)).frames
            except Exception: real = False; n = int((len(text.split()) / 2.4 + 0.35) * cli.TTS_SR)                    # noqa: BLE001
            row.append(cli.np.zeros(n, "float32"))
        audio.append(row)
    cuts = {}
    for si, sc in enumerate(scenes):                                         # pauses inside a line: cut in proportion to the words before them
        for ci, text in enumerate(sc["chunks"]):
            at = cli.pauses(sc, ci)                                          # (a breath is mostly what the voice leaves anyway: half of it, as an estimate)
            if at: cuts[(si, ci)] = [(len(audio[si][ci]) / cli.TTS_SR * k / max(1, len(text.split())), s * (.5 if b else 1), k) for k, s, b in at]
    acts = []; events, clips, total = cli.build_timeline(scenes, audio, [{} for _ in scenes], config.hold_seconds(), acts_out=acts, cuts=cuts)
    rows = []
    for k, (t, a, text, who) in enumerate(clips): rows.append((t, 1, f"{who or 'narrator'} says “{text}” (until {t + len(a) / cli.TTS_SR:.1f})", None))
    for a, b, name, act, _ in acts: rows.append((a, 1, f"{name}: {act} (until {b:.1f})", None))
    names = [{script.beat_key(x): x for _, _, x in script.beats(s)} for s in module.slides]; seen = set()
    for e in events:
        t, si, ci, nb = (*e, 0)[:4]; sid = scenes[si]["id"]
        if sid not in seen: seen.add(sid); rows.append((t, 0, f"=== slide {sid} appears" + (f" ({module.slides[int(sid[1:]) - 1].title})" if sid != "s0" else " (title slide)"), sid))
        if nb and (si, nb) not in seen:
            seen.add((si, nb)); _, op, x = script.beats(module.slides[int(sid[1:]) - 1])[nb - 1]; rows.append((t, 1, f"{op.upper()} “{names[int(sid[1:]) - 1][script.beat_key(x)]}”", None))
    out, sid = [], None
    for t, _, text, starts in sorted(rows, key=lambda r: (round(r[0], 2), r[1])):
        sid = starts or sid
        if only is None or sid in only: out.append(f"{t:6.1f}  {text}")
    return (f"Seconds from the start of the video ({'measured' if real else 'estimated: not every sentence has been voiced yet'}; it lasts {total:.0f} s). Silence is any gap between lines.\n" + "\n".join(out))


# ---------------------------------------------------------------- what the assistant can do while it thinks

TOOLS = [
    {"name": "look_at_slide", "description": "See a designed slide as the viewer does: a picture of it, what is on it, where, and what makes each thing appear. Use it before judging or changing how a slide looks, and whenever the person talks about something visible (“this”, “the chart”, “too big”, “it overlaps”).",
     "input_schema": {"type": "object", "properties": {"slide": {"type": "string", "description": "The slide's id, like s3 (s0 is the title slide)."},
                      "step": {"type": ["integer", "null"], "description": "The narration step (0 = the slide's first sentence) to see it at. Null: when the most is on screen."}}, "required": ["slide", "step"], "additionalProperties": False}},
    {"name": "check_timing", "description": "The exact order and times of everything said, shown, hidden and acted. Use it for any request about when, how long, pauses, order or sequence. With `edits` it tries a change to the script first, without making it: use that to make sure an edit does what was asked before you return it.",
     "input_schema": {"type": "object", "properties": {"slides": {"type": "array", "items": {"type": "string"}, "description": "Slide ids to list; empty for the whole video."},
                      "edits": {"type": ["array", "null"], "description": "The same edits you would return, or null for the script as it is.", "items": {"type": "object", "properties": {
                          "op": {"type": "string", "enum": ["replace", "insert_after", "delete", "header"]}, "slide": {"type": "string"}, "text": {"type": "string"}}, "required": ["op", "slide", "text"], "additionalProperties": False}}},
                      "required": ["slides", "edits"], "additionalProperties": False}},
]
LIMIT = 8                                # pictures and checks for one message: enough to look around, bounded in time and cost


class Helper:
    """Runs the assistant's tools for one message."""
    def __init__(self, script_text, page_html=None, page_script=None, on_stage=None):
        self.script, self.page_script, self.used, self.on_stage = script_text, page_script, [], on_stage
        self.eyes = None
        if page_html and page_script:
            try: self.eyes = Eyes(compose.refresh_media(page_html), script.parse(page_script))
            except script.ScriptError: self.eyes = None

    @property
    def tools(self): return TOOLS if self.eyes else TOOLS[1:]

    def see(self, sid, step=None):
        """[content blocks] for a slide at a step."""
        jpeg, ci, _ = self.eyes.picture(sid, step); said = says(self.eyes.module, sid)
        note = "" if self.script.strip() == (self.page_script or "").strip() else "\n(The script has been edited since this slide was designed, so the picture may be behind it.)"
        return [{"type": "text", "text": f"Slide {sid} at narration step {ci} of {len(said) - 1} (“{said[ci]}”):"}, image(jpeg), {"type": "text", "text": "On it:\n" + describe(self.eyes.things(sid)) + note}]

    def run(self, name, args):
        """(content, is_error) for one call. Never raises: a problem is told to the assistant, which can try something else."""
        if len(self.used) >= LIMIT: return "That's enough looking for one message. Answer with what you have.", True
        self.used.append({"tool": name, **{k: v for k, v in args.items() if k != "edits"}, **({"tried": len(args["edits"])} if args.get("edits") else {})})
        try:
            if name == "look_at_slide" and self.eyes:
                if args.get("slide") not in self.eyes.ids: return f"There is no slide {args.get('slide')}; there are {', '.join(self.eyes.ids)}.", True
                self.on_stage and self.on_stage(f"Looking at slide {int(args['slide'][1:]) + 1}…"); return self.see(args["slide"], args.get("step")), False
            if name == "check_timing":
                from html2mp4 import chat
                self.on_stage and self.on_stage("Checking the timing…"); text = self.script
                if args.get("edits"): text = chat.apply_edits(self.script, args["edits"])
                return timeline(script.parse(text), set(args.get("slides") or []) or None), False
        except (script.ScriptError, ValueError) as e: return f"That doesn't work: {e}", True
        except Exception as e: return f"That couldn't be checked ({type(e).__name__}).", True                         # noqa: BLE001
        return "There is no such tool here.", True

    def close(self): self.eyes and self.eyes.close()


# ---------------------------------------------------------------- after a change: did it come out as asked?

CHECK_SCHEMA = {"type": "object", "properties": {"done": {"type": "boolean"}, "seen": {"type": "string"}, "fix": {"type": "string"}}, "required": ["done", "seen", "fix"], "additionalProperties": False}
CHECK_SYSTEM = """You check whether a change to training slides came out as the person asked. You see the slide before the change, and after it at several
moments of its narration in order. Judge only the request: not your own taste, and not things nobody asked about. `done` is true when a reasonable person would
say "yes, that's what I asked for"; small differences are fine, and so is anything pictures can't show (the kind of movement, sound, exact seconds): never fail a
change for that. `seen`: one short plain sentence for the person about what changed, or what is still not right. `fix`: when not done, exactly what the designer must
still do, concretely (which element, where, how); otherwise empty."""
MAX_CHECKED = 3                          # slides: a change to the whole module isn't checked picture by picture


def check_change(request, module, before, after, slides, was=None, call=None):
    """({"done", "seen", "fix"}, cost) for a change to `slides`, from pictures of the page before and after it. `was`: {new id: old id} when slides moved."""
    from html2mp4 import ai
    blocks = [{"type": "text", "text": f"The request:\n{request}"}]
    for label, page, mod in (("BEFORE", *before), ("AFTER", after, module)):
        if not page: continue
        eyes = Eyes(compose.refresh_media(page), mod)
        try:
            for sid in slides:
                old = (was or {}).get(sid, sid if was is None else None) if label == "BEFORE" else sid
                if old not in eyes.ids: continue
                if label == "BEFORE": shots = [eyes.picture(old)]
                else:
                    ms = eyes.moments(sid); pick = sorted({round(i * (len(ms) - 1) / 3) for i in range(4)}) if len(ms) > 4 else range(len(ms)); shots = [eyes.picture(sid, *ms[i]) for i in pick]
                for jpeg, ci, nb in shots: blocks += [{"type": "text", "text": f"{label}, slide {sid}, while this is said: “{says(mod, old)[ci]}”"}, image(jpeg)]
        finally: eyes.close()
    answer, usage = (call or ai.structured)(CHECK_SYSTEM, blocks, CHECK_SCHEMA, effort="low", max_tokens=3000)
    return answer, ai.cost(usage)
