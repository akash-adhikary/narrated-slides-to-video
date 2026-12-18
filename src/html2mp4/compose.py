"""Assemble a narrated module (a single HTML file) from a script outline.

The composer owns everything that must be exactly right: the stage, the brand theme, the narration list (taken
verbatim from the script), each slide's wrapper and footer, and a small review player. Slide *content* comes either
from the basic layout here or from a designer (see design.py), as inner HTML plus CSS.
"""
import html, json, re
from html2mp4 import __version__

STAGE_W, STAGE_H = 1280, 720
# The only font sizes (px) a slide may use, so every module looks uniform. Footer text is exempt.
TYPE_SCALE = {"display": 96, "title": 64, "heading": 44, "lead": 28, "body": 22, "small": 16}
esc = html.escape


def slug(name): return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "colour"


def palette_names(brand):
    """[(css name, colour)] for each brand colour; the name is what follows --c- in the CSS variable."""
    seen, out = set(), []
    for c in brand.get("palette", []):
        n = slug(re.sub(r"\(.*?\)", "", c["name"]))
        if n in seen: n = f"{n}-{c['hex'][1:].lower()}"
        seen.add(n); out.append((n, c))
    return out


def palette_vars(brand):
    """--c-<name>: one CSS variable per brand colour (e.g. --c-cyan-spot), for the slide designer."""
    return "".join(f"--c-{n}:{c['hex']};" for n, c in palette_names(brand))


def scene_ids(module):
    """s0 is the title slide (only when it has narration); content slides follow."""
    ids = ["s0"] if module.intro else []
    return ids + [f"s{i + 1}" for i in range(len(module.slides))]


def font_faces(brand):
    """Brand-kit fonts embedded as @font-face (exact and offline); returns (css, families covered)."""
    import base64
    from html2mp4 import config
    try: registry = json.loads((config.CONFIG_DIR / "fonts" / "fonts.json").read_text())
    except (FileNotFoundError, ValueError): return "", set()
    wanted = {brand["heading_font"], brand["body_font"]}
    css, covered = [], set()
    for fam in registry:
        if fam["family"] not in wanted: continue
        for f in fam["files"]:
            path = config.CONFIG_DIR / "fonts" / f["file"]
            if not path.exists(): continue
            fmt = {".woff2": "woff2", ".woff": "woff", ".otf": "opentype"}.get(path.suffix.lower(), "truetype")
            mime = {"woff2": "font/woff2", "woff": "font/woff", "opentype": "font/otf"}.get(fmt, "font/ttf")
            css.append(f'@font-face{{font-family:"{fam["family"]}";src:url(data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}) '
                       f'format("{fmt}");font-weight:{f["weight"]};font-style:{"italic" if f.get("italic") else "normal"};font-display:block}}')
            covered.add(fam["family"])
    return "\n".join(css), covered


def fonts_link(brand, covered=()):
    fams = sorted({brand["heading_font"], brand["body_font"]} - set(covered))
    if not fams: return ""
    q = "&".join(f"family={f.replace(' ', '+')}:wght@400;500;600;700" for f in fams)
    return f'<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>' \
           f'<link href="https://fonts.googleapis.com/css2?{q}&display=swap" rel="stylesheet">'


def theme_css(brand):
    from html2mp4 import media
    return _theme(brand) + MOTION_CSS + media.SPRITE_CSS + PLAYER_CSS


def _theme(brand):
    return f""":root{{
  --bg:{brand['background']}; --text:{brand['text']}; --accent:{brand['accent']}; --accent2:{brand['accent2']};
  --muted:color-mix(in srgb, var(--text) 64%, var(--bg)); --faint:color-mix(in srgb, var(--text) 38%, var(--bg));
  --surface:color-mix(in srgb, var(--text) 6%, var(--bg)); --surface2:color-mix(in srgb, var(--text) 10%, var(--bg));
  --line:color-mix(in srgb, var(--text) 16%, var(--bg)); --accent-soft:color-mix(in srgb, var(--accent) 18%, var(--bg));
  --hfont:"{brand['heading_font']}", system-ui, -apple-system, "Segoe UI", sans-serif;
  --bfont:"{brand['body_font']}", system-ui, -apple-system, "Segoe UI", sans-serif;
  {"".join(f"--fs-{k}:{v}px;" for k, v in TYPE_SCALE.items())}
  {palette_vars(brand)}
}}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{height:100%;background:#000;overflow:hidden}}
#frame{{position:fixed;inset:0 0 70px 0;display:flex;align-items:center;justify-content:center}}
#stage{{width:{STAGE_W}px;height:{STAGE_H}px;flex:none;position:relative;overflow:hidden;background:var(--bg);color:var(--text);
  font-family:var(--bfont);transform-origin:center center}}
.slide{{position:absolute;inset:0;opacity:0;visibility:hidden;transform:scale(1.025);transition:opacity .7s ease,transform 1s cubic-bezier(.2,.7,.2,1)}}
.slide.active{{opacity:1;visibility:visible;transform:none}}
/* changing slides: the old one leaves to the left as the new one arrives from the right (or grows into the next), instead of a cut */
html[data-transition] .slide{{transition:opacity .34s ease,transform .8s cubic-bezier(.5,0,.2,1),visibility .34s linear}}
html[data-transition] .slide.active{{transition:opacity .6s ease .14s,transform .9s cubic-bezier(.16,.8,.2,1),visibility 0s linear}}
html[data-transition=push] .slide{{transform:translateX(220px)}} html[data-transition=push] .slide.past{{transform:translateX(-220px)}}
html[data-transition=zoom] .slide{{transform:scale(.86)}} html[data-transition=zoom] .slide.past{{transform:scale(1.16)}}
html[data-transition] .slide.active{{transform:none}}
.slide-body{{position:absolute;left:80px;right:80px;top:64px;bottom:96px;transform-origin:0 0}}
.h2m-companion{{position:absolute;right:12px;bottom:10px;width:92px;z-index:3}} .h2m-companion > *{{width:100%}}
.slide:has(> .h2m-companion) .slide-foot{{flex-direction:row-reverse}}
[data-c]{{opacity:0;transform:translateY(14px);transition:opacity .7s ease var(--d,0s), transform .7s cubic-bezier(.2,.7,.2,1) var(--d,0s), filter .7s ease var(--d,0s), clip-path .8s cubic-bezier(.4,0,.2,1) var(--d,0s)}}
[data-c].on{{opacity:1;transform:none;filter:none}}
h1,h2,h3{{font-family:var(--hfont);font-weight:600;letter-spacing:-.02em;line-height:1.1}}
.slide-foot{{position:absolute;left:80px;right:80px;bottom:30px;height:32px;display:flex;align-items:center;justify-content:space-between;
  font:500 13px var(--bfont);color:var(--faint);letter-spacing:.02em}}
.slide-foot img{{height:32px;width:auto;display:block}}
.dots{{display:flex;gap:6px}} .dots i{{width:6px;height:6px;border-radius:50%;background:var(--line)}} .dots i.on{{background:var(--accent)}}

/* design kit: building blocks for slide designs (all sizes come from the type scale) */
.t-display{{font:500 var(--fs-display)/1 var(--hfont);letter-spacing:-.03em}}
.t-title{{font:600 var(--fs-title)/1.08 var(--hfont);letter-spacing:-.025em}}
.t-heading{{font:600 var(--fs-heading)/1.12 var(--hfont);letter-spacing:-.02em}}
.t-lead{{font:500 var(--fs-lead)/1.25 var(--hfont);letter-spacing:-.01em}}
.t-body{{font:400 var(--fs-body)/1.4 var(--bfont)}}
.t-small{{font:500 var(--fs-small)/1.3 var(--bfont)}}
.t-eyebrow{{font:600 var(--fs-small)/1.2 var(--bfont);letter-spacing:.16em;text-transform:uppercase;color:var(--accent)}}
.t-muted{{color:var(--muted)}}
.stack{{display:flex;flex-direction:column;gap:24px}}
.row{{display:flex;gap:24px;align-items:stretch}}
.row > *{{flex:1;min-width:0}}
.grid{{display:grid;gap:24px}}
.card{{background:var(--surface);border:1px solid var(--line);border-radius:20px;padding:28px}}
.pill{{display:inline-block;padding:6px 16px;border-radius:999px;background:var(--accent-soft);color:var(--accent);font:600 var(--fs-small)/1.2 var(--bfont)}}

/* title slide */
.title-slide .slide-body{{display:flex;flex-direction:column;justify-content:center}}
.title-slide .eyebrow{{font:600 var(--fs-small) var(--bfont);letter-spacing:.16em;text-transform:uppercase;color:var(--accent);margin-bottom:22px}}
.title-slide h1{{font-size:var(--fs-title);max-width:960px}}
.title-slide.has-actor .slide-body{{padding-right:36%}}
.title-slide .title-actor{{position:absolute!important;right:6%;bottom:13%;width:28%;z-index:2}}
.title-slide .rule{{width:120px;height:4px;border-radius:2px;background:linear-gradient(90deg,var(--accent),var(--accent2));margin-top:34px}}
.title-slide .glow{{position:absolute;right:-160px;top:-160px;width:620px;height:620px;border-radius:50%;
  background:radial-gradient(circle,var(--accent-soft),transparent 68%);animation:h2m-drift 16s ease-in-out infinite}}

/* basic layout */
.basic h2{{font-size:var(--fs-heading);max-width:1000px}}
.basic h2::before{{content:"";display:block;width:56px;height:4px;border-radius:2px;background:var(--accent);margin-bottom:26px}}
.basic .slide-body{{display:flex;flex-direction:column}}
.basic .cards{{margin:auto 0;display:grid;gap:22px}}
.basic .cards.n1{{grid-template-columns:1fr}} .basic .cards.n2{{grid-template-columns:repeat(2,1fr)}}
.basic .cards.n3,.basic .cards.n5,.basic .cards.n6{{grid-template-columns:repeat(3,1fr)}} .basic .cards.n4{{grid-template-columns:repeat(2,1fr)}}
.basic .card{{background:var(--surface);border:1px solid var(--line);border-radius:20px;padding:32px 32px;min-height:196px;display:flex;flex-direction:column;justify-content:space-between;gap:16px}}
.basic .card b{{font:600 var(--fs-small) var(--bfont);color:var(--accent);letter-spacing:.08em}}
.basic .card span{{font:500 var(--fs-lead)/1.25 var(--hfont);letter-spacing:-.015em}}
.basic .cards.n1 .card span{{font-size:var(--fs-heading)}}
.basic .list{{margin:auto 0;columns:2;column-gap:56px;list-style:none}}
.basic .list li{{break-inside:avoid;font:500 var(--fs-body)/1.35 var(--bfont);padding:14px 0 14px 34px;position:relative;border-top:1px solid var(--line)}}
.basic .list li::before{{content:"";position:absolute;left:0;top:25px;width:12px;height:12px;border-radius:3px;background:var(--accent)}}
.basic.statement .slide-body{{display:flex;align-items:center}}
.basic.statement h2{{font-size:var(--fs-title);max-width:980px}}
"""


# ---------------------------------------------------------------- motion kit
# Everything animated in a module comes from here, so it is tested and the video reproduces it frame for frame: reveals and
# drawing are CSS transitions; the ambient loops are the kit's own keyframes. Designs use these through classes and data-fx;
# they may not write their own keyframes (see verify.static_issues).
MOTION_CSS = """
/* motion kit: entrances (data-fx on an element with data-c; the default is a rise) */
[data-c][data-fx=pop]{transform:scale(.84);transition:opacity .45s ease var(--d,0s), transform .65s cubic-bezier(.34,1.56,.64,1) var(--d,0s)}
[data-c][data-fx=left]{transform:translateX(-56px)}
[data-c][data-fx=right]{transform:translateX(56px)}
[data-c][data-fx=zoom]{transform:scale(1.14)}
[data-c][data-fx=blur]{filter:blur(16px);transform:scale(1.03)}
[data-c][data-fx=wipe]{opacity:1;transform:none;clip-path:inset(-24px 100% -24px -24px)}
[data-c][data-fx].on{opacity:1;transform:none;filter:none}
[data-c][data-fx=wipe].on{clip-path:inset(-24px -24px -24px -24px)}
/* a beat's highlight: what is being talked about comes forward until the next Highlight */
[data-beat].on.h2m-hi{transform:scale(1.045);filter:drop-shadow(0 0 22px color-mix(in srgb,var(--accent) 62%,transparent))}
/* drawing: add class draw and pathLength="1" to an SVG path/line/circle/rect; it traces itself in when its element appears */
.draw{stroke-dasharray:1;stroke-dashoffset:1;transition:stroke-dashoffset var(--draw,1.1s) cubic-bezier(.4,0,.2,1) calc(var(--d,0s) + .12s)}
.on .draw,.draw.on{stroke-dashoffset:0}
/* a route on a map: each leg (an arc, then a dot where it arrives) waits for its own step, even once the map is showing */
.map-wrap{position:relative;line-height:0}
.map-wrap > img{display:block;width:100%;height:auto}
.map-route{position:absolute;inset:0;width:100%;height:100%;overflow:visible;pointer-events:none}
.map-route [data-c]{opacity:1;transform:none;filter:none}
.map-route .route{fill:none;stroke:var(--accent);stroke-width:9;stroke-linecap:round;--draw:1.4s;filter:drop-shadow(0 3px 4px rgba(0,0,0,.35))}
.map-route .route[data-c]:not(.on){stroke-dashoffset:1}
.map-route .route-end{fill:none;stroke:var(--accent);stroke-width:7;opacity:0;transform-box:fill-box;transform-origin:center;transform:scale(.3);
  transition:opacity .35s ease calc(var(--d,0s) + 1.3s), transform .6s cubic-bezier(.34,1.56,.64,1) calc(var(--d,0s) + 1.3s)}
.map-route .route-end.on{opacity:1;transform:scale(1)}
/* count-up: <span class="count" style="--to:40"></span> counts from 0 to --to when it appears */
@property --n{syntax:'<integer>';initial-value:0;inherits:false}
.count{--n:0;display:inline-block;font-variant-numeric:tabular-nums;counter-reset:cnt var(--n);transition:--n 1.5s cubic-bezier(.2,.7,.2,1) calc(var(--d,0s) + .15s)}
.count::after{content:counter(cnt)}
.on .count,.count.on{--n:var(--to,0)}
/* emphasis on appearing: highlight sweep under text, glow around a card */
.hl{background:linear-gradient(var(--accent-soft),var(--accent-soft)) no-repeat 0 90%/0% 42%;transition:background-size .8s cubic-bezier(.4,0,.2,1) calc(var(--d,0s) + .35s)}
.on .hl,.hl.on{background-size:100% 42%}
.glow-in{box-shadow:0 0 0 0 transparent;transition:box-shadow 1s ease calc(var(--d,0s) + .3s)}
.on.glow-in,.on .glow-in{box-shadow:0 0 36px 2px color-mix(in srgb,var(--accent) 38%,transparent)}
/* flow: steps in a row (or .down a column) with arrows that draw themselves between them as each step appears */
.flow{display:flex;align-items:stretch;gap:72px}
.flow > *{flex:1;min-width:0;position:relative}
.flow > :not(:first-child)::before{content:"";position:absolute;left:-60px;top:50%;width:44px;height:3px;margin-top:-1.5px;border-radius:2px;
  background:linear-gradient(90deg,var(--accent2),var(--accent));transform:scaleX(0);transform-origin:left;transition:transform .5s cubic-bezier(.4,0,.2,1) calc(var(--d,0s) + .3s)}
.flow > :not(:first-child)::after{content:"";position:absolute;left:-19px;top:50%;margin-top:-8px;border-left:12px solid var(--accent);border-top:8px solid transparent;
  border-bottom:8px solid transparent;opacity:0;transition:opacity .2s ease calc(var(--d,0s) + .75s)}
.flow > .on:not(:first-child)::before{transform:scaleX(1)}
.flow > .on:not(:first-child)::after{opacity:1}
.flow.down{flex-direction:column;gap:64px}
.flow.down > :not(:first-child)::before{left:50%;top:-52px;width:3px;height:36px;margin:0 0 0 -1.5px;transform:scaleY(0);transform-origin:top;
  background:linear-gradient(180deg,var(--accent2),var(--accent))}
.flow.down > :not(:first-child)::after{left:50%;top:-18px;margin:0 0 0 -8px;border-left:8px solid transparent;border-right:8px solid transparent;border-top:12px solid var(--accent);border-bottom:0}
.flow.down > .on:not(:first-child)::before{transform:scaleY(1)}
/* ambient loops: gentle, slow, and always on an inner element (never on the element that has data-c) */
@keyframes h2m-float{0%,100%{transform:translateY(0)}50%{transform:translateY(-10px)}}
@keyframes h2m-pulse{0%,100%{transform:scale(1)}50%{transform:scale(1.07)}}
@keyframes h2m-glow{0%,100%{filter:drop-shadow(0 0 0 transparent)}50%{filter:drop-shadow(0 0 12px color-mix(in srgb,var(--accent) 70%,transparent))}}
@keyframes h2m-flow{to{stroke-dashoffset:-32}}
@keyframes h2m-drift{0%,100%{transform:translate(0,0) scale(1)}50%{transform:translate(36px,-24px) scale(1.1)}}
@keyframes h2m-spin{to{transform:rotate(360deg)}}
.amb-float,.amb-pulse,.amb-drift,.amb-spin{transform-box:fill-box;transform-origin:center}
.amb-float{animation:h2m-float 5s ease-in-out infinite}
.amb-pulse{animation:h2m-pulse 3.6s ease-in-out infinite}
.amb-glow{animation:h2m-glow 3.2s ease-in-out infinite}
.amb-flow{stroke-dasharray:6 10;animation:h2m-flow 1.6s linear infinite}
.amb-drift{animation:h2m-drift 14s ease-in-out infinite}
.amb-spin{animation:h2m-spin 40s linear infinite}
/* a soft light that drifts behind every slide */
#stage::before,#stage::after{content:"";position:absolute;border-radius:50%;pointer-events:none;width:760px;height:760px;animation:h2m-drift 24s ease-in-out infinite}
#stage::before{left:-260px;top:-380px;background:radial-gradient(circle,color-mix(in srgb,var(--accent) 15%,transparent),transparent 66%)}
#stage::after{right:-300px;bottom:-420px;background:radial-gradient(circle,color-mix(in srgb,var(--accent2) 13%,transparent),transparent 66%);animation-delay:-12s}
/* Calm: entrances and slide changes only */
[data-motion=calm] .amb-float,[data-motion=calm] .amb-pulse,[data-motion=calm] .amb-glow,[data-motion=calm] .amb-flow,
[data-motion=calm] .amb-drift,[data-motion=calm] .amb-spin,[data-motion=calm] #stage::before,[data-motion=calm] #stage::after,
[data-motion=calm] .title-slide .glow{animation:none}
@media (prefers-reduced-motion:reduce){.amb-float,.amb-pulse,.amb-glow,.amb-flow,.amb-drift,.amb-spin,#stage::before,#stage::after{animation:none}}
"""

PLAYER_CSS = """
/*h2m:player-css*/
/* review player (hidden in the video) */
#bar{position:fixed;left:0;right:0;bottom:0;height:70px;background:#0b0b0f;color:#e8e8ee;display:flex;align-items:center;gap:8px;padding:6px 14px 0;
  font:14px system-ui,-apple-system,sans-serif;border-top:1px solid #222;transition:transform .3s ease,opacity .3s ease}
#bar button,#bar select{background:#1b1b22;color:inherit;border:1px solid #2c2c36;border-radius:8px;height:36px;min-width:36px;padding:0 10px;cursor:pointer;font:inherit}
#bar select{padding:0 6px;max-width:150px}
#bar button:hover,#bar select:hover{background:#26262f}
#bar button:focus-visible,#bar select:focus-visible,#seek:focus-visible{outline:2px solid #7c83ff;outline-offset:2px}
#bar button[aria-pressed=true]{background:#2c2f6b;border-color:#5b61d6}
#bar button[hidden],#bar select[hidden]{display:none}
#bar .cap{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:#b9b9c6;padding:0 6px}
#bar .pos{font-variant-numeric:tabular-nums;color:#8a8a99;min-width:56px;text-align:right}
#bar .note{color:#8a8a99;font-size:12px;white-space:nowrap}
#seek{position:absolute;left:0;right:0;top:-7px;height:14px;cursor:pointer}
#seek .rail{position:absolute;left:0;right:0;top:5px;height:4px;background:#2a2a35}
#seek .fill{position:absolute;left:0;top:5px;height:4px;width:0;background:#7c83ff}
#seek .tick{position:absolute;top:2px;width:2px;height:10px;background:#0b0b0f}
#seek:hover .rail,#seek:hover .fill{top:4px;height:6px}
#capbox{position:fixed;left:50%;transform:translateX(-50%);bottom:84px;max-width:80%;background:rgba(0,0,0,.72);color:#fff;font:500 18px/1.4 system-ui,sans-serif;
  padding:8px 16px;border-radius:10px;text-align:center;pointer-events:none}
#capbox:empty,#capbox[hidden]{display:none}
@media (max-width:900px){#bar .cap,#bar .note{display:none}#bar .spacer{flex:1}}
@media (max-width:620px){#voice{display:none}}
body.full #frame{inset:0}
body.full #bar{position:fixed;background:rgba(11,11,15,.86);border-top:0;backdrop-filter:blur(6px)}
body.full.idle #bar{transform:translateY(100%);opacity:0}
body.full.idle{cursor:none}
body.full #capbox{bottom:96px;font-size:24px}
body.full.idle #capbox{bottom:28px}
#notice{position:fixed;left:50%;transform:translateX(-50%);bottom:130px;max-width:86%;background:#2c2f6b;color:#fff;font:500 14px/1.4 system-ui,sans-serif;
  padding:9px 16px;border-radius:10px;text-align:center;box-shadow:0 6px 24px rgba(0,0,0,.4)}
#notice[hidden]{display:none}
body.full #notice{bottom:110px}
/*h2m:end*/
"""


def _footer(brand, index, total):
    dots = "".join(f'<i class="{"on" if i == index else ""}"></i>' for i in range(total)) if total > 1 else ""
    from html2mp4 import config
    src = config.logo_for(brand)
    logo = f'<img src="{esc(src)}" alt="">' if src else ""
    return f'<div class="slide-foot"><span>{esc(brand.get("footer_text", ""))}</span><div class="dots">{dots}</div>{logo or "<span></span>"}</div>'


def title_slide(module, brand):
    eyebrow = f'<div class="eyebrow" data-c="0">{esc(module.subtitle)}</div>' if module.subtitle else ""
    return (f'<div class="glow"></div><div class="slide-body">{eyebrow}<h1 data-c="0" data-d="0.2">{esc(module.title)}</h1>'
            f'<div class="rule" data-c="0" data-d="0.5"></div></div>')


def basic_slide(slide):
    """Title with the first sentence; on-screen points spread across the narration, in order."""
    from html2mp4 import script
    beats = script.beats(slide); keys = {script.beat_key(x): x for _, _, x in beats}
    n, items = len(slide.say), slide.show + [x for k, x in keys.items() if k not in {script.beat_key(y) for y in slide.show}]
    if not items:
        return "basic statement", f'<h2 data-c="0">{esc(slide.title)}</h2>'
    # a point that is spoken in a sentence appears on those words; the others are spread across the narration
    spoken_in = [next((j for j, say in enumerate(slide.say) if _contains(say, x)), None) for x in items]
    cue = [sp if sp is not None else min(n - 1, i * n // len(items)) for i, sp in enumerate(spoken_in)]
    stagger = [0 if spoken_in[i] is not None else sum(1 for j in range(i) if cue[j] == cue[i]) * 0.25 + (0.3 if cue[i] == 0 else 0)
               for i in range(len(items))]
    attrs = [f'data-c="{c}"' + (f' data-cue="{esc(x)}"' if sp is not None else "") + (f' data-d="{d:g}"' if d else "")
             for x, c, d, sp in zip(items, cue, stagger, spoken_in)]
    first = {}
    for _, op, x in beats: op not in ("highlight", "focus") and first.setdefault(script.beat_key(x), op)
    attrs = [(f'data-c="0" data-beat="{script.beat_key(x)}"' if first.get(script.beat_key(x)) == "show" else f'{a} data-beat="{script.beat_key(x)}"') if script.beat_key(x) in keys else a
             for x, a in zip(items, attrs)]
    if len(items) <= 6 and all(len(x) <= 60 for x in items):
        cards = "".join(f'<div class="card" {a}><b>{i + 1:02}</b><span>{esc(x)}</span></div>' for i, (x, a) in enumerate(zip(items, attrs)))
        body = f'<div class="cards n{len(items)}">{cards}</div>'
    else:
        body = '<ul class="list">' + "".join(f'<li {a}>{esc(x)}</li>' for x, a in zip(items, attrs)) + "</ul>"
    return "basic", f'<h2 data-c="0">{esc(slide.title)}</h2>{body}'


MOTION_JS = r"""
// The sequence of a slide: "Show now", "Hide" and "Highlight" beats, in order, from the page's h2m-cast. An element with data-beat="name" that is
// first shown by a beat waits for it; one that is hidden by a beat leaves then. (The page's player and the video renderer share this.)
function h2mBeats(id){
  var c = {}; try { c = JSON.parse(document.getElementById('h2m-cast').textContent) || {}; } catch (e) {}
  var row = (c.acts || {})[id] || {}, out = [];
  Object.keys(row).map(Number).sort(function(a, b){ return a - b; }).forEach(function(at){
    row[at].forEach(function(a){ if (!a[0] && a[1].indexOf('wait:')) out.push({at: at, op: a[1].split(':')[0], key: a[1].slice(a[1].indexOf(':') + 1)}); });
  });
  return out;
}
// Do the things a sentence brings wait for their words? Yes when it names several in turn, or when something else is already shown as it starts (a big
// number, then "and a product line…"). A sentence whose only graphic has a word shows it at once: waiting would leave the screen empty.
function h2mByWord(slide, c){
  var norm = function(w){ return w.toLowerCase().replace(/[^a-z0-9]+/g, ''); }, seen = {}, n = 0, other = false;
  [].forEach.call(slide.querySelectorAll('[data-c="' + c + '"]'), function(e){
    var q = e.getAttribute('data-cue'); if (q) { q = norm(q); if (!seen[q]) { seen[q] = 1; n++; } return; }
    if (e.hasAttribute('data-beat') || e.matches('h1,h2,.t-heading,.t-title,.t-eyebrow,.t-display:not(.count)') || e.closest('[data-cue]') || e.querySelector('[data-speaker]') || e.hasAttribute('data-speaker')) return;
    other = true;                                  // (a heading or a character on its own isn't something to look at meanwhile)
  });
  return n > 1 || (n === 1 && other);
}
function h2mStarts(e, beats){ var k = e.getAttribute('data-beat'); if (!k) return ''; for (var i = 0; i < beats.length; i++) if (beats[i].key === k && beats[i].op !== 'highlight' && beats[i].op !== 'focus') return beats[i].op; return ''; }
function h2mPlace(e, beats, ci, done){          // is it on screen at sentence `ci`, once `done` of the slide's beats have happened?
  var on = +e.getAttribute('data-c') <= ci, k = e.getAttribute('data-beat'), hi = false, last = '';
  if (k) {
    if (h2mStarts(e, beats) === 'show') on = false;
    for (var i = 0; i < beats.length && i < done; i++) {
      if (beats[i].op === 'highlight') { last = beats[i].key; continue; }
      if (beats[i].op === 'focus') continue;
      if (beats[i].key === k) on = beats[i].op === 'show';
    }
    hi = on && last === k;
  }
  e.classList.toggle('on', on); e.classList.toggle('h2m-hi', hi);
  return on;
}
// The presenter stands over every slide, except where the slide itself shows that character.
function h2mPresenter(id){
  var p = document.querySelector('#stage > .h2m-presenter'); if (!p) return null;
  p.classList.toggle('away', (p.getAttribute('data-away') || '').split(' ').indexOf(id) >= 0); return p;
}
function h2mActor(slide, name){
  var q = '[data-speaker="' + name + '"]', p = document.querySelector('#stage > .h2m-presenter:not(.away)');
  return (slide && slide.querySelector(q)) || (p && p.querySelector(q)) || null;
}
// Never two of the same character at once. Every picture of one says who it is (data-who); of those showing, the largest stays and the others step aside,
// the presenter too. (The player and the video both do this, so it holds whatever a design or a script puts on a slide.)
function h2mOnlyOne(slide){
  var seen = {}, p = document.querySelector('#stage > .h2m-presenter');
  [].forEach.call(document.querySelectorAll('#stage > .slide:not(.h2m-presenter) [data-who]'), function(e){ if (!slide.contains(e)) e.style.visibility = 'hidden'; });     // (a slide on its way out lets go of its own at once)
  [].forEach.call(slide.querySelectorAll('[data-who]'), function(e){
    if (e.parentElement && e.parentElement.closest('[data-who]')) return;                  // (a part of one already counted)
    e.style.visibility = '';
    for (var n = e; n && n !== slide; n = n.parentElement) if (n.hasAttribute('data-c') && !n.classList.contains('on')) return;
    (seen[e.getAttribute('data-who')] = seen[e.getAttribute('data-who')] || []).push(e);
  });
  Object.keys(seen).forEach(function(who){
    var all = seen[who], big = all.reduce(function(a, b){ return b.offsetWidth * b.offsetHeight > a.offsetWidth * a.offsetHeight ? b : a; });
    all.forEach(function(e){ if (e !== big) e.style.visibility = 'hidden'; });
    if (p && p.querySelector('[data-who="' + who + '"]')) p.classList.add('away');
  });
  if (p) p.style.visibility = p.classList.contains('away') ? 'hidden' : '';                   // at once: the presenter doesn't fade past the one on the slide
}
// The camera: "Focus: name" moves in on that thing until the next Focus (or "Focus: off"); an element with data-focus gets the same by itself, for the
// rest of its own sentence. Positions are read from the layout, so a zoom in progress never disturbs the next one.
function h2mCamera(slide, beats, ci, done){
  var body = slide.querySelector('.slide-body'); if (!body) return;
  var el = null, key = '', late = 0;
  for (var i = 0; i < beats.length && i < done; i++) if (beats[i].op === 'focus') key = beats[i].key;
  if (key && key !== 'off') el = body.querySelector('[data-beat="' + key + '"].on');
  if (!el && !key) [].forEach.call(body.querySelectorAll('[data-focus].on'), function(e){
    if (+e.getAttribute('data-c') === ci && !e.hasAttribute('data-beat')) { el = e; late = (parseFloat(e.style.getPropertyValue('--d')) || 0) + 0.7; } });
  if (!el && key && key !== 'off' && body.querySelector('[data-beat="' + key + '"]')) return;     // what comes next arrives on its word: stay on this shot until it does, then go straight there
  [].forEach.call(body.querySelectorAll('.h2m-focus'), function(e){ if (e !== el) e.classList.remove('h2m-focus'); });
  if (body.__cam === el && (el || body.__camAt === ci + '/' + key)) { body.__camAt = ci + '/' + key; return; }   // the same thing still looked at: its shot carries on (restarting it zoomed out and in again)
  body.__camAt = ci + '/' + key;
  var was = body.__cam, from = 'none'; body.__cam = el; slide.classList.toggle('h2m-zoomed', !!el);
  if (was) {                                         // from wherever the camera is now: back to the whole slide, or straight on to the next thing
    from = getComputedStyle(body).transform; (body.__shots || []).forEach(function(a){ a.cancel(); }); body.__shots = [];
    if (!el && from !== 'none') body.__shots.push(body.animate([{transform: from}, {transform: 'none'}], {duration: 850, easing: 'cubic-bezier(.5,0,.15,1)', fill: 'backwards'}));
  }
  if (!el) return;
  var box = el; while (box && box.offsetWidth === undefined) box = box.parentElement;                        // (a part of a drawing: the drawing)
  var x = 0, y = 0, w = box.offsetWidth, h = box.offsetHeight, W = body.offsetWidth, H = body.offsetHeight;
  for (var n = box; n && n !== body; n = n.offsetParent) { x += n.offsetLeft; y += n.offsetTop; }
  if (!w || !h) return;
  var z = Math.max(1, Math.min(2.6, W * 0.92 / w, (H + 40) * 0.94 / h)), at = function(k, dx){ var s = z * k; return 'translate(' + (W / 2 - (x + w / 2) * s + dx).toFixed(1) + 'px,' + (H / 2 + 8 - (y + h / 2) * s).toFixed(1) + 'px) scale(' + s.toFixed(4) + ')'; };
  // in, a slow drift while it is looked at, and out again after CAM_HOLD seconds at most: a held shot that doesn't move looks frozen
  var IN = 0.95, OUT = 0.95, all = IN + CAM_HOLD + OUT, o = [0, IN / all, (IN + CAM_HOLD) / all, 1], t = {duration: all * 1000, delay: late * 1000, fill: 'backwards'}, ease = 'cubic-bezier(.5,0,.15,1)';
  el.classList.add('h2m-focus'); body.style.transformOrigin = '0 0'; body.__shots = body.__shots || [];
  body.__shots.push(body.animate([{transform: from, offset: o[0], easing: ease}, {transform: at(1, -6), offset: o[1], easing: 'linear'}, {transform: at(1.075, 6), offset: o[2], easing: ease}, {transform: 'none', offset: o[3]}], t));
  var dim = function(e, low){ var full = getComputedStyle(e).opacity; body.__shots.push(e.animate([{opacity: full, offset: o[0]}, {opacity: low, offset: o[1]}, {opacity: low, offset: o[2]}, {opacity: full, offset: o[3]}], t)); };
  [].forEach.call(body.querySelectorAll('[data-c].on'), function(e){ if (e !== el && !e.contains(el) && !el.contains(e) && !(e.parentElement && e.parentElement.closest('[data-c].on') && !e.parentElement.closest('[data-c].on').contains(el))) dim(e, 0.1); });
  var foot = slide.querySelector('.slide-foot'); if (foot) dim(foot, 0);
}
var CAM_HOLD = 4.5;
// Built-in motions of a character's picture (jump, nod...): u runs 0..1 over the motion; each gives [lift (of the picture's height), width, height,
// tilt (degrees), sideways]. The page's player and the video renderer both use these, so they match frame for frame.
var H2M_MOTION = (function(){
  var sm = function(x){ x = Math.max(0, Math.min(1, x)); return x * x * (3 - 2 * x); }, env = function(u){ return Math.sin(Math.PI * u); };
  return {
    jump: function(u){                                   // crouch, spring, hang, land, settle
      var crouch = sm(u / 0.14) * (1 - sm((u - 0.14) / 0.08)), land = sm((u - 0.78) / 0.07) * (1 - sm((u - 0.88) / 0.1));
      var v = Math.max(0, Math.min(1, (u - 0.18) / 0.62)), lift = 0.3 * 4 * v * (1 - v), stretch = Math.sin(Math.PI * v) * 0.07;
      return [lift, 1 + 0.08 * crouch + 0.07 * land - stretch * 0.5, 1 - 0.12 * crouch - 0.1 * land + stretch, 0, 0];
    },
    hop: function(u){ var lift = 0.12 * Math.abs(Math.sin(Math.PI * u)), sq = Math.pow(1 - Math.abs(Math.sin(Math.PI * u)), 3) * 0.06; return [lift, 1 + sq * 0.6, 1 - sq, 0, 0]; },
    nod: function(u){ var dip = Math.max(0, Math.sin(4 * Math.PI * u)) * env(u); return [0, 1 + 0.01 * dip, 1 - 0.045 * dip, 1.2 * dip, 0]; },
    shake: function(u){ return [0, 1, 1, 5 * Math.sin(6 * Math.PI * u) * env(u), 0]; },
    bounce: function(u){ var b = Math.abs(Math.sin(3 * Math.PI * u)) * env(Math.min(1, u * 1.1)); return [0.1 * b, 1 + 0.03 * (1 - b), 1 - 0.05 * (1 - b) * env(u), 0, 0]; },
    wiggle: function(u){ var w = Math.sin(8 * Math.PI * u) * env(u); return [0, 1 + 0.025 * w, 1, 4 * w, 0.01 * w]; },
    spin: function(u){ var c = Math.cos(2 * Math.PI * u); return [0.04 * env(u), (c < 0 ? -1 : 1) * Math.max(0.06, Math.abs(c)), 1, 0, 0]; }
  };
})();
function h2mMotion(name, u){
  var f = H2M_MOTION[name]; if (!f) return '';
  var m = f(Math.max(0, Math.min(1, u)));
  return 'translate(' + (m[4] * 100).toFixed(2) + '%,' + (-m[0] * 100).toFixed(2) + '%) rotate(' + m[3].toFixed(2) + 'deg) scale(' + m[1].toFixed(4) + ',' + m[2].toFixed(4) + ')';
}
"""


PLAYER_JS = r"""/*h2m:player-js*/
/*h2m:motion-here*/
(function(){
  var flat = [], LEAD = 0.25;                       // a word-timed graphic starts this early, so it is readable as the word is heard
  scenes.forEach(function(s, si){ s.chunks.forEach(function(t, ci){ flat.push([si, ci, t]); }); });
  var pos = 0, playing = false, token = 0, timers = [], rate = 1, mode = 'browser', audio = null, studio = null, cued = [], nextAudio = null, retries = 0;
  var $ = function(id){ return document.getElementById(id); };
  var stage = $('stage'), bar = $('bar'), cap = bar.querySelector('.cap'), count = bar.querySelector('.pos'), play = $('play'), capbox = $('capbox');
  var q = new URLSearchParams(location.search), STUDIO = q.get('studio'), VERSION = q.get('v');
  var voiceSel = $('voice'), voice = null, ccOn = false;
  function store(k, v){ try { if (v === undefined) return localStorage.getItem('h2m-' + k); localStorage.setItem('h2m-' + k, v); } catch (e) {} return null; }
  function norm(w){ return w.toLowerCase().replace(/[^a-z0-9]+/g, ''); }
  function wordsOf(text){ var out = [], re = /\S+/g, m; while ((m = re.exec(text))) { var n = norm(m[0]); if (n) out.push([n, m.index]); } return out; }
  function cueIndex(e, text){
    var cue = (e.getAttribute('data-cue') || '').split(/\s+/).map(norm).filter(Boolean); if (!cue.length) return -1;
    var w = wordsOf(text);
    for (var i = 0; i + cue.length <= w.length; i++) { var ok = true; for (var k = 0; k < cue.length; k++) if (w[i + k][0] !== cue[k]) { ok = false; break; } if (ok) return i; }
    return -1;
  }
  var noticeEl = $('notice'), noticeTimer = null;
  function notice(text, ms){ clearTimeout(noticeTimer); noticeEl.textContent = text || ''; noticeEl.hidden = !text; if (text && ms) noticeTimer = setTimeout(function(){ notice(''); }, ms); }
  function clearTimers(){ timers.forEach(clearTimeout); timers = []; }
  function whoNow(){ var f = flat[pos]; return f && (scenes[f[0]].who || {})[f[1]] || ''; }   // who says this sentence ('' = the narrator)
  function whoAt(i){ var f = flat[i]; return f ? (scenes[f[0]].who || {})[f[1]] || '' : null; }
  var SEVERAL = flat.some(function(f, i){ return whoAt(i) !== whoAt(0); });
  function capName(){ var w = whoNow(); return SEVERAL && w && whoAt(pos - 1) !== w ? w + ': ' : ''; }      // a caption says who, when a character starts talking (as the video's captions do)
  function talking(on){                            // a talking character (an animated image) moves only while the voice does: a named
    stage.classList.toggle('speaking', !!on);      // speaker's character only while that speaker talks
    var w = on ? whoNow() : ''; if (w) stage.setAttribute('data-speaker', w); else stage.removeAttribute('data-speaker');
    mouths(on, w);
  }
  var mouthTimer = null, mouthRaf = 0, mouthEls = [];
  function mouths(on, who){          // a character made from a video of someone talking: only its frames with the head facing the viewer
    clearInterval(mouthTimer); mouthTimer = null;
    cancelAnimationFrame(mouthRaf); mouthEls.forEach(function(e){ e.style.animationName = ''; e.style.backgroundPositionX = ''; }); mouthEls = [];
    if (!on) return;
    var use = [];
    document.querySelectorAll('.slide.active .h2m-sprite.h2m-char[data-jawfree]').forEach(function(e){
      if ((e.getAttribute('data-speaker') || '') !== who) return;
      var j = (e.getAttribute('data-jaw') || '').split(',').map(Number), ok = []; j.forEach(function(v, k){ if (v >= 0) ok.push(k); });
      for (var run = [], runs = [], k = 0; k <= j.length; k++) { if (j[k] >= 0) run.push(k); else if (run.length) { runs.push(run); run = []; } }
      runs.sort(function(a, b){ return b.length - a.length; }); ok = runs[0] || [];
      if (ok.length > 1 && j.length > 1) { use.push([e, ok, j.length]); e.style.animationName = 'none'; mouthEls.push(e); }
    });
    if (!use.length) return;
    // the studio voice: the very pictures the video uses, at its frame rate; the browser's voice: there and back through neighbouring pictures
    var path = mode === 'studio' && studio && ((studio.mouth || [])[flat[pos][0]] || [])[flat[pos][1]], t0 = performance.now();
    (function tick(){
      use.forEach(function(u){
        var n = u[1].length, i = Math.floor((performance.now() - t0) / 1000 * 24) % (2 * n - 2), k = u[1][i < n ? i : 2 * n - 2 - i];
        if (path && path.length && audio) k = path[Math.min(path.length - 1, Math.floor(audio.currentTime * 30))];
        u[0].style.backgroundPositionX = (k / (u[2] - 1) * 100) + '%';
      });
      mouthRaf = requestAnimationFrame(tick);
    })();
  }
  function stopAudio(){ talking(false); stopActs(); try { if (window.speechSynthesis) speechSynthesis.cancel(); } catch (e) {} if (audio) { audio.onended = audio.onerror = null; audio.pause(); audio = null; } }
  function dropPreload(){ if (nextAudio) { nextAudio.onerror = null; nextAudio = null; } }

  // ---- characters that act. An action is a clip of the character or a built-in motion of its picture (jump, nod...); it happens between two
  // sentences, as a beat of its own: the narration waits for it. (The video follows the same rule, with the same durations.)
  var cast = {}; try { cast = JSON.parse(document.getElementById('h2m-cast').textContent) || {}; } catch (e) {}
  var acting = null, BEATS = scenes.map(function(s){ return h2mBeats(s.id); }), BEAT_SECONDS = {show: 0.5, hide: 0.5, highlight: 0.3, focus: 0.7};
  function beatsBefore(si, ci){ return BEATS[si].filter(function(b){ return b.at <= ci; }).length; }        // how many have happened once sentence `ci` starts
  function place(si, ci, done){ [].forEach.call(document.getElementById(scenes[si].id).querySelectorAll('[data-c]'), function(e){ h2mPlace(e, BEATS[si], ci, done); }); shoot(si, ci, done); }
  var shot = [0, 0, 0];
  function shoot(si, ci, done){ h2mPresenter(scenes[si].id); h2mOnlyOne(document.getElementById(scenes[si].id)); shot = [si, ci, done]; h2mCamera(document.getElementById(scenes[si].id), BEATS[si], ci, done); }
  // the companion's reaction: it plays under the narration, and nothing waits for it
  function aside(my, si, a){
    var el = actorEl(si, a[0]), sprite = el && spriteOf(el), info = (((cast.actors || {})[a[0]] || {}).actions || {})[a[1]] || {}, t0 = performance.now();
    var vid = el && info.kind === 'clip' ? el.querySelector('video[data-act="' + a[1] + '"]') : null;
    if (vid) {
      var up = function(){ vid.onplaying = null; if (token === my) { el.classList.add('acting'); vid.classList.add('on'); } }; vid.onplaying = up; vid.playbackRate = rate; try { vid.currentTime = 0; } catch (e) {}
      vid.onended = function(){ el.classList.remove('acting'); vid.classList.remove('on'); }; var p = vid.play(); if (p && p.catch) p.catch(function(){}); return;
    }
    if (sprite) (function tick(){ var u = (performance.now() - t0) / 1000 * rate / (info.seconds || 1), go = token === my && u < 1;
      sprite.style.transition = go ? 'none' : ''; sprite.style.transform = go ? h2mMotion(a[1], u) : ''; if (go) requestAnimationFrame(tick); })();
  }
  function actorEl(si, name){ h2mPresenter(scenes[si].id); h2mOnlyOne(document.getElementById(scenes[si].id)); return h2mActor(document.getElementById(scenes[si].id), name); }
  function actsAt(si, ci){                         // what happens before sentence `ci` of slide `si`; an action of a character that isn't on the slide is skipped
    var row = ((cast.acts || {})[scenes[si].id] || {})[ci] || [];
    return row.filter(function(a){ return !a[0] || actorEl(si, a[0]); });
  }
  function spriteOf(el){ return el.classList.contains('h2m-sprite') ? el : (el.querySelector('.h2m-sprite') || el); }
  function openSlide(si){                          // a slide that opens with an action shows up with its characters, before the first sentence
    scenes.forEach(function(s, i){
      var el = document.getElementById(s.id), was = el.classList.contains('active'); el.classList.toggle('active', i === si); el.classList.toggle('past', i < si);
      if (i === si && !was) clipsStart(el); if (i !== si && was) clipsStop(el);
    });
    [].forEach.call(document.getElementById(scenes[si].id).querySelectorAll('[data-speaker]'), function(e){
      for (var n = e; n && n !== stage; n = n.parentElement) if (n.hasAttribute && n.hasAttribute('data-c')) n.classList.add('on');
    });
  }
  function stopActs(){
    if (acting) { cancelAnimationFrame(acting.raf); acting = null; }
    [].forEach.call(stage.querySelectorAll('.h2m-actor.acting'), function(e){ e.classList.remove('acting'); });
    [].forEach.call(stage.querySelectorAll('video.h2m-act'), function(v){ v.classList.remove('on'); v.pause(); });
    [].forEach.call(stage.querySelectorAll('.h2m-sprite'), function(e){ e.style.transform = ''; e.style.transition = ''; });
  }
  // a gesture right before the same character's own line goes with it: he says hi as he waves (the video follows the same rule)
  var TOGETHER = ['wave', 'wink', 'nod', 'wag', 'hop', 'bounce', 'wiggle', 'shake', 'point'], alongUntil = 0;
  function goesWith(si, ci, list){ var a = list[list.length - 1]; return !!(a && a[0] && (scenes[si].who || {})[ci] === a[0] && (a[2] === 'with' || (a[2] !== 'first' && TOGETHER.indexOf(a[1]) >= 0))); }
  function runActs(my, si, list, then){
    var i = 0, ci = flat[pos][1], tail = list === tailOf, done = tail ? beatsBefore(si, ci) : BEATS[si].filter(function(b){ return b.at < ci; }).length;
    (function next(){
      if (token !== my) return;
      if (i >= list.length) { then(); return; }
      if (!list[i][0]) {                             // a beat of the slide: something shows, leaves or is highlighted, or a silence
        var op = list[i][1].split(':')[0], secs = op === 'wait' ? parseFloat(list[i][1].slice(5)) || 0 : BEAT_SECONDS[op] || 0; i++;
        if (/^(show|hide)$/.test(op) && i < list.length && !list[i][0] && list[i][1].split(':')[0] === op) secs = 0.12;     // several at once: almost together (as in the video)
        if (op !== 'wait') place(si, tail ? ci : Math.max(0, ci - 1), ++done);
        timers.push(setTimeout(next, secs * 1000 / rate)); return;
      }
      var a = list[i++], el = actorEl(si, a[0]), info = (((cast.actors || {})[a[0]] || {}).actions || {})[a[1]] || {}, dur = info.seconds || 1, t0 = performance.now();
      var sprite = spriteOf(el), vid = info.kind === 'clip' ? el.querySelector('video[data-act="' + a[1] + '"]') : null;
      if (vid) {                                     // cut to the clip once it is really playing (never a blank frame, never both at once)
        var swap = function(){ vid.onplaying = null; if (!vid.classList.contains('on')) { el.classList.add('acting'); vid.classList.add('on'); } };
        vid.onplaying = swap; setTimeout(swap, 250);
        vid.playbackRate = rate; try { vid.currentTime = 0; } catch (e) {} var p = vid.play(); if (p && p.catch) p.catch(function(){});
      }
      acting = {raf: 0};
      (function tick(){
        if (token !== my) return;
        var u = (performance.now() - t0) / 1000 * rate / dur;
        if (u >= 1) { stopActs(); timers.push(setTimeout(next, 120 / rate)); return; }
        if (!vid) { sprite.style.transition = 'none'; sprite.style.transform = h2mMotion(a[1], u); }
        if (acting) acting.raf = requestAnimationFrame(tick);
      })();
    })();
  }

  // ---- what is on screen at a step. live = while narrating: cued things wait for their word; otherwise they use an estimate.
  // A sentence that brings one graphic shows it as the sentence starts. Only a sentence that names several things in turn
  // ("easy, medium and hard") reveals each on its word. (The video follows the same rule.)
  function listed(si, ci){                        // several different cue phrases in one sentence (two parts of one graphic sharing a cue are one thing)
    return h2mByWord(document.getElementById(scenes[si].id), ci);
  }
  function showStep(live){
    var si = flat[pos][0], ci = flat[pos][1], text = flat[pos][2], many = listed(si, ci); cued = [];
    scenes.forEach(function(s, i){
      var el = document.getElementById(s.id), was = el.classList.contains('active'); el.classList.toggle('active', i === si); el.classList.toggle('past', i < si);
      if (i === si && !was) clipsStart(el); if (i !== si && was) clipsStop(el);
      el.querySelectorAll('[data-c]').forEach(function(e){
        var c = +e.dataset.c, d = parseFloat(e.getAttribute('data-d') || 0), now = i < si || (i === si && c <= ci);
        var isCued = i === si && c === ci && e.hasAttribute('data-cue') && (many || e.hasAttribute('data-exact')) && h2mStarts(e, BEATS[i]) !== 'show';
        if (live && isCued) { cued.push(e); e.classList.remove('on'); if (d) e.style.setProperty('--d', d + 's'); else e.style.removeProperty('--d'); return; }
        if (!live && isCued) { var k = cueIndex(e, text); if (k > 0) d += Math.max(0, k * 0.4 - LEAD); }
        if (d) e.style.setProperty('--d', d + 's'); else e.style.removeProperty('--d');
        if (e.hasAttribute('data-beat')) h2mPlace(e, BEATS[i], i < si ? 1e9 : i === si ? ci : -2, i < si ? 1e9 : i === si ? beatsBefore(si, ci) : 0);
        else e.classList.toggle('on', now);
      });
    });
    shoot(si, ci, beatsBefore(si, ci));
    ui();
  }
  // video clips on a slide play from its start, silently, and only while the module plays (the renderer seeks them frame by frame)
  function clipsOf(el){ return [].slice.call((el || stage).querySelectorAll('video[data-h2m-video]')); }
  function clipsStart(el){ clipsOf(el).forEach(function(v){ v.muted = true; try { v.currentTime = 0; } catch (e) {} if (playing) { var p = v.play(); if (p && p.catch) p.catch(function(){}); } }); }
  function clipsStop(el){ clipsOf(el).forEach(function(v){ v.pause(); }); }
  function clipsRun(on){ clipsOf(document.querySelector('#stage .slide.active')).forEach(function(v){ if (on) { var p = v.play(); if (p && p.catch) p.catch(function(){}); } else v.pause(); }); }
  function reveal(e){ e.classList.add('on'); if (e.hasAttribute('data-who') || e.querySelector('[data-who]')) { h2mPresenter(scenes[shot[0]].id); h2mOnlyOne(document.getElementById(scenes[shot[0]].id)); } if (e.hasAttribute('data-focus') || e.hasAttribute('data-beat')) shoot(shot[0], shot[1], shot[2]); /* (a thing the camera is told to look at may only arrive on its word) */ var i = cued.indexOf(e); if (i >= 0) cued.splice(i, 1); }
  function revealAll(){ cued.slice().forEach(reveal); }
  function ui(){
    var said = capName() + flat[pos][2]; cap.textContent = said; capbox.textContent = ccOn ? said : ''; capbox.hidden = !ccOn;
    count.textContent = (pos + 1) + ' / ' + flat.length; $('seekfill').style.width = ((pos + 1) / flat.length * 100) + '%';
    play.textContent = playing ? 'Pause' : 'Play';
    try { parent.postMessage({html2mp4: 'step', pos: pos, total: flat.length}, '*'); } catch (e) {}
  }

  // ---- narrating
  var tailOf = null;                               // what happens after a slide's last sentence
  function after(my){
    var si = flat[pos][0], last = !flat[pos + 1] || flat[pos + 1][0] !== si, tail = last ? actsAt(si, scenes[si].chunks.length) : [];
    if (tail.length) {
      tailOf = tail; var go = function(){ if (token === my) runActs(my, si, tail, function(){ settle(my); }); };
      if (tail[0][0]) go(); else timers.push(setTimeout(go, gapAfter(si, flat[pos][1]) * 1000 / rate));       // (the sentence gets its breath first, as in the video)
      return;
    }
    settle(my);
  }
  // pauses that follow the writing (the video uses the same rule): longer after a question, an exclamation or a trailing thought;
  // a [pause] written in the script sets its own length, and one at the start of a sentence waits before it
  function dlOf(si, ci){ var o = {}, v = (scenes[si].dl || {})[ci]; (v || '').split(';').forEach(function(p){ var kv = p.split('='); if (kv[1] != null) o[kv[0]] = kv[1]; }); return o; }
  function gapAfter(si, ci){
    var d = dlOf(si, ci), t = (scenes[si].chunks[ci] || '').replace(/["”’')\s]+$/, '');
    var g = /\?$/.test(t) ? 0.85 : /(\.\.\.|…|:|—|–)$/.test(t) ? 0.75 : /!$/.test(t) ? 0.55 : 0.45;
    var nx = (scenes[si].chunks[ci + 1] || '').replace(/^\s*(\[[^\]]*\]\s*)+/, '');
    if (TURN.test(nx)) g = Math.max(g, 0.7);                // a beat before the story turns: "So…", "But…" (the video uses the same list)
    return Math.max(g, parseFloat(d.pause) || 0);          // a written pause lengthens this one, it never shortens it
  }
  var TURN = /^(so|now|but|here's|here is|next|then|and now|okay|ok|alright|meanwhile|finally|in short|the result|the best part|the catch|the twist|which means|that's why|guess what)\b[,!?.…—\s]/i;
  function insideOf(si, ci){                       // pauses written inside a sentence: [[words said before it, seconds], ...]
    return (dlOf(si, ci).at || '').split(',').map(function(x){ var p = x.split(':'); return [parseInt(p[0], 10), parseFloat(p[1]) || 0]; }).filter(function(p){ return p[0] > 0 && p[1]; });
  }
  function beforeOf(si, ci){ return parseFloat(dlOf(si, ci).before) || 0; }
  function settle(my){
    var next = flat[pos + 1], leaving = next && next[0] !== flat[pos][0], h = scenes[flat[pos][0]].hold;
    var gap = Math.max(0, (alongUntil - performance.now()) * rate - 1000 * gapAfter(flat[pos][0], flat[pos][1])) + 1000 * gapAfter(flat[pos][0], flat[pos][1]) + (leaving ? 700 + 1000 * (h != null ? h : (window.__h2mHold || 0)) : 0);     // a slide's own Hold: wins over the Studio's pacing
    timers.push(setTimeout(function(){ if (token !== my || !playing) return; if (pos >= flat.length - 1) { pause(); return; } pos++; playStep(); }, gap / rate));
  }
  function armEstimate(text, my, factor){        // when no word timing is available: appear after about 0.42 s per word
    var inside = insideOf(flat[pos][0], flat[pos][1]);
    cued.slice().forEach(function(e){
      var k = cueIndex(e, text); e._char = k > 0 ? wordsOf(text)[k][1] : 0;
      if (k <= 0) { reveal(e); return; }
      var held = inside.reduce(function(s, p){ return s + (p[0] <= k ? p[1] : 0); }, 0);
      timers.push(setTimeout(function(){ if (token === my) reveal(e); }, (Math.max(0, k * 0.42 - LEAD) * factor + held) / rate * 1000));
    });
  }
  // a character's browser voice: one of its gender (from its real voice), and not the narrator's, so Spotter sounds like a he
  var MALE = /\b(daniel|alex|fred|tom|aaron|arthur|oliver|rishi|gordon|reed|eddy|ralph|rocko|david|mark|guy|george|james|ryan|male)\b/i,
      FEMALE = /\b(samantha|victoria|karen|moira|tessa|fiona|kate|serena|susan|zira|hazel|allison|ava|nicky|catherine|martha|flo|sandy|shelley|aria|jenny|libby|sonia|female)\b/i;
  function charVoice(who){
    var sex = (typeof voiceSex !== 'undefined' && voiceSex[who]) || '', all = speechSynthesis.getVoices().filter(function(v){ return /^en/i.test(v.lang); });
    var fit = all.filter(function(v){ return sex === 'male' ? MALE.test(v.name) && !FEMALE.test(v.name) : sex === 'female' ? FEMALE.test(v.name) : true; });
    return fit.filter(function(v){ return v !== voice; })[0] || fit[0] || null;
  }
  function speakBrowser(my){                       // a sentence with a pause inside it is said in parts
    var text = flat[pos][2], parts = [], from = 0, n = 0, inside = insideOf(flat[pos][0], flat[pos][1]), re = /\S+/g, m;
    while ((m = re.exec(text))) { inside.forEach(function(p){ if (p[0] === n && m.index > from) { parts.push([text.slice(from, m.index), from, p[1]]); from = m.index; } }); n++; }
    parts.push([text.slice(from), from, 0]);
    (function next(i){ speakPart(my, parts[i][0], parts[i][1], i < parts.length - 1 ? function(){
      talking(false); timers.push(setTimeout(function(){ if (token === my) next(i + 1); }, parts[i][2] * 1000 / rate));
    } : function(){ talking(false); revealAll(); after(my); }); })(0);
  }
  function speakPart(my, text, offset, done){
    var u = new SpeechSynthesisUtterance(text);
    if (voice) { u.voice = voice; u.lang = voice.lang; } u.rate = rate;
    var who = whoNow();
    if (who) { var cv = charVoice(who); if (cv) { u.voice = cv; u.lang = cv.lang; } u.pitch = cv && cv !== voice ? 1.08 : 1.2; }   // a character: its own voice, never a pitched-up narrator
    u.onboundary = function(ev){ if (token !== my) return; var ch = offset + (ev.charIndex || 0); cued.slice().forEach(function(e){ if (ch >= e._char) reveal(e); }); };
    u.onstart = function(){ if (token === my) talking(true); };
    u.onend = function(){ if (token === my) done(); };
    u.onerror = function(ev){ if (token !== my || ev.error === 'interrupted' || ev.error === 'canceled') return; done(); };
    speechSynthesis.cancel(); try { speechSynthesis.resume(); } catch (e) {} speechSynthesis.speak(u);
  }
  function preload(){                              // fetch the next sentence while this one plays, so there is no wait between them
    var n = flat[pos + 1]; if (!n || !studio) { dropPreload(); return; }
    var url = studio.urls[n[0]][n[1]]; if (nextAudio && nextAudio._url === url) return;
    var a = new Audio(url); a.preload = 'auto'; a._url = url; nextAudio = a;
  }
  function playStudio(my){
    var si = flat[pos][0], ci = flat[pos][1], url = studio.urls[si][ci], words = (studio.times[si] || [])[ci] || [];
    if (nextAudio && nextAudio._url === url && !nextAudio.error) { audio = nextAudio; nextAudio = null; } else { dropPreload(); audio = new Audio(url); }
    var a = audio, started = false, watchdog = null;
    a.playbackRate = rate; a.preservesPitch = a.webkitPreservesPitch = true;
    cued.forEach(function(e){
      var cue = (e.getAttribute('data-cue') || '').split(/\s+/).map(norm).filter(Boolean), at = 0;
      for (var i = 0; i + cue.length <= words.length; i++) { var ok = true; for (var k = 0; k < cue.length; k++) if (words[i + k][0] !== cue[k]) { ok = false; break; } if (ok) { at = Math.max(0, words[i][1] - LEAD); break; } }
      e._at = at;
    });
    a.addEventListener('playing', function(){ started = true; retries = 0; clearTimeout(watchdog); if (token === my) talking(true); });
    a.onended = function(){ if (token !== my) return; talking(false); revealAll(); after(my); };
    a.onerror = function(){ if (token === my) studioFailed(my); };
    watchdog = setTimeout(function(){ if (token === my && !started) studioFailed(my); }, window.__h2mWatchdogMs || 7000); timers.push(watchdog);   // never wait forever for a sound that isn't coming
    var pr = a.play();
    if (pr && pr.catch) pr.catch(function(err){
      if (token !== my) return;
      if (err && err.name === 'NotAllowedError') { pause(); notice('Your browser blocked the sound. Press Play to start it.', 7000); }
      else if (!err || err.name !== 'AbortError') studioFailed(my);
    });
    preload();
    var cuts = ((studio.cuts || [])[si] || [])[ci] || [], cut = 0;
    function holdAt(){                             // a pause written inside the sentence: the voice waits there
      if (token !== my || cut >= cuts.length || a.paused || a.currentTime < cuts[cut][0]) return;
      var secs = cuts[cut++][1];
      if (secs < 0) { a.currentTime -= secs; return; }      // a silence the voice held too long: skipped, as the video cuts it
      a.pause(); talking(false);
      timers.push(setTimeout(function(){ if (token !== my) return; var p = a.play(); if (p && p.catch) p.catch(function(){ if (token === my) studioFailed(my); }); }, secs * 1000 / rate));
    }
    a.ontimeupdate = holdAt;
    (function loop(){ if (token !== my) return; holdAt(); var t = audio ? audio.currentTime : 0; cued.slice().forEach(function(e){ if (t >= e._at) reveal(e); }); requestAnimationFrame(loop); })();
  }
  // The studio voice stopped working (for example the Studio restarted): say so, reconnect once, and carry on from this sentence.
  function studioFailed(my){
    if (token !== my) return;
    token++; clearTimers(); stopAudio(); dropPreload();
    if (retries >= 1) { retries = 0; giveUp(); return; }
    retries++; studio = null; reconnect(0);
  }
  // A restart of the Studio takes a few seconds, so keep trying for a while before giving up on the studio voice.
  function reconnect(n){
    notice('The studio voice was interrupted. Reconnecting' + (n ? ' (try ' + (n + 1) + ' of 5)' : '') + '…');
    prepareStudio(true).then(function(){ if (playing) playStep(); }, function(e){
      if (e && e.message === 'cancelled') { if (playing) playStep(); return; }
      if (n >= 4) giveUp(); else setTimeout(function(){ reconnect(n + 1); }, 1800);
    });
  }
  function giveUp(){
    studio = null; setStudio(false);
    notice("The studio voice isn't available right now, so your browser's voice is being used. Press Studio voice to try again.", 9000);
    if (playing) playStep();
  }
  function playStep(){
    token++; var my = token; clearTimers(); stopAudio();
    var si = flat[pos][0], ci = flat[pos][1], all = actsAt(si, ci), list = all.filter(function(a){ return a[2] !== 'along'; });
    all.forEach(function(a){ if (a[2] === 'along') aside(my, si, a); });
    if (!list.length) return begin(my);
    var along = goesWith(si, ci, list) ? list[list.length - 1] : null;
    if (ci === 0) { if (list[0][0]) openSlide(si); else { showStep(false); place(si, 0, 0); } }       // opening on a beat: the heading is up while it waits
    runActs(my, si, along ? list.slice(0, -1) : list, function(){
      if (!along) return begin(my);
      var info = (((cast.actors || {})[along[0]] || {}).actions || {})[along[1]] || {};
      alongUntil = performance.now() + (info.seconds || 1) * 1000 / rate + 120;
      runActs(my, si, [along], function(){});
      timers.push(setTimeout(function(){ if (token === my) begin(my); }, 450 / rate));
    });
  }
  function begin(my, waited){
    var b = waited ? 0 : beforeOf(flat[pos][0], flat[pos][1]);
    if (b) {                                         // a [pause] before the sentence: a new slide is already up while it waits
      if (flat[pos][1] === 0) showStep(true);
      timers.push(setTimeout(function(){ if (token === my) begin(my, flat[pos][1] === 0 ? 'shown' : true); }, b * 1000 / rate)); return;
    }
    if (waited !== 'shown') showStep(true);
    var text = flat[pos][2];
    if (mode === 'studio' && studio) return playStudio(my);
    if (window.speechSynthesis && voice) { armEstimate(text, my, 1.7); return speakBrowser(my); }
    armEstimate(text, my, 1); talking(true);                                   // no voices available: silent, paced by reading speed
    timers.push(setTimeout(function(){ if (token === my) { talking(false); revealAll(); after(my); } }, (text.split(/\s+/).length / 2.5 + 0.8 + insideOf(flat[pos][0], flat[pos][1]).reduce(function(s, p){ return s + p[1]; }, 0)) / rate * 1000));
  }
  function pause(){ playing = false; token++; clearTimers(); stopAudio(); clipsRun(false); ui(); }
  // A character's own voice (Groq, ElevenLabs, ...) only exists in the studio voice; the browser can't make it. So when a page has speakers,
  // switch the studio voice on by itself the first time it plays (the browser voice carries on until it's ready).
  var autoStudio = false;
  function wantStudio(){
    if (autoStudio || !STUDIO || mode === 'studio' || studio) return; autoStudio = true;
    if (!scenes.some(function(s){ return Object.keys(s.who || {}).length; })) return;
    notice('This page has characters with their own voices, so the studio voice is being prepared.', 5000);
    prepareStudio().catch(function(){});
  }
  function resume(){ wantStudio(); playing = true; if (pos >= flat.length - 1 && !cued.length) pos = 0; clipsRun(true); playStep(); }
  function go(i){ pos = Math.max(0, Math.min(flat.length - 1, i)); if (playing) playStep(); else { token++; clearTimers(); stopAudio(); showStep(false); } }

  play.onclick = function(){ if (playing) pause(); else resume(); };
  $('prev').onclick = function(){ go(pos - 1); };
  $('next').onclick = function(){ go(pos + 1); };
  var seek = $('seek');
  scenes.forEach(function(s, si){ var first = flat.findIndex(function(f){ return f[0] === si; }); if (first > 0) { var t = document.createElement('i'); t.className = 'tick'; t.style.left = (first / flat.length * 100) + '%'; seek.appendChild(t); } });
  seek.onclick = function(ev){ var r = seek.getBoundingClientRect(); go(Math.floor((ev.clientX - r.left) / r.width * flat.length)); };
  $('speed').onchange = function(){ rate = parseFloat(this.value); store('rate', this.value); if (audio) audio.playbackRate = rate; if (playing) playStep(); };
  var saved = store('rate'); if (saved) { $('speed').value = saved; rate = parseFloat(saved) || 1; }
  $('cc').onclick = function(){ ccOn = !ccOn; this.setAttribute('aria-pressed', ccOn); store('cc', ccOn ? '1' : '0'); ui(); };
  if (store('cc') === '1') { ccOn = true; $('cc').setAttribute('aria-pressed', 'true'); }

  // ---- the browser's own voice (a preview: the video uses the studio voice)
  function loadVoices(){
    if (!window.speechSynthesis) { voiceSel.hidden = true; return; }
    var all = speechSynthesis.getVoices().filter(function(v){ return /^en/i.test(v.lang); });
    if (!all.length) { voiceSel.hidden = true; return; }
    var prefer = [/natural|neural|online/i, /Google US English/i, /Samantha|Ava|Allison|Aria|Jenny|Daniel/i, /en[-_]US/i];
    var rank = function(v){ for (var i = 0; i < prefer.length; i++) if (prefer[i].test(v.name) || prefer[i].test(v.lang)) return i; return 9; };
    all.sort(function(a, b){ return rank(a) - rank(b) || a.name.localeCompare(b.name); });
    var want = store('voice');
    voice = all.filter(function(v){ return v.name === want; })[0] || all[0];
    voiceSel.innerHTML = ''; all.forEach(function(v){ var o = document.createElement('option'); o.value = v.name; o.textContent = v.name.replace(/^(Microsoft|Google)\s+/, ''); voiceSel.appendChild(o); });
    voiceSel.value = voice.name; voiceSel.hidden = false;
  }
  voiceSel.onchange = function(){ voice = speechSynthesis.getVoices().filter(function(v){ return v.name === voiceSel.value; })[0] || voice; store('voice', voiceSel.value); if (playing && mode === 'browser') playStep(); };
  if (window.speechSynthesis) { loadVoices(); speechSynthesis.onvoiceschanged = loadVoices; } else voiceSel.hidden = true;

  // ---- the studio voice (only when this page is open inside the Studio, which can make it)
  var sv = $('studiovoice'), preparing = null, cancelPrep = null, base = STUDIO ? '/api/projects/' + encodeURIComponent(STUDIO) : '';
  function setStudio(on, label){ mode = on ? 'studio' : 'browser'; sv.setAttribute('aria-pressed', on); sv.textContent = label || 'Studio voice'; voiceSel.disabled = on; if (!on) dropPreload(); }
  function showPrep(s){ sv.textContent = s.total ? 'Preparing ' + s.done + '/' + s.total : 'Preparing…'; notice(s.label + (playing && mode !== 'studio' ? ' Meanwhile your browser voice is playing.' : '')); }
  function prepareStudio(quiet){
    if (preparing) return preparing;
    var cancelled = false, timer = null; sv.textContent = 'Preparing…';
    preparing = new Promise(function(resolve, reject){
      cancelPrep = function(){ cancelled = true; clearTimeout(timer); reject(new Error('cancelled')); };
      var json = function(r){ return r.json().then(function(j){ if (!r.ok) throw new Error(j.detail || 'failed'); return j; }); };
      function finish(s){ studio = s; resolve(); }
      function poll(id){
        if (cancelled) return;
        fetch('/api/narration/' + id).then(json).then(function(s){
          if (cancelled) return;
          if (s.status === 'failed') throw new Error(s.error || 'failed');
          if (s.status === 'done') return finish(s);
          showPrep(s); timer = setTimeout(function(){ poll(id); }, 600);
        }).catch(function(e){ if (!cancelled) reject(e); });
      }
      fetch(base + '/narration' + (VERSION ? '?v=' + encodeURIComponent(VERSION) : ''), {method: 'POST'}).then(json).then(function(j){
        if (cancelled) return;
        if (j.ready) finish(j.ready); else poll(j.id);
      }).catch(function(e){ if (!cancelled) reject(e); });
    }).then(function(){ preparing = null; cancelPrep = null; setStudio(true); notice(''); },
            function(e){
              preparing = null; cancelPrep = null; var byUser = e && e.message === 'cancelled';
              if (!quiet || byUser) setStudio(false);                                  // while reconnecting, keep the studio voice selected until we give up
              if (byUser) notice(''); else if (!quiet) notice('The studio voice could not be prepared: ' + (e && e.message || e), 9000);
              throw e; });
    return preparing;
  }
  if (STUDIO) {
    sv.hidden = false; sv.title = 'Hear the same voice the video will use';
    sv.onclick = function(){
      if (preparing) { cancelPrep(); return; }                                        // click again while preparing to cancel
      if (mode === 'studio') { setStudio(false); notice('Using your browser voice' + (playing ? ' from the next sentence.' : '.'), 3000); return; }
      if (studio) { setStudio(true); notice('Studio voice' + (playing ? ' from the next sentence.' : ' on.'), 3000); return; }
      prepareStudio().catch(function(){});                                           // a playing narration keeps going and switches at the next sentence
    };
  }

  // ---- full screen, and a bar that gets out of the way
  var idleTimer = null;
  function awake(){ document.body.classList.remove('idle'); clearTimeout(idleTimer); if (document.body.classList.contains('full')) idleTimer = setTimeout(function(){ document.body.classList.add('idle'); }, 2600); }
  function fullscreen(){
    var d = document, root = d.documentElement;
    if (d.fullscreenElement) { d.exitFullscreen(); return; }
    var r = root.requestFullscreen ? root.requestFullscreen() : null;
    if (r && r.catch) r.catch(function(){ try { parent.postMessage({html2mp4: 'fullscreen'}, '*'); } catch (e) {} });
    else if (!r) { try { parent.postMessage({html2mp4: 'fullscreen'}, '*'); } catch (e) {} }
  }
  $('fs').onclick = fullscreen;
  document.addEventListener('fullscreenchange', function(){ document.body.classList.toggle('full', !!document.fullscreenElement); fit(); awake(); });
  ['mousemove', 'mousedown', 'touchstart'].forEach(function(n){ addEventListener(n, awake); });
  addEventListener('keydown', function(e){
    awake();
    if (e.target && /^(SELECT|INPUT|TEXTAREA)$/.test(e.target.tagName)) return;
    if (e.key === 'ArrowRight') go(pos + 1); else if (e.key === 'ArrowLeft') go(pos - 1);
    else if (e.code === 'Space') { e.preventDefault(); play.click(); }
    else if (e.key === 'f' || e.key === 'F') fullscreen(); else if (e.key === 'c' || e.key === 'C') $('cc').click();
  });
  addEventListener('message', function(e){
    if (!e.data) return;
    if (e.data.html2mp4 === 'go') { pause(); go(e.data.pos); }
    else if (e.data.html2mp4 === 'pause') pause();
  });
  function fit(){
    var h = document.body.classList.contains('full') ? 0 : 70;
    stage.style.transform = 'scale(' + Math.min(innerWidth / __W__, (innerHeight - h) / __H__) + ')';
  }
  addEventListener('resize', fit); fit(); showStep(false);
})();
/*h2m:end*/
""".replace("__W__", str(STAGE_W)).replace("__H__", str(STAGE_H))


PLAYER_BAR_HTML = """<!--h2m:bar--><div id="capbox" hidden></div><div id="notice" role="status" hidden></div>
<div id="bar">
<div id="seek" role="presentation" title="Click to jump"><div class="rail"></div><div class="fill" id="seekfill"></div></div>
<button id="prev" aria-label="Previous step" title="Previous (←)">‹</button><button id="play" title="Play or pause (space)">Play</button><button id="next" aria-label="Next step" title="Next (→)">›</button>
<span class="cap"></span>
<select id="speed" aria-label="Speed" title="Speaking speed"><option value="0.75">0.75×</option><option value="1" selected>1×</option><option value="1.25">1.25×</option><option value="1.5">1.5×</option></select>
<select id="voice" aria-label="Voice" title="Your browser's voice (a preview)" hidden></select>
<button id="studiovoice" hidden aria-pressed="false">Studio voice</button>
<button id="cc" aria-pressed="false" title="Captions (C)">CC</button>
<button id="fs" aria-label="Full screen" title="Full screen (F)">⤢</button>
<span class="pos"></span></div><!--/h2m:bar-->"""

PROJECT_RE = re.compile(r'(<script type="application/json" id="html2mp4-project">)(.*?)(</script>)', re.S)
FONTS_RE = re.compile(r'<style id="html2mp4-fonts">.*?</style>\n?|<link[^>]*fonts\.(?:googleapis|gstatic)\.com[^>]*>\n?', re.S)


PLAYER_PARTS = (re.compile(r"<!--h2m:bar-->.*?<!--/h2m:bar-->\n?", re.S), re.compile(r"/\*h2m:player-css\*/.*?/\*h2m:end\*/", re.S),
                re.compile(r"/\*h2m:player-js\*/.*?/\*h2m:end\*/", re.S))


HOLD_RE = re.compile(r'<script id="h2m-hold">.*?</script>\n?', re.S)


def with_hold(page, seconds):
    """Tell the page's player how long to hold every finished slide, from the Studio's pacing setting (a slide's own Hold: still wins).
    Applied when the page is shown or downloaded, so changing the setting needs no redesign."""
    page = HOLD_RE.sub("", page)
    if not seconds or "</head>" not in page: return page
    return page.replace("</head>", f'<script id="h2m-hold">window.__h2mHold={float(seconds):g};</script>\n</head>', 1)


def fingerprint(page):
    """A hash of the page without its project block, its font links or its player, so a file can tell whether it was edited after the
    Studio made it (and still match after fonts are embedded for download or the player is brought up to date)."""
    import hashlib
    page = HOLD_RE.sub("", FONTS_RE.sub("", PROJECT_RE.sub(r"\1\3", page)))
    for part in PLAYER_PARTS: page = part.sub("", page)
    return hashlib.sha256(page.encode()).hexdigest()


def _marked(text, start, end="/*h2m:end*/"): return text[text.index(start): text.index(end) + len(end)]


def refresh_media(page):
    """A page made before characters talked by switching rows (not by a second layer over the first, which showed both: two tails,
    a doubled outline) gets the current character styles. Nothing else changes."""
    if 'name="generator" content="html2mp4' not in page: return page
    from html2mp4 import media
    out = re.sub(r"/\*h2m:media\*/.*?/\*h2m:end\*/", lambda m: media.SPRITE_CSS, page, count=1, flags=re.S)
    m = re.search(r"var voices = (\{.*?\});\n", out)
    if m and "var voiceSex" not in out:                                   # each character's gender, for the player's browser voice
        try: sexes = {k: voice_sex(v) for k, v in json.loads(m.group(1)).items()}
        except ValueError: sexes = None
        if sexes is not None: out = out[:m.end()] + f"var voiceSex = {json.dumps(sexes, ensure_ascii=False)};\n" + out[m.end():]
    # a character stands on the right, looking into the slide: pages made when the companion was on the left (its back to the content) are moved over
    out = out.replace(".h2m-companion{position:absolute;left:12px;bottom:10px;width:92px;z-index:3} .h2m-companion > *{width:100%}",
                      ".h2m-companion{position:absolute;right:12px;bottom:10px;width:92px;z-index:3} .h2m-companion > *{width:100%}\n.slide:has(> .h2m-companion) .slide-foot{flex-direction:row-reverse}")
    out = media.refresh_jaws(_refresh_delivery(say_who(out)))
    return re.sub(r'(\.h2m-sprite\.h2m-char\[data-speaker=("[^"]*")\])::after\{opacity:1\}', r"\1{background-position-y:100%}", out)


def _refresh_delivery(page):
    """A page made when a [pause] inside a line was moved to its end gets its pauses where the script has them. Only the pauses, pace and
    tone are replaced, and only when the page's sentences are still exactly the script's."""
    from html2mp4 import script
    data = read_project(page); block = re.search(r"var scenes = \[\n(.*?)\n\];", page, re.S)
    if not data or not block or not script.TAG.search(data["script"]): return page
    try: new = re.search(r"var scenes = \[\n(.*?)\n\];", scenes_js(script.parse(data["script"])), re.S).group(1)
    except Exception: return page                                            # noqa: BLE001 — a script of another time: the page stays as it is
    bare = lambda t: re.sub(r' dl:\{[^}]*\},| feel:"(?:[^"\\]|\\.)*",', "", t)
    plain = lambda t: re.sub(r"\]+ ", "", bare(t))                             # ("[pause]] One" used to leave a "] " in the narration)
    if new == block.group(1) or plain(new) != plain(block.group(1)): return page
    return page[:block.start(1)] + new + page[block.end(1):]


def refresh_player(page):
    """Bring a module made by the Studio up to the current player (full screen, voices, fixes). Only the player is replaced: the slides are
    untouched, and a file that isn't one of ours is returned as it is. Older modules are recognised by their layout."""
    if 'name="generator" content="html2mp4' not in page: return page
    page = refresh_media(page)
    clean = (read_project(page) or {}).get("edited") is False
    css, js = _marked(PLAYER_CSS, "/*h2m:player-css*/"), _marked(PLAYER_JS, "/*h2m:player-js*/")
    out = page
    if "<!--h2m:bar-->" in out:
        out = PLAYER_PARTS[0].sub(lambda m: PLAYER_BAR_HTML + "\n", out, count=1)
        out = PLAYER_PARTS[1].sub(lambda m: css, out, count=1)
        out = PLAYER_PARTS[2].sub(lambda m: js, out, count=1)
    else:                                                                            # made before the player had markers
        out = out.replace('<div id="capbox" hidden></div>\n', "")
        out = re.sub(r'<div id="bar">.*?<span class="(?:count|pos)"></span></div>', lambda m: PLAYER_BAR_HTML, out, count=1, flags=re.S)
        out, n = re.subn(r"/\* review player \(hidden in the video\) \*/.*?body\.full\.idle #capbox\{[^}]*\}\n?", lambda m: css + "\n", out, count=1, flags=re.S)
        if not n: out = re.sub(r"/\* review player \(hidden in the video\) \*/.*?#bar \.count\{[^}]*\}\n?", lambda m: css + "\n", out, count=1, flags=re.S)
        out = re.sub(r"\(function\(\)\{\n  var flat = \[\];.*\}\)\(\);\n", lambda m: js + "\n", out, count=1, flags=re.S)
        out = out.replace("#frame{position:fixed;inset:0 0 64px 0;", "#frame{position:fixed;inset:0 0 70px 0;")
    if clean and out != page and PROJECT_RE.search(out):                              # a file the Studio wrote and nobody changed stays "unedited"
        data = json.loads(PROJECT_RE.search(out).group(2)); data["fingerprint"] = fingerprint(out)
        enc = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
        out = PROJECT_RE.sub(lambda m: m.group(1) + enc + m.group(3), out, count=1)
    return out


def read_project(page):
    """The project data embedded in a module made by the Studio ({"script", "slides", ...}), or None. Adds "edited": whether the page
    was changed after the Studio wrote it."""
    m = PROJECT_RE.search(page)
    if not m or not m.group(2).strip(): return None
    try: data = json.loads(m.group(2))
    except ValueError: return None
    if not isinstance(data, dict) or not isinstance(data.get("script"), str): return None
    data["edited"] = data.get("fingerprint") != fingerprint(page)
    return data


def _voice_of(name, spec):
    """The voice a character speaks with: the one the script gave it, else the one set in the media library, else the default character voice."""
    from html2mp4 import cli, media, script
    if spec and cli.split_voice(spec)[0] != script.OWN_VOICE: return spec
    try: own = script.voice_id(media.actor_voice(name) or script.DEFAULT_CHARACTER_VOICE)
    except script.ScriptError: own = script.voice_id(script.DEFAULT_CHARACTER_VOICE)
    if not spec: return own
    (base, st, pace), (_, more, quicker) = cli.split_voice(own), cli.split_voice(spec)                  # "same, pitch +2, pace 1.1": on top of what it has
    return cli.join_voice(base, max(-12.0, min(12.0, st + more)), round(pace * quicker, 3))


def voice_sex(spec):
    """'male', 'female' or '' for a voice spec, so the player's browser voice can match a character (Spotter is a he)."""
    from html2mp4 import cli, elevenlabs, googlevoice, groqvoice
    base = cli.split_voice(spec)[0]
    if base.startswith("gq:"): d = groqvoice.VOICES.get(base[3:], "")
    elif base.startswith("gg:"): return "female" if base[3:] in googlevoice.FEMALE else "male" if base[3:] in googlevoice.VOICES else ""
    elif base.startswith("el:"):
        d = (elevenlabs.PREMADE.get(base[3:]) or ("", ""))[1]
        if not d:                                                     # a voice of the account's own (a clone): its listing says
            try: d = next((v["desc"] for v in elevenlabs.voices() if v["id"] == base[3:]), "")
            except Exception: d = ""                                  # noqa: BLE001
    else: return "male" if base[:2] in ("am", "bm") else "female" if base[:2] in ("af", "bf") else ""
    return "female" if "female" in d.lower() else "male" if "male" in d.lower() else ""


def transition_attr():
    from html2mp4 import config
    return "" if config.transition() == "fade" else f' data-transition="{config.transition()}"'


def scenes_js(module):
    """The narration as the page's script: `var voices` (the speakers other than the narrator and their voices, when there are any) and
    `var scenes`, one entry per slide with its sentences verbatim, its own hold, who says which sentence (`who`, by index) and how a
    sentence is delivered (`dl`, by index: pauses, pace and tone written into the script)."""
    ids = scene_ids(module)
    chunks = ([module.intro] if module.intro else []) + [s.say for s in module.slides]
    holds = ([None] if module.intro else []) + [s.hold for s in module.slides]
    whos = ([module.intro_speakers] if module.intro else []) + [s.speakers for s in module.slides]
    dls = ([getattr(module, "intro_delivery", {})] if module.intro else []) + [getattr(s, "delivery", {}) for s in module.slides]
    voices = {k: _voice_of(k, v) for k, v in (module.voices or {}).items() if any(k in w for w in whos)}
    feels = ([""] if module.intro else []) + [getattr(s, "feel", "") for s in module.slides]; whole = getattr(module, "feel", "")
    def one(sid, c, h, w, d, f):
        who = {str(i): x for i, x in enumerate(w) if x}
        dl = {str(i): x for i, x in (d or {}).items() if x}
        return (f"  {{id:'{sid}', {f'hold:{h:g}, ' if h is not None else ''}{f'feel:{json.dumps(f or whole, ensure_ascii=False)}, ' if f or whole else ''}{f'who:{json.dumps(who, ensure_ascii=False)}, ' if who else ''}"
                f"{f'dl:{json.dumps(dl)}, ' if dl else ''}chunks:{json.dumps(c, ensure_ascii=False)}}}")
    body = ",\n".join(one(*x) for x in zip(ids, chunks, holds, whos, dls, feels))
    sexes = {k: voice_sex(v) for k, v in voices.items()}
    head = (f"var voices = {json.dumps(voices, ensure_ascii=False)};\nvar voiceSex = {json.dumps(sexes, ensure_ascii=False)};\n") if voices else ""
    return (head + f"var scenes = [\n{body}\n];").replace("</", "<\\/")      # "</" escaped so it can't end the script block


REACTIONS = (("playful funny cheeky", ("big laugh", "laugh", "hop")), ("excited upbeat cheerful energy", ("excited", "dance", "hop")), ("proud momentum", ("excited", "bounce")),
             ("curious puzzled thoughtful", ("think", "wiggle")), ("warm friendly smile", ("wag", "wink", "nod")))       # how a companion takes a slide, from its Feel: line


def pictured(inner, who):
    """Is there a picture of this character on the slide already ("Spotter waving")?"""
    from html2mp4 import media
    cast = characters_in(); return any(cast.get(i, "").casefold() == who.casefold() for i in media.asset_ids(inner))


def characters_in():
    """{picture id: character}: every picture of a character in the library, its poses ("Spotter waving") as well as the one that talks. A pose is
    a cut-out picture with the character's name, however it was filed; an opaque one (a screenshot of a product with the same name) isn't."""
    from html2mp4 import media
    items = media.listing(); names = {str(i["speaker"]).strip() for i in items if str(i.get("speaker") or "").strip() and (i.get("animated") or {}).get("mode") == "character"}
    return {i["id"]: n for i in items for n in names if str(i.get("speaker") or "").strip().casefold() == n.casefold() or ((i.get("kind") == "mascot" or (i.get("transparent") and i.get("kind") not in ("logo", "icon", "photo", "background", "map"))) and re.search(rf"\b{re.escape(n)}\b", i["name"], re.I))}


def say_who(page):
    """Mark every picture of a character with who it is, so there is never two of one on screen (h2mOnlyOne)."""
    who = characters_in()
    if not who: return page
    return re.sub(r'data-asset="([^"]+)"(?! data-who=)', lambda m: m.group(0) + (f' data-who="{esc(who[m.group(1)])}"' if m.group(1) in who else ""), page)


def companion_reacts(cast, module, i, motions):
    """The companion moves once on a slide, as its second sentence starts. Nothing waits for it: it happens under the narration ("along")."""
    s, who = module.slides[i], module.companion; feel = (s.feel or module.feel or "").lower()
    act = next(a for words, acts in (*REACTIONS, ("", ("nod",))) if not words or any(w in feel for w in words.split()) for a in acts if a in motions)
    cast["actors"].setdefault(who, {"item": None, "actions": {}})["actions"][act] = {"kind": "motion", "seconds": float(motions[act])}
    cast["acts"].setdefault(f"s{i + 1}", {}).setdefault(str(min(1, len(s.say) - 1)), []).append([who, act, "along"])


def presenter_reacts(cast, module, i, who, have, clips):
    """What the presenter does on a slide besides talking: one reaction to its mood, and on a long slide a nod near the end. Never over its own words,
    and never when the script already says what it does here."""
    s = module.slides[i]
    if any(a["who"] == who for a in s.acts): return
    feel, free = (s.feel or module.feel or "").lower(), [k for k in range(len(s.say)) if s.speaker(k) != who]
    mood = [a for words, acts in REACTIONS if any(w in feel for w in words.split()) for a in acts if a in have] + ["nod"]
    if i and len(mood) > 2 and i % 2: mood = mood[1:]                                  # (neighbours don't all do the same thing)
    plan = [(free[min(1, len(free) - 1)], mood[0])] if free else []
    if len(free) > 4: plan.append((free[-2], "nod"))
    for at, act in plan:
        clip = act in clips
        cast["actors"].setdefault(who, {"item": None, "actions": {}})["actions"][act] = {"kind": "clip" if clip else "motion", "seconds": float(have[act])}
        cast["acts"].setdefault(f"s{i + 1}", {}).setdefault(str(at), []).append([who, act, "along"])
        if clip: cast["clips"].setdefault(who, set()).add(act)


def assemble(module, brand, slides, css="", motion="lively", project=None):
    """Build the module document. `slides` is a list of (layout_class, inner_html), one per content slide.
    `project` (script text, slide designs...) is embedded so the file can be opened again as an editable project."""
    ids = scene_ids(module)
    total = len(module.slides)
    sections = []
    from html2mp4 import media
    cast = media.cast_for(module)                             # what the characters in this module do, resolved against the media library
    defs = {}                                                 # an animated picture used on several slides is in the page once
    from html2mp4 import script as _s
    lead0 = _s.presenter_of(module); host0 = media.actor(lead0[0]) if lead0 else None
    if module.intro:
        # the title slide is built here, not designed: a character that speaks or acts on it is placed beside the title, so it is
        # seen (and its actions play) like on any other slide
        who = next((n for n in [*(module.intro_speakers or []), *(a["who"] for a in (module.intro_acts or []))] if n and media.actor(n)), None)
        actor = media.actor(who) if who else None
        if actor and host0 and actor["id"] == host0["id"]: actor = None       # the presenter is there already
        extra = f'<img data-asset="{esc(actor["id"])}" class="title-actor" alt="{esc(who)}" data-c="0" data-d="0.4">' if actor else ""
        inner = media.resolve(extra, clips=cast["by_slide"].get("s0", {}), defs=defs)[0] if extra else ""
        sections.append(f'<section class="slide title-slide{" has-actor" if actor else ""}" id="s0">{title_slide(module, brand)}{inner}{_footer(brand, -1, 0)}</section>')
    from html2mp4 import config, kit, script
    lead = script.presenter_of(module); host = media.actor(lead[0]) if lead else None; away = []
    if host:
        have = media.actions_of(host); clips = {a for a in (host.get("actions") or {}) if a in have}
        for i, (_, inner) in enumerate(slides):
            if f'data-asset="{host["id"]}"' in inner or pictured(inner, lead[0]): away.append(f"s{i + 1}")          # a slide designed with the character on it keeps it there
            else: presenter_reacts(cast, module, i, lead[0], have, clips)
    mate = media.actor(module.companion) if getattr(module, "companion", "") else None
    for i, (layout, inner) in enumerate(slides):
        inner = kit.expand(inner, config.logo_for(brand) or "")
        with_mate = mate and not (host and host["id"] == mate["id"]) and module.companion not in module.slides[i].cast() and f'data-asset="{mate["id"]}"' not in inner and not pictured(inner, module.companion)
        if with_mate: companion_reacts(cast, module, i, media.MOTIONS)
        inner = media.resolve(inner, clips=cast["by_slide"].get(f"s{i + 1}", {}), defs=defs)[0]       # library images go into the page itself, so it travels with them
        corner = ""
        if with_mate: corner = '<div class="h2m-companion">' + media.resolve(f'<img data-asset="{esc(mate["id"])}" alt="{esc(module.companion)}">', clips={module.companion: set()}, defs=defs)[0] + "</div>"
        sections.append(f'<section class="slide {esc(layout)}" id="s{i + 1}"><div class="slide-body">{inner}</div>{corner}'
                        f'{_footer(brand, i, total)}</section>')
    stage_class, before = "", kit.living() if config.background() == "living" and motion != "calm" else ""
    if host:
        acting = set(cast["clips"].get(lead[0], set())); stage_class = f' class="with-presenter-{lead[1]}" style="--pz:{script.presenter_zone(lead)}px"'
        pic = media.resolve(f'<img data-asset="{esc(host["id"])}" alt="{esc(lead[0])}">', clips={lead[0]: acting}, defs=defs)[0]
        sections.append(f'<div class="slide active h2m-presenter {lead[1]}" data-away="{" ".join(away)}" style="--pw:{lead[2]}px{f";--pb:-{lead[2] * .3:.0f}px" if lead[3] else ""}">{pic}</div>')
    sections = [say_who(x) for x in sections]
    scene_js = scenes_js(module)
    pictures_css = "\n".join(f".h2m-pic-{k}{{background-image:url({v})}}" for k, v in defs.items())
    source = json.dumps(module.to_dict(), ensure_ascii=False).replace("</", "<\\/")
    cast_html = ('<script type="application/json" id="h2m-cast">' + json.dumps({"actors": cast["actors"], "acts": cast["acts"]}, ensure_ascii=False).replace("</", "<\\/") + "</script>"
                 if cast["acts"] else "")
    faces, covered = font_faces(brand)
    page = f"""<!DOCTYPE html>
<html lang="en" data-motion="{'calm' if motion == 'calm' else 'lively'}"{transition_attr()}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="generator" content="html2mp4 {__version__}">
<title>{esc(module.title)}</title>
{fonts_link(brand, covered)}
<style>
{faces}
{theme_css(brand)}
{kit.CSS}
{css}
{media.speaker_css(module.voices)}
{pictures_css}
</style>
</head>
<body>
<div id="frame"><div id="stage"{stage_class}>{before}
{chr(10).join(sections)}
</div></div>
{PLAYER_BAR_HTML}
<script type="application/json" id="html2mp4-source">{source}</script>
{cast_html}
<script type="application/json" id="html2mp4-project"></script>
<script>
{scene_js}
{PLAYER_JS}
</script>
</body>
</html>
"""
    if project is not None:
        data = json.dumps({**project, "fingerprint": fingerprint(page), "generator": f"html2mp4 {__version__}"}, ensure_ascii=False).replace("</", "<\\/")
        page = PROJECT_RE.sub(lambda m: m.group(1) + data + m.group(3), page, count=1)
    return page


def embed_fonts(page, fetch=None):
    """Make a module work offline: the Google Fonts it links to are fetched once and embedded. If anything fails the page is returned unchanged."""
    import base64, urllib.request
    link = re.search(r'<link[^>]*href="(https://fonts\.googleapis\.com/css2\?[^"]+)"[^>]*>', page)
    if not link: return page
    def get(url, ua=False):
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"} if ua else {})
        with urllib.request.urlopen(req, timeout=12) as r: return r.read()
    fetch = fetch or get
    try:
        css = fetch(link.group(1).replace("&amp;", "&"), True).decode()
        def inline(m):
            data = fetch(m.group(1))
            return f"url(data:font/woff2;base64,{base64.b64encode(data).decode()})"
        css = re.sub(r"url\((https://fonts\.gstatic\.com/[^)]+)\)", inline, css)
    except Exception:
        return page
    page = re.sub(r'<link[^>]*fonts\.(?:googleapis|gstatic)\.com[^>]*>\n?', "", page)
    return page.replace("<style>", f'<style id="html2mp4-fonts">\n{css}\n</style>\n<style>', 1)


def basic_module(module, brand, motion="lively", script_text=None):
    """A complete module using the built-in layout (no AI)."""
    project = {"script": script_text, "slides": None, "brand": brand.get("kit_name", "")} if script_text is not None else None
    return assemble(module, brand, [basic_slide(s) for s in module.slides], motion=motion, project=project)


def _cue_words(text): return [w for w in (re.sub(r"[^a-z0-9]+", "", x.lower()) for x in text.split()) if w]


def _contains(sentence, phrase):
    words, cue = _cue_words(sentence), _cue_words(phrase)
    return any(words[i:i + len(cue)] == cue for i in range(len(words) - len(cue) + 1))


class _Reveals(__import__("html.parser", fromlist=["HTMLParser"]).HTMLParser):
    """Collects, per slide, every element's data-c / data-cue (any quoting style)."""
    def __init__(self):
        super().__init__(convert_charrefs=True); self.slides, self.current = {}, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "section" and a.get("id"): self.current = a["id"]; self.slides[self.current] = []
        elif self.current and "data-c" in a: self.slides[self.current].append((a["data-c"], a.get("data-cue")))

    def handle_endtag(self, tag):
        if tag == "section": self.current = None


def check_detailed(html_text, module):
    """Problems that would make the module unusable for video, as [(slide id or "", message)]; empty when fine."""
    from html2mp4.cli import load_scenes, ConversionError
    try:
        scenes = load_scenes(html_text)
    except ConversionError as e:
        return [("", str(e))]
    problems = []
    expected = ([module.intro] if module.intro else []) + [s.say for s in module.slides]
    if [s["chunks"] for s in scenes] != expected:
        problems.append(("", "The narration in the page doesn't match the script."))
    parser = _Reveals(); parser.feed(html_text)
    for sid, chunks in zip(scene_ids(module), expected):
        reveals = parser.slides.get(sid)
        if reveals is None: problems.append((sid, f"Slide {sid} is missing.")); continue
        steps = {int(c) for c, _ in reveals if str(c).isdigit()}
        bad = sorted(c for c in steps if c >= len(chunks))
        if bad: problems.append((sid, f"Slide {sid} reveals content on narration step {bad[0]}, but it only has steps 0 to {len(chunks) - 1}."))
        if 0 not in steps: problems.append((sid, f"Slide {sid} shows nothing with its first sentence (step 0): the heading needs data-c=\"0\"."))
        for c, cue in reveals:
            if cue and str(c).isdigit() and int(c) < len(chunks) and _cue_words(cue) and not _contains(chunks[int(c)], cue):
                problems.append((sid, f"Slide {sid}: the cue “{cue}” isn't in narration step {c}; copy the words exactly from that sentence."))
    from html2mp4 import script
    for sid, s in zip(scene_ids(module)[1 if module.intro else 0:], module.slides):
        here = re.search(rf'<section class="slide[^"]*" id="{sid}">(.*?)</section>', html_text, re.S)
        for k, x in script.beat_names(s).items():
            if here and not re.search(rf"""data-beat=["']{re.escape(k)}["']""", here.group(1)):          # (a designer may write either quote)
                problems.append((sid, f"The script shows, hides or highlights “{x}” on slide {sid}, but nothing on the slide is marked for it: give that element data-beat=\"{k}\" (and a data-c)."))
    # a character that speaks or acts on a slide must be on it: otherwise it is heard over a slide without it, and its actions are skipped
    from html2mp4 import media
    sections = dict(re.findall(r'<section class="slide[^"]*" id="(s\d+)">(.*?)</section>', html_text, re.S))
    rows = ([(module.intro_speakers, module.intro_acts)] if module.intro else []) + [(s.speakers, s.acts) for s in module.slides]
    for sid, (speakers, acts) in zip(scene_ids(module), rows):
        for who in dict.fromkeys([n for n in (speakers or []) if n] + [a["who"] for a in (acts or []) if a["who"]]):
            it = media.actor(who)
            if script.presenter_of(module) and script.presenter_of(module)[0].casefold() == who.casefold(): continue        # (the presenter is on every slide)
            if it and sid in sections and f'data-speaker="{who}"' not in sections[sid] and f'data-asset="{it["id"]}"' not in sections[sid]:
                problems.append((sid, f"{who} speaks or acts on slide {sid} but isn't on it: show their picture (image ID `{it['id']}`) on this slide."))
    return problems


TIMED_TAG = re.compile(r"<[a-zA-Z][^<>]*\sdata-c\s*=\s*[\"']?\d+[^<>]*>")


def timed_parts(inner, says):
    """What appears on a slide and when, for the timing editor: [{i, c, word, d, beat, text}]. `word`: which word of sentence `c` it waits for (None: the start)."""
    out, tags = [], list(TIMED_TAG.finditer(inner))
    for i, m in enumerate(tags):
        tag = m.group(0); get = lambda n: (lambda x: html.unescape(x.group(1)) if x else "")(re.search(rf'\s{n}\s*=\s*"([^"]*)"', tag))
        after = inner[m.start():m.start() + 4000]; text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", re.sub(r"<(style|script)\b.*?</\1>", " ", after, flags=re.S)))).strip()
        label = get("data-label") or get("alt") or get("aria-label") or (re.search(r'(?:aria-label|alt)="([^"]+)"', after) or [None, ""])[1]
        nxt = tags[i + 1].start() - m.start() if i + 1 < len(tags) else 4000
        own = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", inner[m.start():m.start() + min(nxt, 4000)]))).strip()
        c, cue = int(re.search(r"data-c\s*=\s*[\"']?(\d+)", tag).group(1)), _cue_words(get("data-cue")); words = [_cue_words(w) for w in (says[c].split() if c < len(says) else [])]
        flat = [(w[0] if w else "") for w in words]; at = next((k for k in range(len(flat)) if cue and [x for x in flat[k:] if x][:len(cue)] == cue and flat[k]), None)
        out.append({"i": i, "c": c, "word": at, "d": float(get("data-d") or 0), "beat": get("data-beat"), "text": (own or label or text or "a drawing")[:60]})
    return out


def retime(inner, says, changes):
    """A slide's html with some things appearing at another moment. `changes`: {i: {"c": sentence, "word": index or None}}. Exact, so nothing is guessed."""
    tags = list(TIMED_TAG.finditer(inner)); out, last = [], 0
    for i, m in enumerate(tags):
        out.append(inner[last:m.start()]); tag = m.group(0); last = m.end(); ch = changes.get(i)
        if ch:
            c, w = int(ch["c"]), ch.get("word")
            if not 0 <= c < len(says): raise ValueError("That sentence isn't on this slide.")
            tag = re.sub(r"\sdata-(?:cue|exact)(?:\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+))?(?=[\s>/])", "", tag); tag = re.sub(r"(data-c\s*=\s*[\"']?)\d+", rf"\g<1>{c}", tag, count=1)
            if w:                                                        # enough words that they are said only once in the sentence
                said = says[c].split(); w = min(int(w), len(said) - 1); flat = _cue_words(says[c])
                for n in range(1, len(said) - w + 1):
                    cue = _cue_words(" ".join(said[w:w + n]))
                    if cue and sum(flat[k:k + len(cue)] == cue for k in range(len(flat))) == 1: break
                phrase = " ".join(said[w:w + n]); tag = re.sub(r"(/?>)$", lambda x: f' data-cue="{esc(phrase)}" data-exact{x.group(1)}', tag)
        out.append(tag)
    return "".join(out) + inner[last:]


def check(html_text, module):
    return [m for _, m in check_detailed(html_text, module)]


def main():
    """html2mp4-script: turn a script into a module (HTML)."""
    import argparse, pathlib, sys
    from html2mp4 import config, script
    ap = argparse.ArgumentParser(description="Turn a structured script into a narrated slide module (HTML).")
    ap.add_argument("script", type=pathlib.Path, help="script file (see docs/scripts.md)")
    ap.add_argument("-o", "--out", type=pathlib.Path, help="output .html (default: next to the script)")
    a = ap.parse_args()
    try:
        module = script.parse(a.script.read_text(encoding="utf-8"))
    except script.ScriptError as e:
        sys.exit(f"[html2mp4] error: {e}")
    out = a.out or a.script.with_suffix(".html")
    page = basic_module(module, config.brand())
    problems = check(page, module)
    if problems: sys.exit("[html2mp4] error: " + "; ".join(problems))
    out.write_text(page, encoding="utf-8")
    print(f"[html2mp4] {out}  ({len(module.slides)} slides, {module.sentences} sentences)")


PLAYER_JS = PLAYER_JS.replace("/*h2m:motion-here*/", MOTION_JS.strip())      # the player carries the same motion shapes the video renderer uses
