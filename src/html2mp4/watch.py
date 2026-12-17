"""Watch a module the way a viewer would, before anyone makes the video.

verify.py checks that each slide is *correct* (everything fits, nothing overlaps). This looks at whether it is *good to watch*: a screen where
nothing happens while the voice carries on, a heading left alone, half the frame empty, a screenshot too small to read, real content in the
smallest type. Everything here is measured (no AI, no cost); the designer is then told exactly what to improve and where.
"""
import pathlib, re, tempfile

from html2mp4 import cli, compose, config, script, verify

STILL = 4.0              # seconds of talking with nothing new on screen before it is worth fixing
STILL_TALKING = 13.0     # ... when a character is the one talking: there is a face to watch
ALONE = 2.5              # seconds a heading may be up by itself
MIN_W, MIN_H = 0.74, 0.66     # how much of the body area a finished slide should reach across, and down
FILLED = 0.6            # how much of the body area (in 40 px squares) has something in it once the slide is finished
WORDY = re.compile(r"\b(banner|graphic|announc\w+|screen ?shot of|labelled|slide|web ?page|awards?|quotes?|headline|chart|dashboard|diagram|table of|poster|certificate)\b", re.I)     # a picture with words to read
BARE, BARE_FOR = 0.36, 7.0     # a slide that is this empty, for this many seconds, looks unfinished even if it fills up later
SLIGHT = 0.012           # something smaller than this share of the body area is a detail, not something to watch
READABLE_W = 460         # a picture with words in it has to be at least this wide (the slide is 1280)

STATE_JS = r"""
(sid) => {
  const s = document.getElementById(sid), body = s.querySelector('.slide-body'); if (!body) return null;
  const B = body.getBoundingClientRect(), eff = e => { let o = 1; for (let n = e; n && n.nodeType === 1; n = n.parentElement) { const c = getComputedStyle(n);
    if (c.display === 'none' || c.visibility === 'hidden') return 0; if (n.matches('[data-fx=wipe][data-c]:not(.on)')) return 0; o *= parseFloat(c.opacity); } return o; };
  const heading = e => e.matches('h1,h2,.t-heading,.t-eyebrow') || (!!e.querySelector('h1,h2,.t-heading') && !e.querySelector('img,[data-asset],.card') && e.textContent.trim().length < 60);
  const items = [...s.querySelectorAll('[data-c]')].filter(e => !e.closest('.h2m-companion')).map(e => ({c: +e.dataset.c, d: parseFloat(e.style.getPropertyValue('--d')) || 0, beat: e.getAttribute('data-beat') || '',
    heading: heading(e), focus: e.hasAttribute('data-focus'), slight: (() => { const r = e.getBoundingClientRect(); return r.width * r.height < 1120 * 560 * SLIGHT && !e.querySelector('img,[data-asset]'); })(),
    secs: e.matches('.countdown') ? +e.style.getPropertyValue('--secs') || 0 : 0, what: (e.textContent.trim() || (e.querySelector('[aria-label],[alt]') || e).getAttribute('aria-label') || '').replace(/\s+/g, ' ').slice(0, 40)}));
  let box = null, ink = 0, big = 0, centred = false; const small = [], pictures = [];
  const cells = new Set();                                  // the body area in 40 px squares: which ones have something in them
  const COLS = Math.round(B.width / 40);
  const add = r => { if (r.width >= 2 && r.height >= 2) for (let x = Math.max(0, Math.floor((r.left - B.left) / 40)); x < Math.min(COLS, (r.right - B.left) / 40); x++) for (let y = Math.max(0, Math.floor((r.top - B.top) / 40)); y < Math.min(14, (r.bottom - B.top) / 40); y++) cells.add(x * 14 + y); if (r.width < 2 || r.height < 2) return; box = box ? [Math.min(box[0], r.left), Math.min(box[1], r.top), Math.max(box[2], r.right), Math.max(box[3], r.bottom)] : [r.left, r.top, r.right, r.bottom]; };
  const walk = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
  for (let n; (n = walk.nextNode());) {
    const t = n.textContent.trim(), el = n.parentElement; if (!t || !el || el.closest('script,style') || eff(el) < .05) continue;
    const g = document.createRange(); g.selectNodeContents(n); const r = g.getBoundingClientRect(); add(r);
    let z = parseFloat(getComputedStyle(el).fontSize); if (el instanceof SVGElement && el.getScreenCTM) { const m = el.getScreenCTM(); if (m) z *= Math.hypot(m.a, m.b); }
    if (z >= 60 && !heading(el)) { big = Math.max(big, z); if (Math.abs((r.left + r.right) / 2 - (B.left + B.right) / 2) < 90) centred = true; }
    if (z < 18 && !el.closest('.t-eyebrow') && getComputedStyle(el).textTransform !== 'uppercase' && t !== t.toUpperCase()) small.push(t.slice(0, 40));
  }
  // an empty frame counts only if it can really be seen, and only for its outline: not a way to look full
  const px = document.createElement('canvas').getContext('2d'), rgb = c => { px.clearRect(0, 0, 1, 1); px.fillStyle = c; px.fillRect(0, 0, 1, 1); return [...px.getImageData(0, 0, 1, 1).data]; };
  const ground = rgb(getComputedStyle(document.getElementById('stage')).backgroundColor);
  body.querySelectorAll('.card').forEach(e => { const o = eff(e); if (o < .05) return; const r = e.getBoundingClientRect();
    const says = [...e.querySelectorAll('*'), e].some(x => [...x.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && eff(x) > .3) || [...e.querySelectorAll('img,svg')].some(x => eff(x) > .3);
    if (says) return add(r);
    const c = getComputedStyle(e), b = rgb(c.borderTopColor), seen = parseFloat(c.borderTopWidth) > 0 ? Math.max(...[0, 1, 2].map(i => Math.abs(b[i] - ground[i]))) * o * b[3] / 255 : 0;
    if (seen < 38) return; const t = 4;
    [[r.left, r.top, r.width, t], [r.left, r.bottom - t, r.width, t], [r.left, r.top, t, r.height], [r.right - t, r.top, t, r.height]].forEach(([x, y, w, h]) => add({left: x, top: y, right: x + w, bottom: y + h, width: w, height: h})); });
  body.querySelectorAll('img,video,.h2m-sprite,.countdown,.dotmap').forEach(e => { if (eff(e) > .15) add(e.getBoundingClientRect()); });
  // a drawing counts for what is drawn in it so far, not for the area it has been given
  body.querySelectorAll('svg').forEach(v => { const R = v.getBoundingClientRect(); if (eff(v) < .15 || v.closest('.dotmap,.countdown')) return; if (R.width * R.height < 24000) return add(R);
    v.querySelectorAll('path,rect,circle,ellipse,line,polyline,polygon,image').forEach(x => { if (eff(x) < .15 || x.closest('defs,clipPath,mask')) return; const c = getComputedStyle(x), r = x.getBoundingClientRect();
      if (c.fill !== 'none' && parseFloat(c.fillOpacity) > .04 || r.width * r.height < 24000) return add(r);
      if (x.getTotalLength) { const n = Math.min(60, Math.ceil(x.getTotalLength() / 24)), M = x.getScreenCTM(); for (let k = 0; k <= n && M; k++) { const q = x.getPointAtLength(x.getTotalLength() * k / n).matrixTransform(M); add({left: q.x - 6, top: q.y - 6, right: q.x + 6, bottom: q.y + 6, width: 12, height: 12}); } } }); });
  body.querySelectorAll('img[data-asset]').forEach(e => { if (eff(e) > .05) { const r = e.getBoundingClientRect();
    pictures.push({id: e.getAttribute('data-asset'), w: Math.round(r.width), h: Math.round(r.height), focus: !!e.closest('[data-focus]') || !!e.querySelector('[data-focus]'), beat: (e.closest('[data-beat]') || e).getAttribute('data-beat') || ''}); } });
  const P = document.querySelector('#stage > .h2m-presenter:not(.away) > *'), covered = [];
  if (P) { const p = P.getBoundingClientRect(), q = {l: p.left + p.width * .12, r: p.right - p.width * .12, t: p.top + p.height * .08}; const w2 = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
    for (let n; (n = w2.nextNode());) { const t = n.textContent.trim(), el = n.parentElement; if (!t || !el || eff(el) < .05) continue; const g = document.createRange(); g.selectNodeContents(n); const r = g.getBoundingClientRect();
      if (r.right > q.l && r.left < q.r && r.bottom > q.t && !el.closest('.countdown')) covered.push(t.slice(0, 40)); }
    body.querySelectorAll('.ticker,.countdown,.growth,img[data-asset]').forEach(e => { if (eff(e) < .05 || e.closest('.ticker') && !e.matches('.ticker')) return; const r = e.getBoundingClientRect();
      const w = Math.min(r.right, q.r) - Math.max(r.left, q.l), h = Math.min(r.bottom, p.bottom) - Math.max(r.top, q.t);
      if (w > 0 && h > 0 && (w * h > r.width * r.height * .02)) covered.push(e.matches('.ticker') ? 'the moving strip of logos' : e.matches('.countdown') ? 'the countdown' : e.matches('.growth') ? 'the rising line' : e.getAttribute('alt') || 'a picture'); }); }
  return {covered, fill: cells.size / (COLS * 14), items, small, pictures, big, centred, turned: [...body.querySelectorAll('.h2m-actor,.h2m-char')].filter(e => eff(e) > .3).filter(e => { const r = e.getBoundingClientRect(); return r.width > 40 && (r.left + r.right) / 2 < B.left + B.width * .55; }).map(e => e.getAttribute('aria-label') || e.getAttribute('data-speaker') || 'The character')[0] || '', video: !!body.querySelector('video[data-h2m-video]'),
          w: box ? (Math.min(box[2], B.right) - Math.max(box[0], B.left)) / B.width : 0, h: box ? (Math.min(box[3], B.bottom) - Math.max(box[1], B.top)) / B.height : 0,
          below: box ? Math.round(B.bottom - box[3]) : 560, right: box ? Math.round(B.right - box[2]) : 1120};
}
"""


def pacing(module, page=None):
    """When everything is said: (scenes, events, clips, word times). Sentences already voiced use their real length, the others an estimate."""
    scenes = cli.load_scenes(page or compose.basic_module(module, config.brand())); cache, pron = cli.CACHE / "tts", config.glossary().get("pronunciations", {})
    voice, audio, words = config.narrator_voice(), [], []
    for sc in scenes:
        row, said = [], []
        for ci, text in enumerate(sc["chunks"]):
            try: n = cli.sf.info(str(cli.clip_path(cli.voiced(sc, ci, voice), cli.chunk_voice(sc, ci, voice), 0.90, cache, pron))).frames
            except Exception: n = int((len(text.split()) / 2.4 + 0.35) * cli.TTS_SR)                                       # noqa: BLE001 — not voiced yet
            ws = [w for w in (cli._norm_word(x) for x in text.split()) if w]; secs = n / cli.TTS_SR; letters = sum(len(w) + 1 for w in ws) or 1; at, ts = 0, []
            for w in ws: ts.append([w, round(secs * at / letters, 2)]); at += len(w) + 1
            row.append(cli.np.zeros(n, "float32")); said.append(ts)
        audio.append(row); words.append(said)
    cuts = {(si, ci): [(len(audio[si][ci]) / cli.TTS_SR * k / max(1, len(t.split())), s, k) for k, s in cli.delivery_of(sc, ci).get("at")]
            for si, sc in enumerate(scenes) for ci, t in enumerate(sc["chunks"]) if cli.delivery_of(sc, ci).get("at")}
    events, clips, total = cli.build_timeline(scenes, audio, [{} for _ in scenes], config.hold_seconds(), cuts=cuts)
    return scenes, events, clips, words, total


def _quote(text): return "“" + (text if len(text) < 90 else text[:87].rsplit(" ", 1)[0] + "…") + "”"


def arrivals(items, starts, beat_at):
    """[(second, is it only a heading or a detail)] of everything that appears on a slide. `starts`: when each sentence starts; `beat_at`: {beat key: seconds it is shown}."""
    out = []
    for i in items:
        for t in beat_at.get(i["beat"]) or ([starts[i["c"]] + i["d"]] if i["c"] < len(starts) else []):
            out.append((t, i["heading"] or i.get("slight", False)))
            if i.get("secs"): out += [(t + k, False) for k in range(2, int(i["secs"]) + 2, 2)]        # a countdown ticks all the way
            if i["focus"]: out.append((t + 1.2, False))                         # the camera moves in: something to watch too
    return sorted(out)


def stills(arrive, start, end, talk):
    """Stretches with nothing new: [(from, to, "alone" | "still")]. `talk`: [(from, to, who)] of what is said on the slide."""
    out = []; content = [t for t, h in arrive if not h]
    first = min(content, default=end)
    if first - start > ALONE: out.append((start, first, "alone"))
    marks = [first] + [t for t in sorted(t for t, _ in arrive) if t > first] + [end]
    for a, b in zip(marks, marks[1:]):
        said = [(max(a, x), min(b, y), who) for x, y, who in talk if min(b, y) > max(a, x)]; voiced = sum(y - x for x, y, _ in said)
        face = sum(y - x for x, y, who in said if who) > voiced / 2
        if said and said[-1][1] - a > (STILL_TALKING if face else STILL): out.append((a, said[-1][1], "still"))
    return out


def watch(page_html, module, only=None, shots=False):
    """{"issues": [Issue], "still": seconds of still screen, "seconds": length, "slides": {id: {...}}, "shots": {id: [(step, jpeg)]}}"""
    from html2mp4 import media
    from playwright.sync_api import sync_playwright
    scenes, events, clips, words, total = pacing(module, page_html); ids = [s["id"] for s in scenes]
    issues, out, pics, idle = [], {}, {}, 0.0
    kinds = {i["id"]: i for i in media.listing()}
    starts = [[0.0] * len(s["chunks"]) for s in scenes]; beat_t = [dict() for _ in scenes]; opened = {}
    for e in events:
        t, si, ci, nb = (*e, 0)[:4]; opened.setdefault(si, t)
        if ci >= 0 and nb not in beat_t[si]: beat_t[si][nb] = t
    k = 0                                                                        # a sentence with a pause inside is several clips: its start is the first's
    for si, s in enumerate(scenes):
        for ci, text in enumerate(s["chunks"]):
            starts[si][ci] = clips[k][0]; n = 0
            while k < len(clips) and n < len(text.split()): n += max(1, len(clips[k][2].split())); k += 1
    with tempfile.TemporaryDirectory() as tmp:
        f = pathlib.Path(tmp) / "m.html"; f.write_text(page_html, encoding="utf-8")
        with sync_playwright() as p:
            b, pg = cli.open_page(p, f, 1280)
            pg.add_style_tag(content="*,*::before,*::after{animation:none!important}.slide,.slide-body{transform:none!important}.slide.h2m-zoomed [data-c].on{opacity:1!important}")
            pg.evaluate(cli.PAGE_JS, ids); pg.evaluate("t => __html2mp4.setWordTimes(t)", words); pg.evaluate("__html2mp4.reset()")
            for si, sid in enumerate(ids):
                start, end = opened.get(si, 0.0), opened.get(si + 1, total)
                if sid == "s0" or (only is not None and sid not in only): continue              # the title slide is built by the Studio, not designed
                slide = module.slides[int(sid[1:]) - 1]; steps = verify.moments(slide, len(slide.say)); best = None
                full = {}
                for ci, nb in steps:
                    pg.evaluate(f"__html2mp4.show({si},{ci},0,{nb})"); pg.evaluate("__html2mp4.frame(1000)"); m = pg.evaluate(STATE_JS.replace("SLIGHT", str(SLIGHT)), sid)
                    if m: full[ci] = m["fill"]
                    if m and m["covered"] and not any(i.slide == sid and i.kind == "presenter" for i in issues):
                        issues.append(verify.Issue(sid, ci + 1, "presenter", "warn", "The presenter stands over this, so it can't be seen properly: " + ", ".join(_quote(x) for x in m["covered"][:3]) + ". Move it out of that corner."))
                    if m and (best is None or m["w"] * m["h"] >= best["w"] * best["h"] - 0.01): best = m
                    if shots: pics.setdefault(sid, []).append((ci, pg.screenshot(type="jpeg", quality=70, clip={"x": 0, "y": 0, "width": 1280, "height": 720})))
                if not best: continue
                pics[sid] = [pics[sid][i] for i in sorted({0, len(pics[sid]) // 2, len(pics[sid]) - 1})] if pics.get(sid) else []
                seq, beat_at = script.beats(slide), {}
                for n, (_, op, x) in enumerate(seq, 1):
                    if op in ("show", "highlight", "focus") and n in beat_t[si]: beat_at.setdefault(script.beat_key(x), []).append(beat_t[si][n])
                lead = script.presenter_of(module); talk = [(t, t + len(a) / cli.TTS_SR, who) for t, a, _, who in clips if start - 0.01 <= t < end]
                focused = {script.beat_key(x) for _, op, x in seq if op == "focus"}
                before = idle
                def say(kind, step, text): issues.append(verify.Issue(sid, step, kind, "warn", text))
                for a, z, why in stills(arrivals(best["items"], starts[si], beat_at), start, end, talk):
                    if why == "still" and best["video"]: continue                 # a clip is playing
                    idle += z - a; during = [(i, t) for i, t in enumerate(slide.say) if starts[si][i] < z - 0.4 and (starts[si] + [end])[i + 1] > a + 0.4]
                    said = " ".join(_quote(t) for _, t in during[:3]); step = during[0][0] if during else 0
                    say("still", step + 1, (f"Only the heading is on screen for the first {z - a:.0f} seconds, while this is said: {said}. Bring in a picture, a drawing or key words with step {step}." if why == "alone" else
                                            f"Nothing new appears for {z - a:.0f} seconds while this is said: {said}. Bring something in during it (step{'s' if len(during) > 1 else ''} {', '.join(str(i) for i, _ in during)}), on the words that name it."))
                if not (best["big"] >= 90 and best["centred"]) and (best["w"] < MIN_W or best["h"] < MIN_H or best["fill"] < FILLED):
                    say("empty", 0, f"The finished slide is mostly empty: only {best['fill']:.0%} of it has something in it ({best['right']} px empty on the right, {best['below']} px empty at the bottom). "
                                    "Make the content larger and spread it over the whole area, or centre one large idea.")
                bare = [(ci, (starts[si] + [end])[ci + 1] - starts[si][ci]) for ci in sorted(full) if full[ci] < BARE]; lasts = sum(x for _, x in bare)
                if lasts > BARE_FOR and not (best["big"] >= 90 and best["centred"]):
                    say("empty", bare[0][0] + 1, f"For {lasts:.0f} of its {end - start:.0f} seconds (steps {', '.join(str(c) for c, _ in bare)}) the slide is nearly empty: only {min(full[c] for c, _ in bare):.0%} of it has something in it, with the rest bare. "
                                                 "Make what is there at those steps much larger, so it fills the space until the rest arrives, or show the whole structure from the start (each later thing's place as a dashed frame in the accent colour that can clearly be seen, class card, opacity .4 to .5, that its content then fills) and bring the first things in larger.")
                if best["turned"]: say("facing", 0, f"{best['turned']} stands on the left or in the middle and looks to the left, with their back to the content. Put them on the right side of the slide, and the content on their left.")
                if len(best["small"]) > 1:
                    say("small", 0, f"{len(best['small'])} pieces of real content are in the smallest type (16 px), too small in a video: " + ", ".join(_quote(x) for x in best["small"][:4]) + ". Use t-body or larger; keep t-small for eyebrow labels.")
                photos = sum(1 for x in best["pictures"] if (kinds.get(x["id"]) or {}).get("kind") == "photo")
                for x in best["pictures"]:
                    it = kinds.get(x["id"]) or {}
                    wordy = bool(WORDY.search(it.get("description") or ""))
                    if it.get("kind") in ("logo", "icon", "mascot", "background") or it.get("animated") or x["focus"] or x["beat"] in focused: continue
                    if it.get("kind") != "photo" and not wordy: continue          # an illustration: its size is the designer's call
                    if it.get("kind") == "photo" and not wordy and (x["w"] >= 240 or photos >= 3 and x["w"] >= 150): continue      # snapshots of people: several small ones are a collage
                    if x["w"] < READABLE_W: say("unreadable", 0, f"The picture “{it.get('name', x['id'])}” (ID `{x['id']}`) is only {x['w']}×{x['h']} px on the slide, so nobody can read it. Show it at least {READABLE_W} px wide, and give its element data-focus so the camera moves in on it.")
                mine = [i for i in issues if i.slide == sid]                # how it watches, as one number: lower is better (seconds of nothing, bareness, things that can't be read)
                score = (idle - before) + lasts * .5 + 60 * max(0, FILLED - best["fill"]) * (0 if best["big"] >= 90 and best["centred"] else 1) + 5 * sum(i.kind in ("small", "unreadable", "presenter", "facing") for i in mine)
                out[sid] = {"score": round(score, 1), "seconds": round(end - start, 1), "wide": round(best["w"], 2), "high": round(best["h"], 2), "fill": round(best["fill"], 2), "steps": {c: round(v, 2) for c, v in full.items()}}
            b.close()
    return {"issues": issues, "still": round(idle, 1), "seconds": round(total, 1), "slides": out, "shots": pics}
