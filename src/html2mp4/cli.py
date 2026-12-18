"""html2mp4 — render a narrated HTML slide module to a professional 1080p MP4.

Works with HTML modules built on the narrated-slides template (see examples/):
  * narration in  <script> var scenes = [{id:'s0', chunks:["...", ...]}, ...]  (JSON or JavaScript, any layout)
  * one  <section id="sN" class="slide">  per scene
  * animated elements tagged  data-c="<chunk index>"  (optional data-d="<delay s>")

Pipeline (fully local, no cloud services):
  1. narration  — Kokoro neural TTS, cached per sentence
  2. timeline   — sentences laid out with natural pauses; slides held until their animations finish
  3. video      — headless Chromium, every CSS transition paused and seeked per frame (exact sync),
                  rendered in parallel segments, H.264 High @ 1080p30, BT.709
  4. audio      — every line matched in loudness, voice cleanup, optional music bed with auto-ducking, the mix at -16 LUFS
  5. captions   — embedded switchable subtitle track + .srt/.vtt sidecars

usage:
  html2mp4 module.html                          # -> module.mp4 (+ .srt/.vtt) next to the HTML
  html2mp4 module.html --music none             # no background music
  html2mp4 module.html --preview 10 -o preview.mp4   # first 10 seconds only
  html2mp4 module.html --quality 1440p --music-volume present
"""
import functools, argparse, hashlib, json, os, pathlib, re, shutil, subprocess, sys, time
from concurrent.futures import ProcessPoolExecutor
import numpy as np, soundfile as sf

from html2mp4 import cloudvoice, music as music_beds, script

os.environ.setdefault("HF_HUB_VERBOSITY", "error")     # hide the Hugging Face rate-limit notice
CACHE = pathlib.Path(os.environ.get("HTML2MP4_CACHE", pathlib.Path.home() / ".cache" / "html2mp4"))


def _find_ffmpeg():
    """System ffmpeg if installed, else the static build bundled with imageio-ffmpeg (no Homebrew needed)."""
    if shutil.which("ffmpeg"): return shutil.which("ffmpeg")
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


FFMPEG = _find_ffmpeg()


# Set by the Studio while a preview is being made: pausable renders (full videos) hold their frame workers
# so the preview gets the whole machine, then carry on exactly where they stopped.
RENDER_PAUSE = __import__("threading").Event()


class Cancelled(Exception):
    """The conversion was stopped on request."""


class ConversionError(Exception):
    """A problem with the input or settings, with a message meant for the person converting."""
RENDER_VERSION = 18                     # bump to invalidate cached video renders

FPS = 30
# Output size; the stage is rendered natively at that scale (vector-sharp, never upscaled). 1440p keeps colour detail at
# the stage's own resolution despite web video's half-resolution colour (4:2:0), so small coloured text stays crisp.
QUALITIES = {"1440p": (2560, 1440), "1080p": (1920, 1080)}
CRF = 17                         # measured within ~0.5 dB of lossless 4:2:0 on slide content, at ~2-3 MB per minute
MUSIC_VOLUMES = {"subtle": 17.0, "balanced": 12.0, "present": 8.0}   # dB the music sits under the voice while speaking
TTS_SR, SR = 24000, 48000

# pacing (seconds)
PRE_ROLL     = 0.6                      # silence before the first word (a video without music)
MUSIC_LEAD   = 1.5                      # with music the first word waits this long: the music says hello first
OPEN_AT      = 0.4                      # ...and the first slide starts to come up here, so it is there before the voice
VISUAL_LEAD  = 0.0                      # like the page's own player: visuals start exactly with their sentence
CHUNK_GAP    = 0.45                     # breath between sentences
SCENE_GAP    = 0.7                      # extra pause before a slide change (the page's player waits the same 700 ms)
SETTLE_HOLD  = 0.6                      # fully built slide stays up this long before cutting
END_HOLD     = 1.2                      # hold on the last frame after the last word...
FADE_OUT     = 0.8                      # ...then the picture fades to the slide's background: a video ends, where the page just stops
MUSIC_IN     = 0.2                      # the music fades in this fast: it is there before the voice
MUSIC_OUT    = 2.0                      # and leaves over this long (END_HOLD + FADE_OUT), ending with the picture

from html2mp4 import compose as _compose
PAGE_CSS = "#bar,#start,#capbox,#notice{display:none!important}#frame{inset:0!important}#stage{transform:none!important}"
PAGE_CSS += ("#h2m-burn{position:absolute;left:210px;right:210px;bottom:14px;text-align:center;z-index:9;font:500 23px/1.34 var(--bfont,system-ui);color:#fff;white-space:pre-line}"
             "#h2m-burn span{display:inline-block;padding:5px 16px 6px;border-radius:10px;background:rgba(0,0,0,.66)}.h2m-burned .dots{visibility:hidden}"
             "#h2m-leave{position:absolute;inset:0;z-index:99;pointer-events:none}")

PAGE_JS = """
(ids) => {
/*h2m:motion-here*/
  const scenes = ids.map(id => document.getElementById(id));
  const items = scenes.map(s => [...s.querySelectorAll('[data-c]')]);
  items.flat().forEach(e => { const d = e.getAttribute('data-d'); if (d) e.style.setProperty('--d', d + 's'); });
  const stage = document.getElementById('stage');
  const beats = ids.map(id => h2mBeats(id));
  const started = new Map();
  let slideStart = 0;
  document.querySelectorAll('video[data-h2m-video]').forEach(v => { v.muted = true; v.pause(); });
  const secs = v => v.split(',').map(x => parseFloat(x) * (x.trim().endsWith('ms') ? 0.001 : 1));
  const span = root => {                  // longest delay+duration of the element's (and its children's) transitions and finite animations
    let m = 0;
    [root, ...root.querySelectorAll('*')].forEach(e => {
      const cs = getComputedStyle(e);
      const pairs = [[cs.transitionDelay, cs.transitionDuration]];
      if (cs.animationName !== 'none' && cs.animationIterationCount !== 'infinite') pairs.push([cs.animationDelay, cs.animationDuration]);
      pairs.forEach(([d, u]) => { d = secs(d); secs(u).forEach((x, i) => m = Math.max(m, x + (d[i % d.length] || 0))); });
    });
    return m;
  };
  // A transition or one-off animation starts the moment it is first seen. A looping (ambient) animation runs on absolute time,
  // so every render worker, and the page itself, agrees on where it is at any frame.
  const loops = a => { try { return a.effect.getComputedTiming().iterations === Infinity; } catch (e) { return false; } };
  // A talking sprite's jaw follows the voice: `mouth` (0 shut .. 1 wide open) picks the frame of its sheet whose jaw is that open
  // (data-jaw lists how open each frame is), near where its idle motion is, so the tail and ears carry on undisturbed.
  let pose = null;                                       // the very picture a character's mouth is at (worked out for the whole sentence, see mouth_path)
  let mouth = null, held = null;                        // held: the moment (ms) this mouth position was taken, so the rest of the picture waits with it
  const jawFrame = (a, ms) => {
    const el = a.effect && a.effect.target, jaw = el && el.dataset && el.dataset.jaw;
    if (mouth === null || !jaw || !stage.classList.contains('speaking')) return null;
    if ((el.getAttribute('data-speaker') || null) !== (stage.getAttribute('data-speaker') || null)) return null;
    const J = jaw.split(',').map(Number), n = J.length, dur = a.effect.getComputedTiming().duration;
    if (pose !== null && el.hasAttribute('data-jawfree')) return (Math.min(n - 1, pose) + 0.5) / n * dur;
    const k0 = Math.min(n - 1, Math.floor((((held === null ? ms : held) % dur) / dur) * n));
    // a picture made from a clip (measured) can show any of its usable frames; a drawn one keeps its idle motion, so it stays near where it is
    const free = el.hasAttribute('data-jawfree');
    let best = k0, bs = 1e9;
    for (let k = 0; k < n; k++) {
      if (J[k] < 0) continue;                                                // a frame not to use (a wink, a head turned away)
      const dist = Math.min(Math.abs(k - k0), n - Math.abs(k - k0));
      const sc = Math.abs(J[k] - mouth) * 10 + dist * (free ? 0.02 : 0.3);
      if (sc < bs) { bs = sc; best = k; }
    }
    return (best + 0.5) / n * dur;
  };
  const seek = t => document.getAnimations().forEach(a => {
    if (!started.has(a)) { started.set(a, loops(a) ? 0 : t); a.pause(); }
    a.currentTime = Math.max(0, (t - started.get(a)) * 1000);
    const j = jawFrame(a, a.currentTime); if (j !== null) a.currentTime = j;
  });
  const talking = who => {
    stage.classList.toggle('speaking', who !== null && who !== undefined && who !== false);
    if (typeof who === 'string' && who) stage.setAttribute('data-speaker', who); else stage.removeAttribute('data-speaker');
  };
  const norm = w => w.toLowerCase().replace(/[^a-z0-9]+/g, '');
  const CUE_LEAD = 0.25;                  // a word-timed graphic starts this early, so it is readable as the word is heard
  window.__html2mp4 = {
    // data-cue="word or phrase": the element appears when the narrator says it (plus any data-d). times[scene][chunk] = [[word, t], ...]
    // Only a sentence that names several things reveals each on its word; one graphic shows as its sentence starts (as in the page's player).
    setWordTimes: times => scenes.forEach((s, si) => items[si].forEach(e => {
      const cue = (e.getAttribute('data-cue') || '').split(/\\s+/).map(norm).filter(Boolean);
      if (!cue.length || h2mStarts(e, beats[si]) === 'show') return;          // its beat decides when it shows, not a word
      if (!h2mByWord(s, e.dataset.c) && !e.hasAttribute('data-exact')) return;      // (data-exact: a person put it on that word)
      const words = ((times[si] || [])[+e.dataset.c]) || [];
      let at = 0;
      for (let i = 0; i + cue.length <= words.length; i++)
        if (cue.every((c, k) => words[i + k][0] === c)) { at = Math.max(0, words[i][1] - CUE_LEAD); break; }
      e.style.setProperty('--d', (at + parseFloat(e.getAttribute('data-d') || 0)) + 's');
    })),
    // how open the jaw is in each frame of a talking picture, by image id (pages made before it was measured don't carry it)
    setJaws: jaws => document.querySelectorAll('.h2m-sprite.h2m-char, .h2m-sprite.h2m-talk').forEach(e => {
      const id = e.getAttribute('data-asset') || (e.closest('[data-asset]') || e).getAttribute('data-asset');
      if (!id || !jaws[id]) return;
      e.removeAttribute('data-jaw'); e.removeAttribute('data-jawfree');
      if (jaws[id].jaw.length) { e.dataset.jaw = jaws[id].jaw.join(','); if (jaws[id].free) e.setAttribute('data-jawfree', ''); }
    }),
    size: () => [stage.offsetWidth, stage.offsetHeight],
    spans: () => items.map(list => { const m = {}; list.forEach(e => { const c = +e.dataset.c; m[c] = Math.max(m[c] || 0, span(e)); }); return m; }),
    reset: () => {
      scenes.forEach(s => s.classList.remove('active', 'past'));
      items.flat().forEach(e => e.classList.remove('on'));
      document.getAnimations().forEach(a => {   // finish() throws on infinite (looping) animations; rewind those instead
        if (Number.isFinite(a.effect.getComputedTiming().endTime)) a.finish(); else a.currentTime = 0;
      });
      started.clear();
    },
    show: (si, ci, t, nb) => {                // same rule as the page's own render(); ci -1 opens a slide that starts with an action: its characters only
      if (!scenes[si].classList.contains('active')) slideStart = t;      // a slide's video clips play from when it appears
      seek(t);
      scenes.forEach((s, i) => { s.classList.toggle('active', i === si); s.classList.toggle('past', i < si); });
      items.forEach((list, i) => list.forEach(e => h2mPlace(e, beats[i], i < si ? 1e9 : i === si ? ci : -2, i < si ? 1e9 : i === si ? (nb || 0) : 0)));
      if (ci < 0) scenes[si].querySelectorAll('[data-speaker]').forEach(e => { for (let n = e; n && n !== stage; n = n.parentElement) if (n.hasAttribute('data-c')) n.classList.add('on'); });
      h2mPresenter(ids[si]); h2mOnlyOne(scenes[si]);
      h2mCamera(scenes[si], beats[si], ci, nb || 0);
      seek(t);
    },
    // captions printed into the picture, under the slide (its progress dots make room for them)
    caption: text => {
      let c = document.getElementById('h2m-burn');
      if (!c) { c = document.createElement('div'); c.id = 'h2m-burn'; stage.appendChild(c); stage.classList.add('h2m-burned'); }
      c.innerHTML = ''; if (text) { const s = document.createElement('span'); s.textContent = text; c.appendChild(s); }
    },
    // the ending: the slide fades to the stage's own background (0 = the slide as it is, 1 = only the background)
    leave: o => {
      let c = document.getElementById('h2m-leave');
      if (!c) { c = document.createElement('div'); c.id = 'h2m-leave'; c.style.background = getComputedStyle(stage).background; stage.appendChild(c); }
      c.style.opacity = o;
    },
    actors: () => scenes.map(s => [...new Set([...s.querySelectorAll('[data-speaker]'), ...((p => p && !p.classList.contains('away') ? p.querySelectorAll('[data-speaker]') : [])(h2mPresenter(s.id)))].map(e => e.getAttribute('data-speaker')))]),   // who is on each slide
    // a talking character moves only while the voice does: `speaking` is null (silence), "" (the narrator) or a speaker's name.
    // Video clips on the active slide show the exact moment since the slide appeared (each frame waits for the clip to get there).
    // `act` is what a character is doing right now, [name, action, kind, seconds into it, seconds it lasts], or null
    frame: (t, speaking, act, level, at, picture) => {
      pose = typeof picture === 'number' ? picture : null;
      mouth = typeof level === 'number' ? level : null; held = typeof at === 'number' ? at * 1000 : null;
      talking(speaking);
      const active = scenes.find(s => s.classList.contains('active'));
      const waits = [];
      document.querySelectorAll('.h2m-actor.acting').forEach(e => e.classList.remove('acting'));
      document.querySelectorAll('video.h2m-act.on').forEach(v => v.classList.remove('on'));
      document.querySelectorAll('.h2m-sprite').forEach(e => { if (e.style.transform) { e.style.transform = ''; e.style.transition = ''; } });
      if (act && active) {
        const el0 = h2mActor(active, act[0]), el = el0 && (el0.closest('.h2m-actor') || el0);
        if (el) {
          const sprite = el.classList.contains('h2m-sprite') ? el : (el.querySelector('.h2m-sprite') || el);
          const v = act[2] === 'clip' ? el.querySelector('video[data-act="' + act[1] + '"]') : null;
          if (v) {
            el.classList.add('acting'); v.classList.add('on');
            const want = Math.max(0, Math.min((v.duration || act[4]) - 0.001, act[3]));
            waits.push(new Promise(done => {
              if (v.readyState >= 2 && Math.abs(v.currentTime - want) < 0.001) return done();
              const ok = () => { v.removeEventListener('seeked', ok); requestAnimationFrame(() => done()); };
              v.addEventListener('seeked', ok); setTimeout(ok, 3000); v.pause(); v.currentTime = want;
            }));
          } else { sprite.style.transition = 'none'; sprite.style.transform = h2mMotion(act[1], act[3] / act[4]); }
        }
      }
      seek(t);
      const clips = active ? [...active.querySelectorAll('video[data-h2m-video]')] : [];
      clips.forEach(v => waits.push(new Promise(done => {
        const want = Math.max(0, Math.min((v.duration || 0) - 0.001, t - slideStart));
        if (v.readyState >= 2 && Math.abs(v.currentTime - want) < 0.001) return done();
        const ok = () => { v.removeEventListener('seeked', ok); requestAnimationFrame(() => done()); };
        v.addEventListener('seeked', ok); setTimeout(ok, 3000); v.pause(); v.currentTime = want;
      })));
      return waits.length ? Promise.all(waits) : null;
    },
  };
}
"""


def log(msg): print(f"[html2mp4] {msg}", flush=True)


def run(cmd, **kw): return subprocess.run([str(c) for c in cmd], check=True, **kw)


# ---------------------------------------------------------------- script

_SCENES_DECL = re.compile(r"\bscenes[\"']?\s*[=:]\s*\[")


def _declared(word, rest, text):
    """Where `word` is declared in a page, as regex matches: found word first, since pages carry megabytes of pictures."""
    rx, i = re.compile(r"\b" + word + rest), text.find(word)
    while i >= 0:
        m = rx.match(text, i)
        if m: yield m
        i = text.find(word, i + 1)


def _js_literal(src, i=0):
    """Parse one JavaScript array/object/string/number literal starting at src[i]. Tolerant of unquoted or single-quoted
    keys and strings, trailing commas and comments, so JSON and hand-written JS both work. Returns (value, next index)."""
    def skip(i):
        while i < len(src):
            if src[i].isspace(): i += 1
            elif src.startswith("//", i):
                j = src.find("\n", i)
                i = len(src) if j < 0 else j
            elif src.startswith("/*", i):
                j = src.find("*/", i + 2)
                i = len(src) if j < 0 else j + 2
            else: break
        return i

    def string(i):
        q, out = src[i], []; i += 1
        while i < len(src) and src[i] != q:
            if src[i] == "\\":
                i += 1; c = src[i]
                if c == "u": out.append(chr(int(src[i + 1:i + 5], 16))); i += 4
                elif c == "x": out.append(chr(int(src[i + 1:i + 3], 16))); i += 2
                elif c == "\n": pass
                else: out.append({"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "0": "\0"}.get(c, c))
            else: out.append(src[i])
            i += 1
        return "".join(out), i + 1

    i = skip(i)
    c = src[i]
    if c in "\"'`": return string(i)
    if c in "[{":
        close, items, obj = ("]", [], False) if c == "[" else ("}", {}, True)
        i = skip(i + 1)
        while src[i] != close:
            if obj:
                if src[i] in "\"'": key, i = string(i)
                else:
                    m = re.compile(r"[\w$]+").match(src, i)
                    if not m: raise ValueError(f"unexpected character at {i}")
                    key, i = m.group(), m.end()
                i = skip(i)
                if src[i] != ":": raise ValueError(f"expected ':' at {i}")
                val, i = _js_literal(src, i + 1); items[key] = val
            else:
                val, i = _js_literal(src, i); items.append(val)
            i = skip(i)
            if src[i] == ",": i = skip(i + 1)
        return items, i + 1
    m = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null|undefined").match(src, i)
    if not m: raise ValueError(f"unexpected character at {i}")
    t = m.group()
    return ({"true": True, "false": False}.get(t, None) if not t[0] in "-0123456789" else float(t)), m.end()


def _scene_chunks(sc):
    for k in ("chunks", "sentences", "narration", "lines", "script", "text"):
        v = sc.get(k)
        if isinstance(v, str): v = [v]
        if isinstance(v, list): return [c for c in v if isinstance(c, str)]
    return []


def load_scenes(html_text):
    """Reads the narration: a `scenes` array of {id, chunks:[...]}. The array may be declared with var/let/const or on
    window, written as JSON or as JavaScript, on one line or many, and carry extra keys (title, notes, ...)."""
    raw = None
    for m in _declared("scenes", r"[\"']?\s*[=:]\s*\[", html_text):
        try: raw = _js_literal(html_text, m.end() - 1)[0]; break
        except (ValueError, IndexError): continue
    if raw is None: raise ConversionError("This file doesn't contain a narration script, so it isn't a narrated slide module. "
                                          "Check you picked the right file (technical detail: no readable `scenes = [...]` list).")
    scenes = []
    voices = {}                                                           # named voices for characters: {name: voice id}
    for vm in _declared("voices", r"\s*=\s*\{", html_text):
        try: voices = _js_literal(html_text, vm.end() - 1)[0]; break
        except (ValueError, IndexError): continue
    for sc in raw:
        if not isinstance(sc, dict) or not isinstance(sc.get("id"), str): continue
        out = {"id": sc["id"], "chunks": _scene_chunks(sc)}
        if isinstance(sc.get("hold"), (int, float)) and not isinstance(sc["hold"], bool): out["hold"] = float(sc["hold"])
        if isinstance(sc.get("feel"), str) and sc["feel"].strip(): out["feel"] = sc["feel"].strip()                       # the feeling the slide is told with
        if isinstance(sc.get("who"), dict):      # sentences said by someone other than the narrator: their name and voice, by index
            who = {int(k): v for k, v in sc["who"].items()}
            out["who"] = who; out["voices"] = {i: voices[w] for i, w in who.items() if w in voices}
        if isinstance(sc.get("dl"), dict):       # how sentences are delivered (pauses, pace, tone), by index
            out["delivery"] = {int(k): script.parse_delivery(v) for k, v in sc["dl"].items()}
        scenes.append(out)
    cm = re.search(r'<script type="application/json" id="h2m-cast">(.*?)</script>', html_text, re.S)
    cast = json.loads(cm.group(1)) if cm else {}                          # what characters do between sentences: {slide id: {sentence index: [[name, action]]}}
    for sc in scenes:
        row = (cast.get("acts") or {}).get(sc["id"]) or {}
        if row:
            known = lambda n, k: ((cast.get("actors") or {}).get(n) or {}).get("actions", {}).get(k, {})
            sc["acts"] = {int(at): [(n, k, known(n, k).get("kind", "motion"), float(known(n, k).get("seconds", 1.0)), *how) for n, k, *how in lst] for at, lst in row.items()}
            for lst in sc["acts"].values():
                lst[:] = [x if x[0] else (*x[:2], "beat", float(x[1][5:]) if x[1].startswith("wait:") else 
                           script.BEAT_TOGETHER if k + 1 < len(lst) and not lst[k + 1][0] and x[1].split(":")[0] == lst[k + 1][1].split(":")[0] in ("show", "hide") else
                           script.BEAT_SECONDS[x[1].split(":")[0]]) for k, x in enumerate(lst)]
    if not scenes or not any(s["chunks"] for s in scenes):
        raise ConversionError("The narration script in this file is empty.")
    def has(i): return f'id="{i}"' in html_text or bool(re.search(r"\bid\s*=\s*[\"']" + re.escape(i) + r"[\"']", html_text))     # (the plain look first: pages carry megabytes of pictures)
    missing = [s["id"] for s in scenes if not has(s["id"])]
    if missing: raise ConversionError(f"The script mentions slide(s) {', '.join(missing)}, but the page has no element with that id.")
    if not has("stage"): raise ConversionError('The page needs a fixed-size <div id="stage"> that holds the slides.')
    return scenes


def page_title(html_text, fallback):
    m = re.search(r"<title>(.*?)</title>", html_text, re.S)
    return __import__("html").unescape(m.group(1).strip()) if m else fallback


# ---------------------------------------------------------------- narration

def short_espeak_data_path():
    """espeak-ng (the fallback phonemizer for unknown words) silently ignores data paths longer than
    ~160 chars (and resolves symlinks), which deep install locations exceed — use a copy in the cache."""
    import espeakng_loader
    from importlib.metadata import version
    from misaki import espeak  # noqa: F401  (configures the library and default data path)
    from phonemizer.backend.espeak.wrapper import EspeakWrapper
    data = espeakng_loader.get_data_path()
    if len(data) < 120: return
    short = CACHE / f"espeak-ng-data-{version('espeakng-loader')}"
    if not short.exists():
        shutil.copytree(data, short.with_suffix(".tmp"), dirs_exist_ok=True)
        short.with_suffix(".tmp").rename(short)
    EspeakWrapper.set_data_path(str(short))


_PIPELINES = {}
_TTS_LOCK = __import__("threading").Lock()     # one synthesis at a time (Studio previews vs. renders)


def kokoro_pipeline(lang):
    """Load Kokoro once per language and keep it (loading takes a few seconds)."""
    if lang not in _PIPELINES:
        short_espeak_data_path()
        from kokoro import KPipeline
        import torch
        torch.set_num_threads(max(1, min(4, (os.cpu_count() or 4) // 2)))   # many threads thrash when the CPU is busy
        _PIPELINES[lang] = KPipeline(lang_code=lang, repo_id="hexgrad/Kokoro-82M")
    return _PIPELINES[lang]


def spoken(text, pronounce=None):
    """The text sent to the voice: the sentence with the glossary's pronunciations applied (captions keep the original)."""
    for written, said in (pronounce or {}).items():
        text = re.sub(rf"(?<![\w]){re.escape(written)}(?![\w])", said, text)
    return text


def _norm_word(w): return re.sub(r"[^a-z0-9]+", "", w.lower())


def clip_path(text, voice, speed, cache, pronounce=None):
    """Where the voiced clip of one sentence is kept (the same sentence, voice and pronunciations always map to the same file).
    An ElevenLabs clip also depends on the model it was made with."""
    tag = voice.replace('|', '@').replace(':', '-')
    if voice.startswith("el:"):
        from html2mp4 import config
        tag += f"~{config.elevenlabs_model()}"
    elif voice.startswith("gg:"):
        from html2mp4 import config
        tag += f"~{config.google_model()}~p3"             # p3: a slide read as one passage (w2: read as a WAV file)

    elif voice.startswith("gq:"):
        from html2mp4 import groqvoice
        tag += f"~{groqvoice.MODEL.split('/')[-1]}"
    return cache / f"{tag}_{speed}_{hashlib.sha1(spoken(text, pronounce).encode()).hexdigest()[:12]}.wav"


PART = "\u2063"                          # (an invisible separator) the parts of a line that are voiced one by one


STRESSED = "\u2062"                      # (invisible too) around a word that should land: each voice is told in its own way


def plain(text): return text.replace(PART, "").replace(STRESSED, "")


def stressed_for(text, engine):
    """The text as a voice is sent it. The online voices lean on a word in capitals; the local one is given the plain words (its clip is lifted there afterwards)."""
    if engine in ("groq", "google", "elevenlabs"): return re.sub(f"{STRESSED}([^{STRESSED}]+){STRESSED}", lambda m: m.group(1).upper() if len(re.sub(r"\W", "", m.group(1))) > 1 else m.group(1), text)
    return text.replace(STRESSED, "")


def lift(a, words, text):
    """A clip with its stressed words a little louder, eased in and out (for the voice on this computer, which can't be asked)."""
    marks = [STRESSED in w for w in text.split()]; out = np.array(a, copy=True)
    if len(marks) != len(words): return out                             # the voice said the line in other words ("2012"): left alone
    for i, on in enumerate(marks):
        if not on: continue
        s = int(words[i][1] * TTS_SR); e = int(words[i + 1][1] * TTS_SR) if i + 1 < len(words) else len(a); n = e - s
        if n > 200: k = min(n // 3, int(0.04 * TTS_SR)); g = np.ones(n); g[:k], g[-k:] = np.linspace(0, 1, k), np.linspace(1, 0, k); out[s:e] *= (1 + 0.45 * g).astype(np.float32)
    top = float(np.abs(out).max() or 1); return out * min(1.0, 0.98 / top)


def voiced(sc, ci, voice):
    """The text of sentence `ci` as it is voiced. "Ready? [pause 2s] Here we go." is two sentences with a silence between them: read in one breath the
    first sounds cut off, so each is voiced by itself. (Google counts requests, so there it stays one; the silence is then put in its natural gap.)
    Otherwise a line is read in one go, by every voice. (The voice on this computer was tried sentence by sentence: each sentence then ended like a
    finished statement, an octave down, questions too, and the line sounded like separate announcements. Read whole, it runs on, but it is one voice.)"""
    d = delivery_of(sc, ci); stress, words = d.get("stress") or (), sc["chunks"][ci].split()
    engine = cloudvoice.engine(split_voice((sc.get("voices") or {}).get(ci, voice))[0])
    ends = lambda k: 0 < k < len(words) and re.search(r"[.!?…][\"”’')]*$", words[k - 1])
    at = {k for k, _ in d.get("at") or () if ends(k) and k - 1 not in stress} if engine != "google" else set()
    starts, last = set(), 0
    for k in sorted(at):                                                # (a piece needs a word in it: "Wait… ... what?" isn't cut between the two marks)
        if any(_norm_word(w) for w in words[last:k]) and any(_norm_word(w) for w in words[k:]): starts.add(k); last = k
    if not (starts or stress or (d.get("at") and engine != "google")): return sc["chunks"][ci]
    return " ".join((PART if i in starts else "") + (STRESSED + w + STRESSED if i in stress else w) for i, w in enumerate(words))


def pending(scenes, voice, speed, cache, pronounce=None, timings=False):
    """How many different sentences still need voicing (or their word timings)."""
    return len({(c, chunk_voice(sc, ci, voice)) for sc in scenes for ci, c in enumerate([voiced(sc, i, voice) for i in range(len(sc["chunks"]))]) if _needs(c, chunk_voice(sc, ci, voice), speed, cache, pronounce, timings)})


def synthesize(scenes, voice, speed, cache, progress=lambda f: None, pronounce=None, timings=False, status=None):
    """Voice every sentence (cached). With timings=True, also make sure each clip has its word-timing file.
    `status("waiting")` is called if another synthesis holds the voice, then `status("loading")` once this one starts."""
    cache.mkdir(parents=True, exist_ok=True)
    groups = {}                                                         # voice -> sentences it says (a second speaker has its own voice)
    flat = [voiced(sc, i, voice) for sc in scenes for i in range(len(sc["chunks"]))]
    context = {c: (flat[i - 1] if i else "", flat[i + 1] if i + 1 < len(flat) else "") for i, c in enumerate(flat)}   # the sentences around one
    for sc in scenes:
        for ci, c in enumerate(sc["chunks"]): groups.setdefault(chunk_voice(sc, ci, voice), []).append(voiced(sc, ci, voice))
    total = sum(1 for v, cs in groups.items() for c in dict.fromkeys(cs) if _needs(c, v, speed, cache, pronounce, timings))
    online = {cloudvoice.engine(split_voice(v)[0]) for v in groups}
    if online & {"google", "groq"}:
        if "google" in online:
            with _TTS_LOCK: _google_passages(scenes, voice, speed, cache, pronounce, timings)
        if "groq" in online:
            with _TTS_LOCK: _groq_readings(scenes, voice, speed, cache, pronounce, timings)
        total = sum(1 for v, cs in groups.items() for c in dict.fromkeys(cs) if _needs(c, v, speed, cache, pronounce, timings))
    done = 0
    for v, cs in groups.items():
        key = lambda text, v=v: clip_path(text, v, speed, cache, pronounce)
        need = lambda c, v=v: _needs(c, v, speed, cache, pronounce, timings)
        todo = list(dict.fromkeys(c for c in cs if need(c)))
        if not todo: continue
        log(f"narrating {len(todo)} sentence(s) with {cloudvoice.NAMES[cloudvoice.engine(v)]} voice '{v}' at {speed}x")
        import warnings; warnings.filterwarnings("ignore")
        if status and _TTS_LOCK.locked(): status("waiting")
        with _TTS_LOCK:
            if status: status("loading")
            extra = ({c: tuple(plain(spoken(x, pronounce)) for x in context.get(c, ("", ""))) for c in todo},) if cloudvoice.online(v) else ()
            try: _synthesize_todo(todo, v, speed, key, lambda f, d=done, n=len(todo): progress((d + f * n) / max(1, total)), lambda t: spoken(t, pronounce), need, *extra)
            except cloudvoice.VoiceServiceError as e: e.voice = v; raise       # which voice ran out (the narrator's or a character's)
        done += len(todo)
    def kept(sc, ci):
        c, v = voiced(sc, ci, voice), chunk_voice(sc, ci, voice)
        return level(_tidied(clip_path(c, v, speed, cache, pronounce), spoken(plain(c), pronounce) if cloudvoice.engine(v) in ("groq", "google") else None), v)
    return [[kept(sc, ci) for ci in range(len(sc["chunks"]))] for sc in scenes]


LEVEL, GIVE, MAX_LIFT = -20.0, 2.5, 12.0                               # LUFS every line is brought to; dB a feeling may keep it louder or softer; the most a soft line is lifted


def loudness(a, sr, block=0.4):
    """How loud a sound is to the ear, in LUFS (the broadcast measure), its silences left out. None when it is too short or too quiet to tell.
    `block`: 0.4 s is the standard; 0.1 s reads one short line, whose pauses would otherwise count as speech."""
    if len(a) <= int(block * sr): return None
    import pyloudnorm, warnings
    with warnings.catch_warnings(), np.errstate(all="ignore"):
        warnings.simplefilter("ignore"); x = float(pyloudnorm.Meter(sr, block_size=block).integrated_loudness(np.asarray(a, dtype=np.float64)))
    return x if np.isfinite(x) else None


def level(a, voice):
    """A line as loud as every other line, whichever voice or service said it. Each recording comes back at a level of its own (4.5 dB apart was
    measured in one video), so the narrator seemed to step back from line to line and a character sat under her. A line said with a feeling keeps what
    the feeling did to it, within a couple of decibels (a whisper may be softer); a very soft one is lifted only so far, so a breath never becomes a shout."""
    loud = loudness(a, TTS_SR, 0.1)
    if loud is None: return a
    tone = set(voice_tone(voice)); off = loud - LEVEL
    low, high = (7.0 if tone & {"whispers", "whispering"} else GIVE, GIVE) if tone else (0.0, 0.0)
    gain = min(10 ** ((max(-low, min(high, off)) - off) / 20), 10 ** (MAX_LIFT / 20), 0.97 / max(float(np.abs(a).max()), 1e-6))
    return (a * gain).astype(np.float32) if abs(gain - 1) > 1e-3 else a


READING_LETTERS = 1500                                                 # about a minute and a half in one go: steady, and quick to make


def _local_reading(texts, male):
    """The same sentences read by the voice on this computer, with their word times: what an online reading is lined up with."""
    kv, cache = "am_michael" if male else "af_heart", CACHE / "tts"; cache.mkdir(parents=True, exist_ok=True)
    key = lambda t: clip_path(t, kv, 0.9, cache)
    need = lambda t: not key(t).exists() or not key(t).with_suffix(".json").exists()
    todo = list(dict.fromkeys(t for t in texts if need(t)))
    if todo: _synthesize_todo(todo, kv, 0.9, key, lambda f: None, need=need)
    return [(sf.read(key(t), dtype="float32")[0], [tuple(x) for x in json.loads(key(t).with_suffix(".json").read_text())]) for t in texts]


def _groq_readings(scenes, voice, speed, cache, pronounce, timings):
    """Groq takes 200 letters at a time, so a slide's short sentences are read together where they fit: the voice hears where the thought goes,
    instead of starting afresh at every full stop, and it is fewer requests. The recording is cut into sentences by lining it up with the local
    voice (align.py). A sentence the match isn't sure of is left for the one-by-one path, so nothing is lost when a reading doesn't work out."""
    from html2mp4 import align, compose, groqvoice
    for sc in scenes:
        runs = []
        for ci in range(len(sc["chunks"])):
            c, v = voiced(sc, ci, voice), chunk_voice(sc, ci, voice); base, st, pace = split_voice(v)
            if not base.startswith("gq:") or PART in c: runs.append(None); continue
            lead = groqvoice.directions(voice_tone(v), pace * speed / 0.9); line = (c, v, lead, stressed_for(spoken(c, pronounce), "groq"))
            last = runs[-1] if runs else None
            if last and last["who"] == (base, st) and (lead or not last["lines"][-1][2]) and len(groqvoice.together([*last["lines"], line])) <= groqvoice.MAX_CHARS: last["lines"].append(line)
            else: runs.append({"who": (base, st), "lines": [line]})
        for r in (r for r in runs if r and len(r["lines"]) > 1 and any(_needs(x[0], x[1], speed, cache, pronounce, timings) for x in r["lines"])):
            (base, st), lines = r["who"], r["lines"]
            try:
                audio = groqvoice._say(groqvoice.together(lines), base[3:])
                if groqvoice.lost(audio): log("Groq's reading of several sentences stayed damaged; voicing them one by one"); continue
                cuts = align.align(audio, _local_reading([plain(spoken(x[0], pronounce)) for x in lines], compose.voice_sex(base) == "male"), TTS_SR)
            except cloudvoice.VoiceServiceError as e: e.voice = base; raise
            good = 0
            for (c, v, _, _), cut in zip(lines, cuts):
                if not cut["ok"] or not _needs(c, v, speed, cache, pronounce, timings): continue
                a, words = audio[int(cut["start"] * TTS_SR): int(cut["end"] * TTS_SR)], cut["words"]
                if st: n0 = len(a); a = pitch_shift(a, st, TTS_SR); k = len(a) / max(1, n0); words = [(w, t * k) for w, t in words]
                _write_clip(clip_path(c, v, speed, cache, pronounce), a, words); good += 1
            log(f"Groq voice '{base[3:]}' read {len(lines)} sentences together ({good} kept)")


def _google_passages(scenes, voice, speed, cache, pronounce, timings, first_only=False):
    """Google voices several slides in one request, as one reading: it uses few of a day's requests, and the delivery follows the story
    instead of starting afresh. The recording is then lined up with the local voice reading the same words (align.py) and cut into
    sentences with exact word times. Only slides with something unvoiced are sent. Sentences the match isn't sure of are read once more
    together; what is still unsure is left for the sentence-by-sentence path. `first_only`: just the first reading (a preview)."""
    from html2mp4 import compose, config, googlevoice
    model, groups = config.google_model(), {}
    for sc in scenes:
        mine = {}
        for ci in range(len(sc["chunks"])):
            c = voiced(sc, ci, voice); v = chunk_voice(sc, ci, voice); base, st, _ = split_voice(v)
            if base.startswith("gg:"): mine.setdefault((base, st), []).append((c, v))
        for who, lines in mine.items():
            if any(_needs(c, v, speed, cache, pronounce, timings) for c, v in lines): groups.setdefault(who, []).append(lines)
    for (base, st), slides in groups.items():
        batches, size = [[]], 0
        for lines in slides:
            n = sum(len(c) for c, _ in lines)
            if batches[-1] and size + n > READING_LETTERS: batches.append([]); size = 0
            batches[-1] += lines; size += n
        left, male = [], compose.voice_sex(base) == "male"
        try:
            for batch in batches[:1] if first_only else batches:
                lines = list(dict.fromkeys(batch))
                left += _google_reading(lines, base, st, speed, cache, pronounce, model, male) if len(lines) > 1 else []
            if len(left) > 2: _google_reading(left, base, st, speed, cache, pronounce, model, male)      # the unsure ones of every reading, together
        except cloudvoice.VoiceServiceError as e: e.voice = base; raise


def _google_reading(lines, base, st, speed, cache, pronounce, model, male):
    """One request: `lines` [(sentence, its voice spec)] read together and kept as clips. Returns the lines that couldn't be kept."""
    from html2mp4 import align, googlevoice
    said = [spoken(c, pronounce) for c, _ in lines]
    audio = googlevoice.read_passage([(stressed_for(t, "google"), voice_tone(v), split_voice(v)[2] * speed / 0.9) for t, (_, v) in zip(said, lines)], base[3:], model)
    if audio is None: log("Google's reading didn't have every sentence in it"); return lines
    cuts, left = align.align(audio, _local_reading([plain(t) for t in said], male), TTS_SR), []
    for (c, v), cut in zip(lines, cuts):
        if not cut["ok"]: left.append((c, v)); continue
        a, words = audio[int(cut["start"] * TTS_SR): int(cut["end"] * TTS_SR)], cut["words"]
        if st: n0 = len(a); a = pitch_shift(a, st, TTS_SR); k = len(a) / max(1, n0); words = [(w, t * k) for w, t in words]
        _write_clip(clip_path(c, v, speed, cache, pronounce), a, words)
    log(f"Google voice '{base[3:]}' read {len(lines)} sentences in one request" + (f"; {len(left)} to read again" if left else ""))
    return left


def spoken_span(a):
    """(first, last) sample of the speech in a clip, with 30 ms kept either side. Speech is where 20 ms steps are louder than a fiftieth of the
    clip's loud level for most of a tenth of a second, plus any sound within a fifth of a second of it (the "t" that ends a word comes after a
    moment of silence). A lone click far out in the silence before or after a line isn't part of it: the online voices send one now and then,
    and trimming to the first sample that isn't silent kept half a second of dead air in front of a line or after it."""
    n = TTS_SR // 50; k = len(a) // n
    if k < 5: return 0, len(a)
    e = np.sqrt((np.asarray(a[:k * n], np.float32).reshape(k, n) ** 2).mean(1)); on = e > max(0.002, 0.02 * float(np.percentile(e, 95)))
    real = np.where(on & (np.convolve(on, np.ones(5), "same") >= 3))[0]              # three of five neighbouring steps
    if not len(real): return 0, len(a)
    near = np.where(on)[0]; near = near[(near >= real[0] - 10) & (near <= real[-1] + 10)]
    pad = int(0.03 * TTS_SR); return max(0, near[0] * n - pad), min(len(a), (near[-1] + 1) * n + pad)


def _write_clip(path, a, words):
    """Keep a voiced sentence: its sound with the silence around it trimmed to 30 ms, and its word times."""
    start, end = spoken_span(a)
    sf.write(path, a[start:end], TTS_SR)
    path.with_suffix(".json").write_text(json.dumps([(w, round(max(0.0, float(t) - start / TTS_SR), 3)) for w, t in words]))


def retimed(sent, words, a):
    """Word times that agree with the clip's own pauses. Times that were only estimated (a line Groq or Google voiced by itself, before the estimate
    learned about pauses) run through them: a word is listed inside a silence, or no word starts where a silence ends. Those are worked out again
    from the sound, so nothing is voiced again. Times that already fit (measured ones, lined-up ones) are returned as they are."""
    from html2mp4.googlevoice import estimate_words, pauses_in
    gaps = pauses_in(a, TTS_SR)
    if len(words) < 2 or (all(any(abs(t - e) <= 0.15 for _, t in words) for _, e in gaps) and not any(s + 0.02 < t < e - 0.15 for _, t in words for s, e in gaps)): return words
    new = [(_norm_word(w), round(t, 3)) for w, t in estimate_words(sent, a, TTS_SR) if _norm_word(w)]     # `sent` keeps its punctuation: that is how a pause is matched to its word
    return new if [w for w, _ in new] == [w for w, _ in words] else words


def _tidied(path, sent=None):
    """A saved clip's sound. One saved before the trim learned to ignore clicks may still have a long silence in front of it or after it: that is
    taken off for good the first time the clip is used again (its word times move with it), so nothing has to be voiced or paid for again.
    `sent` (the words an online voice was given): its word times are also made to agree with its pauses (see retimed)."""
    a = sf.read(path, dtype="float32")[0]; start, end = spoken_span(a); times = path.with_suffix(".json")
    words = [(w, t) for w, t in json.loads(times.read_text())] if times.exists() else None; was = words
    if start >= 0.1 * TTS_SR or len(a) - end >= 0.1 * TTS_SR:
        a = a[start:end]; tmp = path.with_suffix(".tmp.wav"); sf.write(tmp, a, TTS_SR); os.replace(tmp, path)
        if words: words = [(w, round(max(0.0, t - start / TTS_SR), 3)) for w, t in words]
    if sent and words: words = retimed(sent, words, a)
    if words != was: times.write_text(json.dumps(words))
    return a


def fallback_voice(spec):
    """The voice to use when `spec`'s service can't voice (out of allowance, a bad key, offline): Groq, with a voice of the same
    gender, when its key is saved and it isn't Groq that failed; else the voice on this computer of the same gender. A character's
    pitch and pace carry over."""
    from html2mp4 import compose, config, groqvoice
    base, st, pace = split_voice(spec)
    male = compose.voice_sex(base) == "male"
    if not base.startswith("gq:") and groqvoice.key(): new = "gq:" + ("troy" if male else "hannah")
    else: new = "am_michael" if male else config.KOKORO_DEFAULT
    return join_voice(new, st, pace)


def chunk_voice(scene, ci, voice):
    """The voice that says sentence `ci` of a scene: its speaker's, or the narrator's, with the sentence's own pace and tone."""
    v = (scene.get("voices") or {}).get(ci, voice)
    d = delivery_of(scene, ci); tone = d.get("tone") or script.feel_tone(scene.get("feel"))          # its own tone, else the slide's feeling
    return with_delivery(v, d.get("pace", 1.0), tone) if d.get("pace") or tone else v


@functools.lru_cache(maxsize=4096)
def _damaged(path, _mtime):
    from html2mp4 import groqvoice
    try: return groqvoice.lost(sf.read(path, dtype="float32")[0]) > 0
    except Exception: return False                                          # noqa: BLE001


def _needs(text, voice, speed, cache, pronounce, timings):
    f = clip_path(text, voice, speed, cache, pronounce)
    if voice.startswith("gq:"):                                        # saved before damaged recordings were noticed (a line voiced in parts: its parts, as the silence between them is ours)
        saved = [clip_path(x.strip(), voice, speed, cache, pronounce) for x in text.split(PART)]
        if any(x.exists() and _damaged(str(x), x.stat().st_mtime) for x in saved): return True
    return not f.exists() or (timings and not f.with_suffix(".json").exists())


def word_times(scenes, voice, speed, cache, pronounce=None):
    """[[ [(word, seconds_from_clip_start), ...] per sentence ] per scene], read from the clips' timing files."""
    out = []
    for sc in scenes:
        row = []
        for ci, c in enumerate(sc["chunks"]):
            f = clip_path(voiced(sc, ci, voice), chunk_voice(sc, ci, voice), speed, cache, pronounce).with_suffix(".json")
            row.append([tuple(x) for x in json.loads(f.read_text())] if f.exists() else [])
        out.append(row)
    return out


def _synthesize_todo(todo, voice, speed, key, progress, say=lambda t: t, need=lambda c: True, context=None):
    base, semitones, pace = split_voice(voice)                           # a character's voice may be lifted and quicker than the narrator's
    tone = voice_tone(voice)
    eleven, google, groq = base.startswith("el:"), base.startswith("gg:"), base.startswith("gq:")
    if eleven or google or groq:
        from html2mp4 import config, elevenlabs, googlevoice, groqvoice
        model = config.elevenlabs_model() if eleven else config.google_model() if google else groqvoice.MODEL
    else: pipe = kokoro_pipeline(base[0])
    plainly, engine = say, "elevenlabs" if eleven else "google" if google else "groq" if groq else "local"
    say = lambda t: stressed_for(plainly(t), engine)
    for i, text in enumerate(todo):
        progress(i / len(todo))
        if not need(text): continue                                    # made meanwhile by another caller
        if PART in text:                                               # voiced part by part, then joined with the breath its punctuation asks for
            parts, a, words = [x.strip() for x in text.split(PART)], [], []
            _synthesize_todo(parts, voice, speed, key, lambda f: None, plainly,
                             lambda t: not key(t).exists() or not key(t).with_suffix(".json").exists() or (groq and _damaged(str(key(t)), key(t).stat().st_mtime)), context)
            for k, x in enumerate(parts):
                b = sf.read(key(x), dtype="float32")[0]
                if k: a.append(np.zeros(int(max(0.05, breath_after(parts[k - 1]) - quiet_edge(a[-1], True) - quiet_edge(b)) * TTS_SR), np.float32))      # with the quiet each part ends and starts with, the pause is the breath
                at = sum(map(len, a)) / TTS_SR; a.append(b); words += [(w, round(at + t, 3)) for w, t in json.loads(key(x).with_suffix(".json").read_text())]
            sf.write(key(text), np.concatenate(a), TTS_SR); key(text).with_suffix(".json").write_text(json.dumps(words)); continue
        if eleven:                                                     # 0.9 is the Studio's calm Kokoro speed: ElevenLabs' natural pace is 1.0
            prev, nxt = (context or {}).get(text, ("", ""))
            a, w = elevenlabs.synthesize(say(text), base[3:], model, pace * speed / 0.9, tone, prev, nxt)
            words = [(_norm_word(x), t) for x, t in w if _norm_word(x)]
            if not len(a): raise elevenlabs.ElevenLabsError("ElevenLabs returned no sound for a sentence.")
        elif google:
            a, w = googlevoice.synthesize(say(text), base[3:], model, pace * speed / 0.9, tone)
            words = [(_norm_word(x), t) for x, t in w if _norm_word(x)]
            if not len(a): raise googlevoice.GoogleVoiceError("Google returned no sound for a sentence.")
        elif groq:
            a, w = groqvoice.synthesize(say(text), base[3:], pace * speed / 0.9, tone)
            words = [(_norm_word(x), t) for x, t in w if _norm_word(x)]
            if not len(a): raise groqvoice.GroqVoiceError("Groq returned no sound for a sentence.")
        else:
            pieces, words, offset = [], [], 0.0
            for r in pipe(say(text), voice=base, speed=speed * pace):
                pieces.append(r.audio.numpy() if hasattr(r.audio, "numpy") else r.audio)
                for t in (getattr(r, "tokens", None) or []):
                    if t.start_ts is not None and _norm_word(t.text): words.append((_norm_word(t.text), offset + t.start_ts))
                offset += len(pieces[-1]) / TTS_SR
            a = np.concatenate(pieces)
            if STRESSED in text: a = lift(a, words, plainly(text))
        if semitones:
            n0 = len(a); a = pitch_shift(a, semitones, TTS_SR); k = len(a) / max(1, n0)
            words = [(w, t * k) for w, t in words]                      # the shifted clip keeps its length, to within a few milliseconds
        _write_clip(key(text), a, words)


# ---------------------------------------------------------------- browser

def open_page(p, html, width=1920):
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    page.goto(html.as_uri(), wait_until="networkidle")
    w, h = page.evaluate("[document.getElementById('stage').offsetWidth, document.getElementById('stage').offsetHeight]")
    page.close()
    page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=width / w)
    page.goto(html.as_uri(), wait_until="networkidle")
    page.evaluate("document.fonts.ready")
    page.add_style_tag(content=PAGE_CSS)
    return browser, page


def measure_page(html, ids, times=None):
    """(how long each slide's graphics take to build, who is on each slide), measured in the page itself."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser, page = open_page(p, html)
        page.evaluate(PAGE_JS, ids)
        if times: page.evaluate("t => __html2mp4.setWordTimes(t)", times)
        spans = page.evaluate("__html2mp4.spans()")
        actors = page.evaluate("__html2mp4.actors()")
        browser.close()
    return spans, actors


def measure_spans(html, ids, times=None): return measure_page(html, ids, times)[0]


# ---------------------------------------------------------------- timeline

ACT_GAP = 0.12                          # a breath after a character's action


TOGETHER_LEAD = 0.45                    # an action that goes with a line starts this much before it: the paw is up as he says hi


def goes_with(sc, ci, acts):
    """Is the last of these actions done while sentence `ci` is said? (A gesture right before the same character's own line, or "while talking".)"""
    from html2mp4.media import TOGETHER
    if not acts or ci >= len(sc["chunks"]): return False
    name, act, how = acts[-1][0], acts[-1][1], (acts[-1][4] if len(acts[-1]) > 4 else "")
    return bool(name) and (sc.get("who") or {}).get(ci) == name and (how == "with" or (how != "first" and act in TOGETHER))


def _acts_before(sc, ci, present, si):
    """The actions due before sentence `ci` of scene `sc` (ci == number of sentences: after the last one). A character that isn't on that
    slide does nothing there."""
    row = (sc.get("acts") or {}).get(ci) or []
    return [a for a in row if not a[0] or present is None or a[0] in (present.get(si) or ())]


def delivery_of(sc, ci): return (sc.get("delivery") or {}).get(ci) or {}


# Inside a line a reader breathes at "!", "?", ":" and the like, for about this long (seconds). The voice on this computer says each sentence of a
# line by itself, with that breath between (see voiced). Everywhere else the voice's own pause decides: a pause it made at one of these marks is
# topped up to the breath when it is too short, and loses its middle when it is far too long. Where it made no pause at all, nothing is added:
# there is no silence to cut in, and a cut in the sound falls inside a word ("too mu- ch"). Only the sound is cut: the words sent to the voice
# don't change, so nothing is voiced again. A [pause] written at the same place is used instead.
BREATHS = (("!", 0.45), ("?", 0.45), ("…", 0.45), ("...", 0.45), (".", 0.4), (":", 0.32), (";", 0.3), ("—", 0.3), ("–", 0.3))
OWN, OVER = 0.12, 0.15                  # a pause the voice made is at least this long (the closure of a "k" or a "t" is shorter); a breath may be this much too long before it is trimmed


def quiet_edge(a, end=False):
    """Seconds of quiet a clip starts with (or ends with): 10 ms steps under 6% of its loud level, which is how a pause is heard in pause_cuts."""
    hop = TTS_SR // 100; k = len(a) // hop
    if not k: return 0.0
    e = np.sqrt((np.asarray(a[:k * hop], np.float32).reshape(k, hop) ** 2).mean(1)); loud = np.where(e >= max(0.004, 0.06 * float(np.percentile(e, 95))))[0]
    return 0.0 if not len(loud) else float(k - 1 - loud[-1] if end else loud[0]) * 0.01


def breath_after(text):
    """The breath a reader takes after these words, from how they end (0.3 s when they end in none of the stops)."""
    bare = re.sub(r"[\"”’')\]\s]+$", "", plain(text))
    return next((s for p, s in BREATHS if bare.endswith(p)), 0.3)


NOT_ENDS = {a.lower() for a in __import__("html2mp4.script", fromlist=["x"]).ABBREVIATIONS}


def breaths(text):
    """[(words said before it, seconds, True)] for the punctuation inside a line that a reader would stop at."""
    words, out = text.split(), []
    for k, w in enumerate(words[:-1], 1):
        bare = re.sub(r"[\"”’')\]]+$", "", w)
        if bare.lower() in NOT_ENDS or re.fullmatch(r"[\d.,:]+", bare): continue                    # "e.g.", "3:30", "2.5"
        secs = next((s for p, s in BREATHS if bare.endswith(p)), 0)
        if secs: out.append((k, secs, True))
    return out


def pauses(sc, ci):
    """The pauses inside sentence `ci`: the ones written in the script, and a breath at each stop that has none ((words before it, seconds, a breath?))."""
    written = [(k, s, False) for k, s in delivery_of(sc, ci).get("at") or ()]
    taken = {k for k, *_ in written}
    return sorted(written + [b for b in breaths(sc["chunks"][ci]) if b[0] not in taken])


def gap_after(sc, ci):
    """The silence after sentence `ci` of a scene. It follows the writing, like a person reading aloud: longer after a question, a
    trailing thought or an exclamation. A [pause] written there is the silence, unless this pause is longer already. (The page's player uses the same rule.)"""
    d = delivery_of(sc, ci)
    t = re.sub(r"[\"”’')\s]+$", "", sc["chunks"][ci])
    base = 0.85 if t.endswith("?") else 0.75 if t.endswith(("...", "…", ":", "—", "–")) else 0.55 if t.endswith("!") else CHUNK_GAP
    nxt = sc["chunks"][ci + 1] if ci + 1 < len(sc["chunks"]) else ""
    if TURN.match(re.sub(r"^\s*(\[[^\]]*\]\s*)+", "", nxt)): base = max(base, 0.7)   # a beat before the story turns: "So…", "But…"
    return max(base, d.get("pause", 0.0))                                              # a written pause lengthens this one, it never shortens it


TURN = re.compile(r"(so|now|but|here's|here is|next|then|and now|okay|ok|alright|meanwhile|finally|in short|the result|the best part|"
                  r"the catch|the twist|which means|that's why|guess what)\b[,!?.…—\s]", re.I)       # (the page's player uses the same list)


def pause_cuts(text, at, a, words, pronounce=None, exact=False):
    """Where a sentence is cut for the pauses written inside it: [(seconds into its clip, pause, words said before it)]. The word after the
    pause is found in the clip's word times (by letters, as a voice may be given "A I" for "AI"), then the cut goes in the middle of the
    silence nearest to it, so no word is clipped. A pause below zero takes that much out of a silence the voice held too long, around the cut.
    `exact`: the word times are measured, not estimated (the voice on this computer). That voice runs "Hey you! Interview…" together with no
    silence at all, so after . ! ? it gets its breath even then: cut at the quietest moment just before the next word, where the times are sure."""
    letters = lambda t: len("".join(_norm_word(w) for w in spoken(t, pronounce).split()))
    total, dur, out, shown = letters(text), len(a) / TTS_SR, [], text.split()
    said = sum(len(w) for w, _ in words); start = taken = 0.0; hop = int(TTS_SR * 0.01)
    level = np.array([float(np.sqrt(np.mean(np.square(a[i:i + hop * 2])))) for i in range(0, max(1, len(a) - hop), hop)])
    quiet = level < max(0.004, 0.06 * float(np.percentile(level, 95)))
    runs, i = [], 0
    while i < len(quiet):
        j = i
        while j < len(quiet) and quiet[j]: j += 1
        if j > i: runs.append((i * 0.01, j * 0.01))
        i = j + 1
    for k, secs, *breath in at:
        if not 0 < k < len(shown) or not secs: continue
        want = letters(" ".join(shown[:k])) / max(1, total)
        n, guess = 0, want * dur
        for w, t in words:
            if n >= want * said - 0.5: guess = t; break
            n += len(w); start = t                                     # when the word before the pause starts
        low = max(start, taken) + 0.05                                 # (taken: where the pause before this one is, changed or not)
        if breath and breath[0]:                                               # a breath: the pause the voice made itself, between the word before and the word after next
            ahead = next((t for w, t in words if t > guess + 0.05), dur)         # (word times can run early or late). None there: nothing is added
            own = [(e - s, (s + e) / 2) for s, e in runs if e - s >= OWN - 1e-6 and s < ahead and e > start + 0.05 and (s + e) / 2 > low and e < dur - 0.05]
            if own:
                gap, mid = max(own); taken = mid; more = secs - gap if gap < secs - 0.08 else min(0.0, secs + OVER - gap)      # too short: topped up. Far too long: less than nothing
                if abs(more) >= 0.02: out.append((round(mid, 3), round(more, 3), k))
            elif exact and re.search(r"[.!?…][\"”’')]*$", shown[k - 1]):              # the voice on this computer ran a sentence into the next: the breath goes in
                lo, hi = int(max(low, guess - 0.12) * 100), int(min(dur - 0.05, guess + 0.01) * 100)
                if lo < hi <= len(level): cut = (lo + int(np.argmin(level[lo:hi]))) * 0.01; out.append((round(cut, 3), secs, k)); taken = cut
            continue
        near = [(min(e - s, 0.5) - 1.5 * max(0, s - guess, guess - e), (s + e) / 2) for s, e in runs
                if max(0, s - guess, guess - e) < 0.6 and e - s >= 0.03 and (s + e) / 2 > low and e < dur - 0.05]
        if near: cut = max(near)[1]
        else:                                                          # no silence there: the quietest moment just before the word
            lo, hi = int(max(low, guess - 0.15) * 100), int(min(dur - 0.05, guess + 0.05) * 100)
            if hi <= lo: continue
            cut = (lo + int(np.argmin(level[lo:hi]))) * 0.01 if hi <= len(level) else guess
        if low < cut < dur - 0.02: out.append((round(cut, 3), secs, k)); taken = cut
    return out


def _faded(a, end=False, ms=8):
    """A piece of a clip with its cut edge eased in (or out) over a few milliseconds: a cut that lands in sound must not click."""
    a, n = np.array(a, np.float32), min(len(a), int(TTS_SR * ms / 1000))
    if not n: return a
    ramp = np.linspace(0, 1, n, dtype=np.float32)
    if end: a[-n:] *= ramp[::-1]
    else: a[:n] *= ramp
    return a


def sentence_cuts(scenes, audio, times, pronounce=None, voice=None):
    """pause_cuts for every sentence that has a pause inside it: {(scene, sentence): [...]}. `voice`: the narrator's.
    An online voice (Groq, ElevenLabs, Google) reads the whole line and pauses at its punctuation by itself: its sound is used as it made it, and only
    a pause written in the script is added. The voice on this computer runs sentences together, so it also gets a breath at each stop (its word times
    are measured, see pause_cuts)."""
    local = lambda sc, ci: cloudvoice.engine(split_voice((sc.get("voices") or {}).get(ci, voice or "gq:"))[0]) == "kokoro"
    marks = lambda sc, ci: pauses(sc, ci) if local(sc, ci) else [p for p in pauses(sc, ci) if not p[2]]          # (p[2]: an automatic breath)
    return {(si, ci): pause_cuts(text, marks(sc, ci), audio[si][ci], ((times or [[]] * len(scenes))[si] or [[]] * len(sc["chunks"]))[ci], pronounce, local(sc, ci))
            for si, sc in enumerate(scenes) for ci, text in enumerate(sc["chunks"]) if marks(sc, ci)}


def piece_words(scenes, said, cuts=None):
    """The word times of every clip build_timeline makes, in its order: a sentence with a pause added inside it is several clips, each with its own words
    (seconds from its start). A pause that was shortened (below zero) makes no new clip: the words after it are that much earlier."""
    out = []
    for si, sc in enumerate(scenes):
        for ci in range(len(sc["chunks"])):
            ws, cs, lo = ((said or [[]] * len(scenes))[si] or [[]] * len(sc["chunks"]))[ci], list((cuts or {}).get((si, ci)) or ()), 0.0
            for hi in [at for at, secs, *_ in cs if secs >= 0] + [1e9]:
                out.append([(w, round(max(0.0, x - lo + sum(s for at, s, *_ in cs if s < 0 and lo <= at <= x + 0.02)), 3)) for w, x in ws if lo - 0.02 <= x < hi - 0.02]); lo = hi
    return out


def opens_early(scenes):
    """Is a sentence the very first thing in the video (no action, beat or written pause ahead of it)? Then its slide can come up before the first word."""
    sc = scenes[0] if scenes else {}
    return bool(sc.get("chunks")) and not (sc.get("acts") or {}).get(0) and not delivery_of(sc, 0).get("before")


def build_timeline(scenes, audio, spans, hold=0.0, present=None, acts_out=None, cuts=None, lead=PRE_ROLL, early=0.0):
    """`hold`: extra seconds each finished slide stays up (a slide's own `hold` wins), so the last graphic can be taken in.
    A character's action is a beat of its own between two sentences. `present` ({scene index: {names on that slide}}) lets actions of a
    character that isn't on its slide be skipped; `acts_out`, when given, receives (start, end, name, action, kind) for each action played.
    `cuts` (sentence_cuts): a sentence with a pause inside it becomes several clips, so the mouth, the captions and the music wait with it.
    `lead`: seconds before the first word. `early`: the first slide comes up this long before its first sentence is said (only when that sentence is
    the very first thing; whoever passes it also moves that sentence's word times back by as much, so a picture timed to a word stays on its word)."""
    t, events, clips, gap = lead, [], [], CHUNK_GAP
    for si, sc in enumerate(scenes):
        visual_end, opened, nb = 0, False, 0                                # nb: how many of the slide's show / hide / highlight beats have happened
        def beat(ci, act, secs):
            nonlocal t, nb, visual_end, opened
            if ci == 0 and not opened: events.append((max(0.0, t - VISUAL_LEAD), si, 0)); opened = True             # the slide is up, with its heading
            if not act.startswith("wait:"):
                nb += 1; events.append((t, si, max(0, ci - 1), nb)); visual_end = max(visual_end, t + 1.2 + SETTLE_HOLD)
            t += secs
        for ci, text in enumerate(sc["chunks"]):
            todo = _acts_before(sc, ci, present, si); along = todo[-1] if goes_with(sc, ci, todo) else None; ends = 0.0
            for k, (name, act, kind, secs, *_) in enumerate(todo):                  # (_: how it goes with the line: with, first or along)
                if not name: beat(ci, act, secs); continue
                if ci == 0 and not opened and not (_ and _[0] == "along"): events.append((max(0.0, t - VISUAL_LEAD), si, -1)); opened = True       # the slide appears with its characters
                if acts_out is not None: acts_out.append((t, t + secs, name, act, kind))
                if _ and _[0] == "along": continue                              # a companion's reaction: under the narration, nothing waits
                if along and k == len(todo) - 1: ends = t + secs; t += TOGETHER_LEAD; continue
                t += secs + ACT_GAP
            a = audio[si][ci]
            before = delivery_of(sc, ci).get("before", 0.0)
            if before and ci == 0 and not opened: events.append((max(0.0, t - VISUAL_LEAD), si, -1)); opened = True   # the slide is up while it waits
            t += before
            ev = max(0.0, t - VISUAL_LEAD)
            if early and not events: ev = max(0.0, ev - early)                      # the opening: the slide is up, then the voice
            if events and ev < events[-1][0]: ev = events[-1][0]
            events.append((ev, si, ci, nb) if nb else (ev, si, ci))
            who, cut, shown, done, said = (sc.get("who") or {}).get(ci, ""), (cuts or {}).get((si, ci)) or [], text.split(), 0, 0     # who says it ("" = the narrator)
            kept = []                                                               # (what is left of a piece whose pauses were held too long)
            for at, secs, k in cut:
                n, less = int(at * TTS_SR), int(max(0.0, -secs) * TTS_SR / 2)
                if secs < 0: kept.append(a[done:max(done, n - less)]); done = n + less; continue      # the middle of that silence is left out; the words carry on as one clip, one caption
                piece = np.concatenate([*kept, a[done:n]]); kept = []; clips.append((t, _faded(piece, end=True), " ".join(shown[said:k]), who))
                t += len(piece) / TTS_SR + secs; done, said = n, k; a = np.concatenate([a[:n], _faded(a[n:])])
            a = np.concatenate([*kept, a[done:]]); clips.append((t, a, " ".join(shown[said:]) if said else text, who))
            visual_end = max(visual_end, ev + spans[si].get(str(ci), 0) + SETTLE_HOLD)
            gap = gap_after(sc, ci)
            t = max(t + len(a) / TTS_SR + gap, ends + ACT_GAP if ends else 0)
        for name, act, kind, secs, *_ in _acts_before(sc, len(sc["chunks"]), present, si):
            if not name: beat(len(sc["chunks"]), act, secs); continue
            if acts_out is not None: acts_out.append((t, t + secs, name, act, kind))
            t += secs + ACT_GAP
        t = max(t + (SCENE_GAP if si + 1 < len(scenes) else 0), visual_end) + float(sc.get("hold", hold))       # the next slide waits for the pause and for the last graphic to settle, whichever is later (not one after the other)
    return events, clips, t - gap + END_HOLD + FADE_OUT


# ---------------------------------------------------------------- video

def x264(crf, fast=False, threads=0):
    # High profile 4:2:0 = plays everywhere (browsers, LMSs, phones). Tuned for flat graphics and smooth gradients.
    return ["-c:v", "libx264", "-preset", "veryfast" if fast else "slow", "-tune", "animation", "-crf", str(crf),
            "-profile:v", "high", "-pix_fmt", "yuv420p", "-x264-params", "aq-mode=3",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-threads", str(threads)]


PAGE_JS = PAGE_JS.replace("/*h2m:motion-here*/", _compose.MOTION_JS.strip())


def _jaws(page):
    try:
        from html2mp4 import media
        return media.page_jaws(page)
    except Exception: return {}                                                   # noqa: BLE001 — without it the mouth keeps its fixed loop


def mouth_levels(a, sr=TTS_SR, fps=None):
    """How open the mouth should be at every video frame of a sentence, 0 to 1, from the voice itself: the loudness of each moment,
    gated so the mouth shuts in pauses and between words, scaled to the sentence's own peaks, and eased so it opens fast and closes a
    little slower (as a jaw does). The mouth then follows the syllables instead of running a fixed loop."""
    fps = fps or FPS
    a = np.abs(np.asarray(a, dtype=np.float32))
    n = int(len(a) / sr * fps) + 1
    if not len(a) or not a.max(): return [0.0] * n
    hop, win = sr / fps, int(sr * 0.045)
    def rms_at(i):
        seg = a[max(0, int(i * hop - win / 2)):int(i * hop + win / 2) + 1]
        return float(np.sqrt(np.mean(np.square(seg)))) if len(seg) else 0.0
    rms = np.array([rms_at(i) for i in range(n)])
    peak = float(np.percentile(rms, 95)) or 1.0
    x = np.clip(rms / peak, 0, 1.2)
    x = np.where(x < 0.12, 0.0, np.clip((x - 0.12) / 0.88, 0, 1) ** 0.7)       # shut below a breath, then a gentle curve
    out, cur = [], 0.0
    for v in x:                                                                 # attack fast, release slower
        cur = v if v > cur else cur + (v - cur) * 0.55
        out.append(round(float(min(1.0, cur)), 2))
    return out


MOUTH_HOLD = 3                          # video frames a mouth position lasts: ten a second, as cartoons are drawn. Every frame would make the tail twitch


def mouth_path(levels, jaw):
    """Which talking picture to show at every video frame of a sentence, from how open the mouth should be and how open it is in each picture.
    The pictures are neighbours in time, so the mouth travels through them one at a time (two when it has far to go) instead of jumping: it
    opens and shuts like the filmed one did, at the video's full frame rate, and the tail and ears move smoothly with it."""
    runs, run = [], []
    for k, v in enumerate([*jaw, -1]):
        if v >= 0: run.append(k)
        elif run: runs.append(run); run = []
    if not runs: return None
    run = max(runs, key=lambda r: (round(max(jaw[k] for k in r) - min(jaw[k] for k in r), 1), len(r)))
    if len(run) < 2: return None
    at, out, way = min(run, key=lambda k: jaw[k]), [], 1
    for i in range(len(levels)):
        k = i // MOUTH_HOLD * MOUTH_HOLD; want = max(levels[k:k + MOUTH_HOLD])
        goal = min(run, key=lambda f: (round(abs(jaw[f] - want), 1), abs(f - at))); far = goal - at
        if not far and i % 2:                                      # the mouth is where it should be: drift on through pictures with the same mouth, so the rest of him keeps moving
            same = lambda f: f in run and abs(jaw[f] - jaw[at]) <= 0.15
            if not same(at + way): way = -way
            if same(at + way): far = way
        elif far: way = 1 if far > 0 else -1
        at += max(-2, min(2, far)) if abs(far) > 3 else max(-1, min(1, far))
        out.append(at)
    return out


def speaker_jaws(jaws): return {j["speaker"]: j["jaw"] for j in (jaws or {}).values() if j.get("speaker") and j["jaw"] and j["free"]}


def mouth_at(mouth, t):
    """(how open the mouth is at second `t`, since when), from [(sentence start, levels per frame)]; (None, None) between sentences. Each
    position is the widest of its few frames, so a short syllable isn't missed."""
    for m0, lv, *_ in mouth:
        if m0 <= t < m0 + len(lv) / FPS:
            k = min(len(lv) - 1, int((t - m0) * FPS + 1e-6)) // MOUTH_HOLD * MOUTH_HOLD
            return max(lv[k:k + MOUTH_HOLD]), round(m0 + k / FPS, 4)
    return None, None


def fade_at(f, nframes, fade_out):
    """How far the ending fade is at frame `f`: None before it starts, then 0.0 up to 1.0 on the very last frame (only the background is left)."""
    k = int(round(fade_out * FPS))
    return None if k < 2 or f < nframes - k else min(1.0, (f - (nframes - k)) / (k - 1))


def render_segment(job):
    html, ids, events, f0, f1, total, out, q, (width, height), crf, fast, stop, threads, nice, pause, times, speech, acts, mouth, jaws, burn, fade_out = job
    if nice: os.nice(nice)              # background renders yield the CPU to interactive work (previews)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser, page = open_page(p, pathlib.Path(html), width)
        page.evaluate(PAGE_JS, ids)
        if times: page.evaluate("t => __html2mp4.setWordTimes(t)", times)
        if jaws: page.evaluate("j => __html2mp4.setJaws(j)", jaws)
        page.evaluate("__html2mp4.reset()")
        cdp = page.context.new_cdp_session(page)
        vw, vh = page.viewport_size["width"], page.viewport_size["height"]
        clip = {"x": 0, "y": 0, "width": vw, "height": vh, "scale": width / vw}
        ff = subprocess.Popen([FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "image2pipe", "-framerate", str(FPS), "-c:v", "png", "-i", "-",
            "-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=lanczos+accurate_rnd+full_chroma_int+full_chroma_inp",
            *x264(crf, fast, threads), out],
            stdin=subprocess.PIPE)
        ei, shown = 0, None
        for f in range(f0, f1):
            if stop is not None and stop.is_set(): break
            while pause is not None and pause.is_set() and not stop.is_set(): time.sleep(0.2)
            t = f / FPS
            while ei < len(events) and events[ei][0] <= t:
                et, si, ci, nb = (*events[ei], 0)[:4]
                page.evaluate(f"__html2mp4.show({si},{ci},{et},{nb})"); ei += 1
            if burn:
                words = next((x for a, b, x in burn if a <= t < b), "")
                if words != shown: page.evaluate("w => __html2mp4.caption(w)", words); shown = words
            who = next((w for a, b, w in speech if a <= t < b), None)
            act = next(([n, k, kind, round(t - st, 4), round(en - st, 4)] for st, en, n, k, kind in acts if st <= t < en), None)
            level, at = mouth_at(mouth, t) if who is not None else (None, None)
            pose = next((x[2][min(len(x[2]) - 1, int((t - x[0]) * FPS + 1e-6))] for x in mouth if len(x) > 2 and x[2] and x[0] <= t < x[0] + len(x[1]) / FPS), None) if who else None
            page.evaluate(f"__html2mp4.frame({t}, {json.dumps(who)}, {json.dumps(act)}, {json.dumps(level)}, {json.dumps(at)}, {json.dumps(pose)})")
            if (o := fade_at(f, int(round(total * FPS)), fade_out)) is not None: page.evaluate(f"__html2mp4.leave({o:.4f})")
            # CDP ignores the emulated device scale unless the clip carries it explicitly
            shot = cdp.send("Page.captureScreenshot", {"format": "png", "optimizeForSpeed": True, "clip": clip})
            import base64; png = base64.b64decode(shot["data"])
            if f == f0:                                                # PNG IHDR holds width/height
                size = (int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big"))
                if size != (width, height): raise RuntimeError(f"captured frames are {size}, expected {(width, height)}")
            ff.stdin.write(png)
            if q is not None and (f - f0) % 10 == 9: q.put(10)
        ff.stdin.close(); ff.wait(); browser.close()
    return out


def render_video(html, ids, events, total, work, workers, progress=lambda f: None, size=(1920, 1080), crf=CRF, fast=False,
                 cancel=None, nice=0, pausable=False, times=None, speech=(), acts=(), mouth=(), jaws=None, burn=None, fade_out=0.0):
    """`speech`: [(start, end, who)] seconds when someone is speaking ("" = the narrator, or the speaker's name): a talking
    character moves only then (a character that is a named speaker only while that speaker talks).
    `fade_out`: the picture fades to the slide background over the last seconds."""
    nframes = int(round(total * FPS)); speech = [(round(x[0], 3), round(x[1], 3), x[2] if len(x) > 2 else "") for x in speech]
    acts = [(round(a, 3), round(b, 3), n, k, kind) for a, b, n, k, kind in acts]
    mouth = [(round(x[0], 3), *x[1:]) for x in mouth]               # when each sentence starts, and how open the mouth is at each frame of it
    key = hashlib.sha256(json.dumps([RENDER_VERSION, html.read_text(), ids, events, nframes, FPS, size, crf, fast, times, speech, acts, mouth, jaws, burn, fade_out]).encode()).hexdigest()
    # each timing (each narrator voice, pace…) keeps its own render, so switching back to an earlier voice reuses its picture
    video = work / f"video-{key[:16]}.mp4"
    if video.exists():
        log("video unchanged — reusing cached render"); os.utime(video); return video
    workers = max(1, min(workers, nframes // (FPS * 3)))
    bounds = np.linspace(0, nframes, workers + 1).astype(int)
    segdir = work / "segments"; shutil.rmtree(segdir, ignore_errors=True); segdir.mkdir(parents=True)
    log(f"rendering {nframes} frames ({total:.1f}s) at {size[0]}x{size[1]}@{FPS} on {workers} worker(s)")
    t0 = time.time()
    threads = max(1, (os.cpu_count() or 4) // workers)          # each encoder gets its share; no oversubscription
    import multiprocessing, queue
    with multiprocessing.Manager() as mgr, ProcessPoolExecutor(workers) as ex:
        q, stop, pause = mgr.Queue(), mgr.Event(), mgr.Event()
        futures = [ex.submit(render_segment, (str(html), ids, events, int(bounds[i]), int(bounds[i + 1]), total,
                                              str(segdir / f"{i:03}.mp4"), q, size, crf, fast, stop, threads, nice,
                                              pause if pausable else None, times, speech, acts, mouth, jaws, burn, fade_out))
                   for i in range(workers)]
        done = 0
        while not all(f.done() for f in futures):
            if cancel is not None and cancel.is_set(): stop.set()
            if pausable: pause.set() if RENDER_PAUSE.is_set() else pause.clear()
            try: done += q.get(timeout=0.3); progress(min(1, done / nframes))
            except queue.Empty: pass
        segs = [f.result() for f in futures]
    if cancel is not None and cancel.is_set():
        shutil.rmtree(segdir, ignore_errors=True)
        raise Cancelled()
    log(f"frames rendered in {time.time() - t0:.0f}s")
    (segdir / "list.txt").write_text("".join(f"file '{s}'\n" for s in segs))
    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", segdir / "list.txt", "-c", "copy", video])
    shutil.rmtree(segdir)
    for old in sorted(work.glob("video-*.mp4"), key=lambda f: f.stat().st_mtime)[:-KEEP_RENDERS]: old.unlink(missing_ok=True)
    for old in (work / "video.mp4", work / "video.key"): old.unlink(missing_ok=True)     # the single render kept before
    return video


KEEP_RENDERS = 4                                    # renders kept per module (a few voices to switch between), the oldest go first


# ---------------------------------------------------------------- audio

def resolve_music(arg):
    if not arg or arg == "none": return None
    if arg in music_beds.STYLES: return music_beds.ensure(arg, CACHE / "music")
    p = pathlib.Path(arg).expanduser()
    if not p.exists(): raise ConversionError(f"Music '{arg}' not found — use {', '.join(music_beds.STYLES)}, none, or an audio file.")
    return p


VOICE_LUFS, OUT_LUFS, PEAK = -19.0, -16.0, 0.8     # the voice on its own (one channel: -16 from two speakers); the finished mix, the usual level for web video; no sample goes over
DUCK_LEAD, DUCK_DOWN, DUCK_UP, LIFT = 0.4, 0.12, 0.7, 8.0   # the music is down this long before a word, gets there this fast, comes back this slowly, by this many dB


def master_audio(clips, total, music, music_level, work, music_out=MUSIC_OUT):
    """The finished sound: the voice at one fixed gain, the music under it, the whole at web loudness. Every gain is measured once and then applied
    as it is (nothing rides the level while it plays, so a stressed word stays stressed); a limiter only catches the odd peak."""
    mix = np.zeros(int((total + 1) * TTS_SR), dtype=np.float32)
    for t, a, *_ in clips:
        i = int(round(t * TTS_SR)); seg = mix[i:i + len(a)]; seg += a[:len(seg)]
    sf.write(work / "voice_raw.wav", mix[: int(total * TTS_SR)], TTS_SR)
    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", work / "voice_raw.wav", "-af",
         f"highpass=f=70,acompressor=threshold=-21dB:ratio=2.2:attack=8:release=120,aresample={SR}:filter_type=kaiser:filter_size=64",
         "-ar", SR, "-c:a", "pcm_f32le", work / "voice_even.wav"])
    voice, _ = sf.read(work / "voice_even.wav", dtype="float32"); n = len(voice)
    loud = loudness(voice, SR)
    if loud is not None: voice *= np.float32(10 ** ((VOICE_LUFS - loud) / 20))
    k = min(n, int(FADE_OUT * SR)); voice[n - k:] *= np.linspace(1, 0, k, dtype=np.float32)       # (only a preview stops while someone is speaking)
    sf.write(work / "voice.wav", voice, SR, subtype="FLOAT")
    out = np.repeat(voice[:, None], 2, axis=1)
    if music is not None:
        last = max((t + len(a) / TTS_SR for t, a, *_ in clips), default=0.0)
        music_out = max(FADE_OUT, min(music_out, total - last))      # never under the last word: the music leaves in the time that is really left
        log(f"mixing music bed '{music.name}' ({music_level} dB under the voice, auto-ducked)")
        # cut the music's rumble (standard under narration): leaves room for the voice and keeps the music audible on laptop and phone
        # speakers; the kick and bass keep their punch above 90 Hz
        raw = run([FFMPEG, "-hide_banner", "-loglevel", "error", "-stream_loop", "-1", "-i", music,
                   "-t", f"{n / SR:.3f}", "-af", "highpass=f=90:poles=2", "-ac", 2, "-ar", SR, "-f", "f32le", "-"],
                  capture_output=True).stdout
        bed = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2)[:n]
        bed = np.pad(bed, ((0, n - len(bed)), (0, 0)))
        bed = bed * 10 ** ((VOICE_LUFS - (loudness(bed, SR) or VOICE_LUFS)) / 20)
        # ducking: the music sits `music_level` dB under the voice while it speaks. It is fully down just before each word (it starts 0.4 s ahead
        # and gets there fast), and in every silence it comes back up toward 8 dB more at one slow rate, so a longer pause simply gets further:
        # nothing in a breath, the energy back between ideas, and the floor to itself before the first word and after the last
        hop = SR // 100
        speaking = np.zeros(n // hop + 1)
        for t, a, *_ in clips:
            speaking[max(0, int((t - DUCK_LEAD) * 100)): int((t + len(a) / TTS_SR + 0.3) * 100)] = 1
        target = np.where(speaking > 0, -music_level, -music_level + LIFT)
        g, cur = np.empty_like(target), target[0]
        for i, x in enumerate(target):
            cur += (x - cur) * (1 - np.exp(-1 / (100 * (DUCK_DOWN if x < cur else DUCK_UP))))
            g[i] = cur
        secs = np.arange(n) / SR
        gain = 10 ** (np.interp(secs * 100, np.arange(len(g)), g) / 20) * np.clip(secs / MUSIC_IN, 0, 1)
        gain *= np.cos(np.clip((secs - (n / SR - music_out)) / music_out, 0, 1) * np.pi / 2) ** 2      # the music leaves on a slow curve: no swell and drop
        # while the voice speaks, pull the music's 1-4 kHz back a further ~6 dB: that is where the consonants that make speech clear live,
        # so busy music (hats, claps, chord stabs) can be lively without covering a word. A zero-phase band subtracted = a clean dip.
        from scipy.signal import butter, sosfiltfilt
        presence = sosfiltfilt(butter(2, [1000, 4000], "bandpass", fs=SR, output="sos"), bed, axis=0).astype(np.float32)
        sp = np.interp(secs * 100, np.arange(len(speaking)), np.convolve(speaking, np.ones(20) / 20, "same"))
        out = out + ((bed - (0.5 * sp)[:, None] * presence) * gain[:, None]).astype(np.float32)
    sf.write(work / "mix_raw.wav", out, SR, subtype="FLOAT")
    loud = loudness(out, SR); final = work / "final.wav"
    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", work / "mix_raw.wav", "-af",
         f"volume={OUT_LUFS - loud if loud is not None else 0.0:.2f}dB,alimiter=limit={PEAK}:level=false", "-ar", SR, final])
    return final


# ---------------------------------------------------------------- captions

MIN_CUE, MAX_CPS, LINE, LINGER, RUN_GAP = 1.0, 20.0, 42, 0.5, 0.6     # a caption: up for a second at least, 20 letters a second at most, 42 letters a line, half a second
                                                                   # after its last word; one too quick to read joins its neighbour, but never across a silence longer than RUN_GAP
SMALL = set("a an the of to in on at by for with from and or but so as if is are was were be its our your their his her my this that these those which who than into".split())   # a line never ends on one of these
_STOP = re.compile(r"[,.;:!?…—–][\"”’')\]]*$")


def _quiet(a):
    """[(start, end)] in seconds of every quiet stretch of a clip (measured as pause_cuts does)."""
    hop = int(TTS_SR * 0.01); level = np.array([float(np.sqrt(np.mean(np.square(a[i:i + hop * 2])))) for i in range(0, max(1, len(a) - hop), hop)])
    quiet, runs, i = level < max(0.004, 0.06 * float(np.percentile(level, 95))), [], 0
    while i < len(quiet):
        j = i
        while j < len(quiet) and quiet[j]: j += 1
        if j > i: runs.append((i * 0.01, j * 0.01))
        i = j + 1
    return runs


def _word_starts(text, a, words=None):
    """[(the voice stops before it, it starts)] for every word of a voiced piece, in seconds from the piece's start. The clip's word times say roughly where
    (found by letters, as a voice may be given "A I" for "AI"); without them it is the share of letters said so far. After punctuation, the silence the voice
    really left there decides, since word times can be half a second out around a pause."""
    shown, dur = text.split(), len(a) / TTS_SR; n = lambda ws: sum(len(_norm_word(w)) for w in ws)
    total, said, runs, out = max(1, n(shown)), sum(len(w) for w, _ in words or ()), _quiet(a), [(0.0, 0.0)]
    for k in range(1, len(shown)):
        want = n(shown[:k]) / total; guess, acc = want * dur, 0
        for w, t in words or ():
            if acc >= want * said - 0.5: guess = min(max(t, 0.0), dur); break
            acc += len(w)
        near = [(min(e - s, 0.5) - 1.5 * max(0, s - guess, guess - e), s, e) for s, e in runs if e - s >= 0.08 and max(0, s - guess, guess - e) < 0.5 and s > 0.05 and e < dur - 0.02]
        s, e = max(near)[1:] if near and _STOP.search(shown[k - 1]) else (guess, guess)
        out.append((max(s, out[-1][1]), max(e, out[-1][1])))                                # (never back in time)
    return out


def best_break(words, limit=LINE):
    """How many of a caption's words go on its first line (0: it can't be two lines of `limit` letters). Near the middle, rather after punctuation, never
    leaving a small word ("with", "the") at the end of a line or a dash at the start of one."""
    best = (1e9, 0)
    for k in range(1, len(words)):
        left, right = len(" ".join(words[:k])), len(" ".join(words[k:]))
        if left > limit or right > limit: continue
        cost = abs(left - right) / 2 - (8 if _STOP.search(words[k - 1]) else 0) + (14 if _norm_word(words[k - 1]) in SMALL else 0) - (4 if _norm_word(words[k]) in SMALL else 0) + (30 if re.match(r"[—–-]+$", words[k]) else 0)
        best = min(best, (cost, k))
    return best[1]


def _fits(text): return len(text) <= LINE or bool(best_break(text.split()))


def caption_cues(clips, words=None, names=True):
    """[(start, end, text of at most two lines)] for everything said. A caption is a thought, not a piece of sound: it starts on its first word (the clip's
    word times `words`, one list for each clip, and the silences in it say when), stays a second at least and half a second after its last word, and one too
    quick to read is shown with its neighbour. With more than one voice in the video, a character's first caption of each turn starts with its name."""
    cues, several = [], len({(c[3] if len(c) > 3 else "") for c in clips}) > 1          # a cue: [start, voice stops, words, who, may join the one before, a turn starts, word times]
    label = lambda c: f"{c[3]}: " if names and several and c[3] and c[5] else ""
    text = lambda *cs: label(cs[0]) + " ".join(w for c in cs for w in c[2])
    quick = lambda c, until: until - c[0] < MIN_CUE or len(text(c)) / max(0.01, until - c[0]) > MAX_CPS
    def parts(c):                                                         # a thought too long for one caption: two (and again), each starting on its own word
        if _fits(text(c)) or len(c[2]) < 2: return [c]
        k = best_break(c[2], 10 ** 6)
        return parts([c[0], c[6][k][0], c[2][:k], c[3], c[4], c[5], c[6][:k]]) + parts([c[6][k][1], c[1], c[2][k:], c[3], True, False, c[6][k:]])
    for i, (t, a, said, *who) in enumerate(clips):
        who, shown, dur, prev = (who[0] if who else ""), said.split(), len(a) / TTS_SR, clips[i - 1] if i else None
        if not shown: continue
        at = [(t + s, t + e) for s, e in _word_starts(said, a, (words or [None] * len(clips))[i])]
        joins = bool(prev) and (prev[3] if len(prev) > 3 else "") == who and t - (prev[0] + len(prev[1]) / TTS_SR) <= RUN_GAP
        stops = sorted({k for k, *_ in breaths(said)} | {k for k in range(1, len(shown)) if shown[k - 1].endswith(",") and at[k][1] - at[k][0] >= 0.35
                        and min(len(" ".join(shown[:k])), len(" ".join(shown[k:]))) >= 15})     # a comma the voice really stopped at, with a phrase either side
        for k0, k1 in zip([0, *stops], [*stops, len(shown)]):
            turn = not cues or cues[-1][3] != who
            for c in parts([at[k0][1], at[k1][0] if k1 < len(shown) else t + dur, shown[k0:k1], who, joins if k0 == 0 else True, turn, at[k0:k1]]):
                last = cues[-1] if cues else None
                if last and c[4] and _fits(text(last, c)) and (quick(last, c[0]) or (last[2][-1].endswith(":") and len(text(last, c)) <= LINE)):
                    last[1] = c[1]; last[2] = last[2] + c[2]; last[6] = last[6] + c[6]                         # too quick, or "Step one:" with what it introduces
                else: cues.append(c)
    until = lambda i: min(cues[i + 1][0] if i + 1 < len(cues) else 1e9, max(cues[i][1] + LINGER, cues[i][0] + MIN_CUE))
    for i in range(len(cues) - 1, 0, -1):                                 # still too quick (the last of its line): shown with the one before
        if quick(cues[i], until(i)) and cues[i][4] and _fits(text(cues[i - 1], cues[i])):
            cues[i - 1][1] = cues[i][1]; cues[i - 1][2] = cues[i - 1][2] + cues[i][2]; cues[i - 1][6] = cues[i - 1][6] + cues[i][6]; del cues[i]
    for i in range(1, len(cues)): cues[i][0] = max(cues[i][0], cues[i - 1][0] + 0.3)          # (two that would start together: one after the other)
    out = []
    for i, c in enumerate(cues):
        nxt, e, ws = cues[i + 1][0] if i + 1 < len(cues) else 1e9, until(i), text(c).split()
        k = best_break(ws) if len(" ".join(ws)) > LINE else 0
        out.append((round(c[0], 3), round(nxt if nxt - e < 0.5 else e, 3), " ".join(ws[:k]) + "\n" + " ".join(ws[k:]) if k else " ".join(ws)))    # (no blink between two captions)
    return out


def burned_cues(clips, words=None):
    """The captions for printing into the picture: the same ones."""
    return caption_cues(clips, words)


def captions(clips, srt, vtt, words=None):
    cues = caption_cues(clips, words)

    def ts(x, sep):
        ms = int(round(x * 1000)); return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02}{sep}{ms % 1000:03}"
    srt.write_text("".join(f"{i}\n{ts(a, ',')} --> {ts(b, ',')}\n{x}\n\n" for i, (a, b, x) in enumerate(cues, 1)))
    vtt.write_text("WEBVTT\n\n" + "".join(f"{ts(a, '.')} --> {ts(b, '.')}\n{x}\n\n" for a, b, x in cues))


# ---------------------------------------------------------------- convert

VOICES = {   # curated Kokoro voices: id -> (name, description)
    "af_heart":   ("Heart",   "Warm and friendly · US female"),
    "af_bella":   ("Bella",   "Bright and upbeat · US female"),
    "am_michael": ("Michael", "Calm and assured · US male"),
    "am_fenrir":  ("Fenrir",  "Deep and steady · US male"),
    "bf_emma":    ("Emma",    "Clear and polished · UK female"),
    "bm_george":  ("George",  "Measured and classic · UK male"),
}
CHARACTER_VOICES = {   # preset id -> (name, description, base voice, semitones up, pace): voices made for a character (the first is the default)
    "male":     ("Male",     "A natural adult male voice, as recorded · no lift", "am_michael", 0, 1.0),
    "puppy":    ("Puppy",    "Bright, quick and playful · a young boyish voice", "am_puck", 6, 1.10),
    "pup-high": ("Pup High", "Higher and zippier than Puppy", "am_puck", 8, 1.12),
    "buddy":    ("Buddy",    "Friendly and bright · a lighter, warmer lift", "am_michael", 6, 1.08),
    "sunny":    ("Sunny",    "Bright and upbeat · US female", "af_bella", 0, 1.12),
}
KOKORO_NAMES = {n: f"{p}_{n}" for p, names in {"af": "alloy aoede bella heart jessica kore nicole nova river sarah sky", "am": "adam echo eric fenrir liam michael onyx puck santa",
                                               "bf": "alice emma isabella lily", "bm": "daniel fable george lewis"}.items() for n in names.split()}


def join_voice(base, pitch=0.0, pace=1.0):
    """A voice spec: the base Kokoro voice alone, or 'base|semitones|pace' when the voice is lifted or sped up."""
    return base if abs(pitch) < 1e-9 and abs(pace - 1) < 1e-9 else f"{base}|{pitch:g}|{pace:g}"


def split_voice(spec):
    """(base voice, semitones, pace) of a voice spec. The base is a Kokoro voice ('af_heart') or an ElevenLabs one ('el:<voice id>')."""
    base, *rest = str(spec).split("|")
    return base, float(rest[0]) if rest and rest[0] else 0.0, float(rest[1]) if len(rest) > 1 and rest[1] else 1.0


def voice_tone(spec):
    """The tone a sentence is said in ('excited', ...), carried as a fourth part of the voice spec: 'base|semitones|pace|excited+warm'."""
    parts = str(spec).split("|")
    return [t for t in parts[3].split("+") if t] if len(parts) > 3 else []


def with_delivery(spec, pace=1.0, tone=()):
    """A voice spec for one sentence said at `pace` times the voice's own pace, in `tone`. Kokoro can't act on a tone, so its clips
    ignore it (and are shared with the same sentence said plainly)."""
    base, st, p = split_voice(spec)
    p = round(p * float(pace or 1.0), 4)
    tone = [t for t in (tone or ()) if t] if cloudvoice.online(base) else []
    if tone: return f"{base}|{st:g}|{p:g}|{'+'.join(tone)}"
    return join_voice(base, st, p)


def voice_spec(text):
    """What a person calls a voice ('Puppy', 'Puck', 'am_puck', 'bella') -> its voice spec, or None if there is no such voice."""
    if (text or "").strip().startswith(cloudvoice.PREFIXES): return text.strip()   # an online voice: ElevenLabs by id, Google and Groq by name
    t = re.sub(r"\s+", " ", (text or "").strip().lower())
    if not t: return None
    for pid, (name, _d, base, st, pace) in CHARACTER_VOICES.items():
        if t in (pid, name.lower(), name.lower().replace(" ", "-")): return join_voice(base, st, pace)
    for vid, (name, _d) in VOICES.items():
        if t in (vid, name.lower()): return vid
    if t in KOKORO_NAMES: return KOKORO_NAMES[t]
    return t if re.fullmatch(r"[ab][mf]_[a-z]+", t) else None


def pitch_shift(audio, semitones, sr=24000):
    """A voice lifted (or lowered) by `semitones` without changing its length. Formants move with the pitch, so a lifted voice sounds
    smaller and younger: right for a character, and a few semitones stay natural."""
    if not semitones: return audio
    r = 2 ** (max(-12.0, min(12.0, float(semitones))) / 12)
    flt = f"asetrate={sr}*{r:.6f},aresample={sr},atempo={1 / r:.6f}"
    out = subprocess.run([FFMPEG, "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-", "-af", flt, "-f", "f32le", "-ar", str(sr), "-ac", "1", "-"],
                         input=np.asarray(audio, "<f4").tobytes(), capture_output=True, check=True).stdout
    return np.frombuffer(out, "<f4").copy()

# share of the overall progress bar each step takes (rendering frames dominates)
STEPS = [("voice", "Recording the voiceover", 0.14), ("layout", "Timing the animations", 0.03),
         ("frames", "Animating the slides", 0.72), ("audio", "Mixing the sound", 0.08), ("finish", "Finishing up", 0.03)]


def convert(html, out=None, voice="af_heart", speed=0.90, music=music_beds.DEFAULT, music_volume="balanced",
            scenes_limit=None, workers=None, progress=None, quality="1440p", preview_seconds=None, cancel=None,
            nice=0, pausable=False, hold=0.0, cast=None, burn=False):
    """Convert one module. `progress(fraction, label)` is called as work advances. Returns a summary dict.

    music_volume: "subtle" | "balanced" | "present", or dB under the voice while it speaks.
    preview_seconds: render only the opening N seconds (quicker encode), for trying out settings.
    cancel: a threading.Event; when set, the conversion stops at the next sentence or frame and raises Cancelled.
    nice: run the frame renderers at lower OS priority (e.g. 10) so they don't starve interactive work.
    pausable: let RENDER_PAUSE hold this render's frame workers (used for full videos while a preview is made).
    burn: print the captions into the picture (for places that play videos muted, without a captions button).
    hold: extra seconds every finished slide stays up before the next (a slide's own `Hold:` line wins)."""
    if quality not in QUALITIES: raise ConversionError(f"Unknown quality '{quality}' — use {', '.join(QUALITIES)}.")
    music_level = MUSIC_VOLUMES[music_volume] if music_volume in MUSIC_VOLUMES else float(music_volume)
    html = pathlib.Path(html).resolve()
    if not html.exists(): raise ConversionError(f"{html} not found")
    out = pathlib.Path(out or html.with_suffix(".mp4")).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    workers = workers or max(1, (os.cpu_count() or 4) // 2)
    # cache is per input (not per output) so music/caption variants reuse the rendered picture
    tag = hashlib.sha1(html.read_bytes()).hexdigest()[:8]                   # same content -> same cache
    suffix = (f"-scenes{scenes_limit}" if scenes_limit else "") + (f"-preview{preview_seconds:g}" if preview_seconds else "")
    work = CACHE / "renders" / f"{html.stem}-{tag}-{quality}{suffix}"
    work.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    def report(f, label):
        if cancel is not None and cancel.is_set(): raise Cancelled()
        if progress: progress(f, label)
    names = [n for n, _, _ in STEPS]
    def step(name):
        k = names.index(name)
        start, (_, label, weight) = sum(w for _, _, w in STEPS[:k]), STEPS[k]
        report(start, label)
        return lambda f: report(start + weight * f, label)

    text = html.read_text(encoding="utf-8")
    scenes = load_scenes(text)[:scenes_limit]
    for sc in scenes:                                   # `cast`: {character: voice spec} chosen for this video, over the page's own
        for ci, who in (sc.get("who") or {}).items():
            if who in (cast or {}): sc.setdefault("voices", {})[ci] = cast[who]
    ids = [s["id"] for s in scenes]
    music_path = resolve_music(music)
    log(f"{html.name}: {len(scenes)} scene(s), {sum(len(s['chunks']) for s in scenes)} sentences")

    voice_progress = step("voice")
    from html2mp4 import config
    pron = config.glossary()["pronunciations"]
    cued = "data-cue=" in text                      # exact word timings are only needed for cue-timed reveals
    tts_cache = CACHE / "tts"
    times = None

    acts_tl, fell_back, cap_words = [], [], []
    lead = MUSIC_LEAD if music_path and opens_early(scenes) else PRE_ROLL       # with music, a video that starts by talking lets the music be heard first
    early = lead - OPEN_AT if lead > PRE_ROLL else 0.0                           # ...and has its first slide up before the first word (an action or a written pause does that already)

    def timeline_for(subset):
        nonlocal times, voice
        for attempt in range(8):                    # an online voice out of allowance, a bad key, offline: that voice is replaced, and voicing carries on
            try: audio = synthesize(subset, voice, speed, tts_cache, voice_progress, pron, timings=cued); break
            except cloudvoice.VoiceServiceError as e:
                failed = split_voice(getattr(e, "voice", voice))[0]
                if not cloudvoice.online(failed) or attempt == 7: raise
                new = split_voice(fallback_voice(failed))[0]
                from html2mp4 import package
                note = f"{e} {package.voice_label(new)[0].upper()}{package.voice_label(new)[1:]} was used instead."
                log(note); fell_back.append(note)
                if split_voice(voice)[0] == failed: voice = new + voice[len(failed):]
                for sc in scenes:                   # a character with that voice too (its pitch, pace and tone stay)
                    for ci, v in list((sc.get("voices") or {}).items()):
                        if split_voice(v)[0] == failed: sc["voices"][ci] = new + v[len(failed):]
        for sc in subset:                           # never quietly: a line that stayed damaged however often it was asked for is named
            for ci, c in enumerate(sc["chunks"]):
                if chunk_voice(sc, ci, voice).startswith("gq:") and _needs(voiced(sc, ci, voice), chunk_voice(sc, ci, voice), speed, tts_cache, pron, False):
                    fell_back.append(f"Groq kept sending this line with sound missing: “{c[:60]}”. Make the video again in a while to replace it.")
        said = word_times(subset, voice, speed, tts_cache, pron)
        cuts = sentence_cuts(subset, audio, said, pron, voice)
        times = [[[(w, round(x + sum(s for at, s, _ in cuts.get((si, ci), ()) if x >= at - 0.02) + (0.0 if si or ci else early), 3)) for w, x in ws] for ci, ws in enumerate(row)]
                 for si, row in enumerate(said)] if cued else None      # a word after a pause is said that much later (and the opening sentence's, after its slide came up early)
        spans, actors = measure_page(html, [s["id"] for s in subset], times)
        acts_tl.clear(); cap_words[:] = piece_words(subset, said, cuts)
        return build_timeline(subset, audio, spans, hold, present={i: set(a) for i, a in enumerate(actors)}, acts_out=acts_tl, cuts=cuts, lead=lead, early=early)

    if preview_seconds:      # narrate only as many scenes as the preview needs
        if cloudvoice.engine(split_voice(voice)[0]) == "google":          # one request covers the first slides, and the video reuses it
            try:
                with _TTS_LOCK: _google_passages(scenes, voice, speed, tts_cache, pron, cued, first_only=True)
            except cloudvoice.VoiceServiceError: pass                     # dealt with below, where another voice can take over
        for n in range(1, len(scenes) + 1):
            events, clips, total = timeline_for(scenes[:n])
            if total >= preview_seconds: break
        total = min(total, float(preview_seconds))
        events = [e for e in events if e[0] < total]
        clips = [c for c in clips if c[0] < total]
    else:
        events, clips, total = timeline_for(scenes)
    step("layout"); jaws = _jaws(text); talk = speaker_jaws(jaws)
    video = render_video(html, ids, events, total, work, workers, step("frames"), cancel=cancel, nice=nice, pausable=pausable,
                         size=QUALITIES[quality], fast=bool(preview_seconds), times=times,
                         speech=[(t, t + len(a) / TTS_SR, who) for t, a, _, who in clips],
                         mouth=[(t, lv := mouth_levels(a), mouth_path(lv, talk[who]) if who in talk else None) for t, a, _, who in clips], jaws=jaws, acts=[x for x in acts_tl if x[0] < total],
                         burn=burned_cues(clips, cap_words[:len(clips)]) if burn else None, fade_out=0.0 if preview_seconds else FADE_OUT)
    step("audio")
    wav = master_audio(clips, total, music_path, music_level, work, FADE_OUT if preview_seconds else MUSIC_OUT)
    step("finish")
    srt, vtt = out.with_suffix(".srt"), out.with_suffix(".vtt")
    captions(clips, srt, vtt, cap_words[:len(clips)])
    title = page_title(text, html.stem)
    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", video, "-i", wav, "-i", srt,
         "-map", "0:v", "-map", "1:a", "-map", "2:s", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
         "-c:s", "mov_text", "-metadata:s:a:0", "language=eng", "-metadata:s:s:0", "language=eng",
         "-metadata", f"title={title}", "-movflags", "+faststart", out])
    report(1.0, "Done")
    log(f"done in {time.time() - t0:.0f}s → {out}  ({total:.1f}s, captions: {srt.name}, {vtt.name})")
    used = [clip_path(voiced(sc, ci, voice), chunk_voice(sc, ci, voice), speed, tts_cache, pron) for sc in scenes for ci, c in enumerate(sc["chunks"])]
    return {"mp4": out, "srt": srt, "vtt": vtt, "title": title, "duration": total, "seconds": time.time() - t0, "voice": voice,
            "narration": list(dict.fromkeys(str(f) for f in used if f.exists())),          # the voice clips it used (for the video's package)
            "voice_note": " ".join(dict.fromkeys(fell_back))}


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("html", type=pathlib.Path)
    ap.add_argument("-o", "--out", type=pathlib.Path, help="output .mp4 (default: next to the HTML)")
    ap.add_argument("--voice", default="af_heart", help=f"Kokoro voice ({', '.join(VOICES)}, ...)")
    ap.add_argument("--speed", type=float, default=0.90, help="narration speed (default 0.90)")
    ap.add_argument("--music", default=music_beds.DEFAULT, help=f"background music: {', '.join(music_beds.STYLES)} (built-in, default {music_beds.DEFAULT}), path to any audio file, or none")
    ap.add_argument("--music-volume", default="balanced",
                    help=f"music loudness under the voice: {', '.join(MUSIC_VOLUMES)} (default balanced), or dB below the voice")
    ap.add_argument("--quality", default="1440p", choices=list(QUALITIES), help="output resolution (default 1440p, sharpest)")
    ap.add_argument("--preview", type=float, metavar="SECONDS", help="render only the first SECONDS (to try settings)")
    ap.add_argument("--scenes", type=int, help="only render the first N scenes")
    ap.add_argument("--hold", type=float, default=0.0, metavar="SECONDS", help="extra seconds each finished slide stays up before the next one (default 0; a slide's own 'Hold:' wins)")
    ap.add_argument("--workers", type=int, help="parallel render processes (default: half the CPU cores)")
    a = ap.parse_args()

    shown = {"label": None, "pct": -10}
    def progress(f, label):
        pct = int(f * 100)
        if label != shown["label"] or pct >= shown["pct"] + 10:
            print(f"[html2mp4] {pct:3d}%  {label}", flush=True); shown.update(label=label, pct=pct)
    try:
        convert(a.html, a.out, a.voice, a.speed, a.music, a.music_volume, a.scenes, a.workers, progress,
                quality=a.quality, preview_seconds=a.preview, hold=a.hold)
    except ConversionError as e:
        sys.exit(f"[html2mp4] error: {e}")


if __name__ == "__main__":
    main()
