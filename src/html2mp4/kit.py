"""Ready-made moving parts for slides: a ticking countdown, a moving strip of logos, a world map of dots, a line that grows.

The designer writes one small element; the Studio fills in the drawing here, so it is always right (tested once, the same in the player and the
video) and Claude never has to invent it. expand() runs when a page is put together; a slide's saved design keeps only the small element.
"""
import html, math, re

MAP_W, MAP_H = 112, 59                    # the dot map: the world from 76 degrees north to 56 south, in Web Mercator
TOP, BOTTOM = 76.0, -56.0
LAND = """
    00001eda03ffc00000300fe01800 0000042e03ffc00000601fe01200 0000701001ffc00000401fc00000 00007a7f01ff800000407ffb0000
    00007e6f81ff80000086ffff1c00 00001f2fc0ff80000047fffffe00 03e00f27e1ff8003c007ffffffc0 07ffff56e0ff0007e01fffffffff
    87ffff7ef1fc0007f9ffffffffff e3ffdffc79f8000ffbffffffffff 6ffffffce0f0700ee7ffffffffff 03fffff470e0601fffffffffffff
    07ffffe00060003dfffffffffffe 07ffffe0c060003dffffffffff9c 0307ffe0e000003dfffffffff920 0103ffe0f8000209fffffffff060
    0003fff8f8000219ffffffffe0e0 0001fffdfc00051fffffffffe040 0000fffffe00057ffffffffff000 0000fffffa0000fffffffffff800
    00007ff7f20001ffffffffffe000 00007ffff80000ffeeffffffe000 00007fffc00001d78effffffc800 00007fffc000078bb67fffff0000
    00003fff80000702fe7ffff91000 00003fff000002e03ffffffd3000 00001fff000003f01ffffff84000 00000ffe000007fbfffffffc0000
    000007c200000ffffefffffc0000 000003c000001fffef1ffff80000 000001c000001fffefc3fff00000 000001c800001ffff7c1e7800000
    0000007800001ffff781c3c40000 0000000c00001ffffc0181c00000 0000000078000fffff0080800000 00000000fc000ffffe0000000000
    00000000ff00001ffe0003180000 00000001ff80001ffc0001380000 00000001ffc0001ff80001b47000 00000001fff8000ff00000001c00
    00000001fff8000ff00000000800 00000000fff0000ff80000000000 000000007ff0000ff9000001c800 000000003ff0000ff2000003fc00
    000000003fe0000fe200000ffc00 000000003fc00007e200001ffe00 000000003f800007c000001fff00 000000003f800007c000000fff00
    000000003f0000038000000e3e00 000000003c000000000000001e00 000000007c000000000000000c00 0000000078000000000000000002
    0000000070000000000000000404 0000000060000000000000000008 0000000060000000000000000000 0000000060000000000000000000
    0000000060000000000000000000 0000000060000000000000000000 0000000020000000000000000000
""".split()                              # one row of dots each, in hexadecimal. Worked out from OpenStreetMap
DIV = r'<div((?:\s[^>]*)?\sclass\s*=\s*"[^"]*\b%s\b[^"]*"[^>]*)>'
GROW_W, GROW_H = 1120, 380

CSS = """
/* kit: a countdown. <div class="countdown" data-from="10" data-secs="6"></div> */
.countdown{position:relative;display:grid;place-items:center;width:280px;aspect-ratio:1}
.countdown>svg{position:absolute;inset:0;width:100%%;height:100%%;transform:rotate(-90deg);overflow:visible}
.countdown>svg circle{fill:none;stroke-width:7;stroke:var(--line)}
.countdown>svg .cd-left{stroke:var(--accent);stroke-dasharray:1;stroke-dashoffset:0;stroke-linecap:round;transition:stroke-dashoffset calc(var(--secs)*1s) linear calc(var(--d,0s) + .4s)}
.on .cd-left,.countdown.on .cd-left{stroke-dashoffset:1}
.countdown>svg .cd-ring{stroke:var(--accent);opacity:0;transition:opacity .4s ease calc(var(--d,0s) + .45s + var(--secs)*1s)}
.on .cd-ring,.countdown.on .cd-ring{opacity:1}
.cd-n{font:500 var(--fs-display)/1 var(--hfont);--n:var(--from);counter-reset:cnt var(--n);font-variant-numeric:tabular-nums;transition:--n calc(var(--secs)*1s) linear calc(var(--d,0s) + .4s),opacity .3s ease calc(var(--d,0s) + .4s + var(--secs)*1s)}
.cd-n::after{content:counter(cnt)}
.on .cd-n,.countdown.on .cd-n{--n:0;opacity:0}
.cd-end{position:absolute;inset:0;display:grid;place-items:center;opacity:0;transform:scale(.6);transition:opacity .35s ease calc(var(--d,0s) + .55s + var(--secs)*1s),transform .6s cubic-bezier(.34,1.56,.64,1) calc(var(--d,0s) + .55s + var(--secs)*1s)}
.on .cd-end,.countdown.on .cd-end{opacity:1;transform:none}
.cd-end img{max-width:56%%;max-height:40%%}
/* kit: a strip of logos that keeps moving. <div class="ticker"><img …><img …></div> */
.ticker{display:flex;overflow:hidden;width:100%%;-webkit-mask-image:linear-gradient(90deg,transparent,#000 8%%,#000 92%%,transparent);mask-image:linear-gradient(90deg,transparent,#000 8%%,#000 92%%,transparent)}
.ticker-run{display:flex;flex:none;align-items:center;gap:64px;padding-right:64px;animation:h2m-ticker var(--secs,32s) linear infinite}
.ticker-run img{height:40px;width:auto;max-width:190px;object-fit:contain;display:block;flex:none}
@keyframes h2m-ticker{to{transform:translateX(-100%%)}}
/* kit: a world map of dots with glowing pins. <div class="dotmap"><i data-pin="37.4,-122.1" data-label="Mountain View"></i></div> */
.dotmap{position:relative;width:100%%;aspect-ratio:%d/%d}
.dotmap>svg{position:absolute;inset:0;width:100%%;height:100%%}
.dotmap>svg path{fill:none;stroke:color-mix(in srgb,var(--accent) 45%%,var(--text));stroke-width:.5;stroke-linecap:round;opacity:.5}
.dotmap>[data-pin]{position:absolute;width:0;height:0;font-style:normal;transform:none;z-index:1}
.dotmap>[data-pin]::before,.dotmap>[data-pin]::after{content:"";position:absolute;left:-9px;top:-9px;width:18px;height:18px;border-radius:50%%;background:var(--accent)}
.dotmap>[data-pin]::before{animation:h2m-ping 2.4s ease-out infinite}
.dotmap>[data-pin]::after{box-shadow:0 0 22px 5px color-mix(in srgb,var(--accent) 65%%,transparent)}
.dotmap>[data-pin] b{position:absolute;top:16px;left:0;transform:translateX(-50%%);white-space:nowrap;font:600 var(--fs-body)/1.2 var(--bfont);color:var(--text);padding:4px 12px;border-radius:8px;background:color-mix(in srgb,var(--bg) 78%%,transparent)}
.dotmap>[data-pin].pin-l b{left:24px;top:-15px;transform:none}.dotmap>[data-pin].pin-r b{left:auto;right:24px;top:-15px;transform:none}
@keyframes h2m-ping{0%%{transform:scale(1);opacity:.75}70%%,100%%{transform:scale(4.2);opacity:0}}
/* kit: a line that grows from the bottom left, with milestones on it. <div class="growth"><div class="mark" data-at="40">…</div></div> */
.growth{position:relative;width:100%%;aspect-ratio:%d/%d;container-type:size}
.growth>svg{position:absolute;inset:0;width:100%%;height:100%%;overflow:visible}
.growth>svg path{fill:none;stroke:url(#h2m-grow);stroke-width:6;stroke-linecap:round;--draw:2.2s}
.growth>.mark{position:absolute;width:220px;margin-left:-110px}
.growth>.mark::after{content:"";position:absolute;left:50%%;width:20px;height:20px;margin-left:-10px;border-radius:50%%;background:var(--accent);box-shadow:0 0 0 6px color-mix(in srgb,var(--accent) 25%%,transparent)}
.growth>.mark:not(.below)::after{bottom:calc(-11px - var(--g))}.growth>.mark.below::after{top:calc(-11px - var(--g))}
.growth>.mark::before{content:"";position:absolute;left:50%%;width:2px;height:var(--g);margin-left:-1px;background:var(--accent);opacity:.7}
.growth>.mark:not(.below)::before{top:100%%}.growth>.mark.below::before{bottom:100%%}
[data-motion=calm] .ticker-run,[data-motion=calm] .dotmap>[data-pin]::before{animation:none}
/* the presenter: one character that stays on screen for the whole video, over every slide */
.h2m-presenter{pointer-events:none;z-index:6;transition:opacity .4s ease}
.h2m-presenter.away{opacity:0!important}
.h2m-presenter>*{position:absolute!important;bottom:calc(var(--pw) * -.3);width:var(--pw)!important;max-width:none!important}
.h2m-presenter.right>*{right:-8px}.h2m-presenter.left>*{left:-8px}
.with-presenter-right .slide-body{right:calc(80px + var(--pz))}.with-presenter-left .slide-body{left:calc(80px + var(--pz))}
.with-presenter-right .slide-foot{flex-direction:row-reverse}
.with-presenter-left .slide-foot>*{order:1}
/* a living background: slow light and drifting specks behind every slide, so no moment of the video is frozen */
.h2m-living{position:absolute;inset:0;overflow:hidden;pointer-events:none}
.h2m-living i{position:absolute;border-radius:50%%;animation:h2m-wander 19s ease-in-out infinite alternate}
.h2m-living i:nth-child(1){left:-260px;top:-320px;width:900px;height:900px;background:radial-gradient(circle,color-mix(in srgb,var(--accent2) 16%%,transparent),transparent 66%%);--x:260px;--y:150px}
.h2m-living i:nth-child(2){right:-320px;top:-380px;width:980px;height:980px;background:radial-gradient(circle,color-mix(in srgb,var(--accent) 12%%,transparent),transparent 66%%);--x:-240px;--y:190px;animation-duration:23s}
.h2m-living i:nth-child(3){left:180px;bottom:-560px;width:1060px;height:900px;background:radial-gradient(circle,color-mix(in srgb,var(--accent2) 12%%,transparent),transparent 66%%);--x:300px;--y:-120px;animation-duration:27s}
.h2m-living b{position:absolute;width:var(--s);height:var(--s);border-radius:2px;background:var(--accent);opacity:.32;animation:h2m-speck var(--t) linear infinite}
.h2m-living b:nth-child(odd){background:var(--accent2)}
@keyframes h2m-wander{to{transform:translate(var(--x),var(--y)) scale(1.12)}}
@keyframes h2m-speck{0%%{transform:translate(0,0);opacity:0}12%%,80%%{opacity:.36}100%%{transform:translate(var(--dx),-260px) rotate(90deg);opacity:0}}
""" % (MAP_W, MAP_H, GROW_W, GROW_H)


def living():
    """The moving background, behind every slide."""
    return '<div class="h2m-living" aria-hidden="true"><i></i><i></i><i></i></div>'          # (drifting specks were tried: they read as dust on the screen)
    specks = "".join(f'<b style="left:{(i * 83 + 37) % 100}%;top:{34 + (i * 47) % 66}%;--s:{5 + i * 5 % 8}px;--t:{13 + i * 7 % 11}s;--dx:{(i * 29) % 80 - 40}px;animation-delay:-{i * 2.3:.1f}s"></b>' for i in range(14))
    return f'<div class="h2m-living" aria-hidden="true"><i></i><i></i><i></i>{specks}</div>'


def _attr(tag, name):
    m = re.search(rf'\s{name}\s*=\s*"([^"]*)"', tag); return html.unescape(m.group(1)) if m else None


def _num(v, default, low, high):
    try: return min(high, max(low, float(v)))
    except (TypeError, ValueError): return default


def _style(tag, css):
    """The tag's attributes with `css` put before whatever style it has."""
    if re.search(r'\sstyle\s*=\s*"', tag): return re.sub(r'(\sstyle\s*=\s*")', lambda m: m.group(1) + css, tag, count=1)
    return tag + f' style="{css}"'


def spot(lat, lon):
    """Where a place is on the dot map, in percent from the left and the top."""
    y = lambda a: math.log(math.tan(math.pi / 4 + math.radians(a) / 2)); lat = min(TOP, max(BOTTOM, lat))
    return round((lon + 180) / 3.6, 2), round(100 * (y(TOP) - y(lat)) / (y(TOP) - y(BOTTOM)), 2)


def dots():
    """The land, as one path of round dots."""
    out = []
    for r, row in enumerate(LAND):
        bits = f"{int(row, 16):0{MAP_W}b}"
        out += [f"M{c + .5} {r + .5}h0" for c, on in enumerate(bits) if on == "1"]
    return "".join(out)


def height(x):
    """The growing line's height (0 to 1) at x (0 to 1)."""
    return 0.06 + 0.84 * x ** 1.7


def expand(inner, logo=""):
    """Fill in every kit element of a slide. `logo`: the brand's logo, for a countdown that lands on it (data-end="logo")."""
    def countdown(m):
        tag, end = m.group(1), m.group(2).strip()
        n, secs = int(_num(_attr(tag, "data-from"), 10, 1, 999)), _num(_attr(tag, "data-secs"), 6, 1, 30)
        if n <= 20: secs = n                                             # seconds are seconds: a ten-second countdown takes ten
        if not end: end = (f'<img src="{html.escape(logo, quote=True)}" alt="">' if logo and _attr(tag, "data-end") == "logo" else
                           '<svg width="90" height="90" viewBox="0 0 90 90" aria-hidden="true"><path d="M20 48l17 17 34-38" fill="none" stroke="var(--accent)" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/></svg>')
        ring = '<svg viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="46"/><circle class="cd-left" pathLength="1" cx="50" cy="50" r="46"/><circle class="cd-ring" cx="50" cy="50" r="46"/></svg>'
        return f'<div{_style(tag, f"--from:{n};--secs:{secs:g};")}>{ring}<span class="cd-n"></span><span class="cd-end">{end}</span></div>'

    def ticker(m):
        def sized(t):                                                   # every logo the same visual weight, whatever its shape
            from html2mp4 import media
            it = media.get(_attr(t.group(1), "data-asset") or ""); a = max(.4, min(9, it["w"] / it["h"])) if it else 3
            w = 74 * a ** .5; h = min(52, w / a); return f'<img{_style(t.group(1).rstrip("/ "), f"width:{h * a:.0f}px;height:{h:.0f}px;max-width:none;")}>'
        run = re.sub(r"<img(\s[^>]*)>", sized, m.group(2).strip())
        return f'<div{m.group(1)}><span class="ticker-run">{run}</span><span class="ticker-run" aria-hidden="true">{run}</span></div>'

    def dotmap(m):
        def pin(p):
            at = re.findall(r"-?\d+(?:\.\d+)?", _attr(p.group(1), "data-pin") or "")
            if len(at) != 2: return ""
            x, y = spot(*map(float, at)); label = _attr(p.group(1), "data-label") or ""; side = "pin-l" if x < 18 else "pin-r" if x > 82 else ""
            tag = p.group(1) if not side else (re.sub(r'(\sclass\s*=\s*")', rf"\1{side} ", p.group(1), count=1) if " class=" in p.group(1) else p.group(1) + f' class="{side}"')
            return f'<i{_style(tag, f"left:{x}%;top:{y}%;")}>' + (f"<b>{html.escape(label)}</b>" if label else "") + "</i>"
        pins = re.sub(r"<i((?:\s[^>]*)?\sdata-pin[^>]*)>.*?</i>", pin, m.group(2), flags=re.S)
        return f'<div{m.group(1)}><svg viewBox="0 0 {MAP_W} {MAP_H}" role="img" aria-label="World map"><path d="{dots()}"/></svg>{pins}</div>'

    def growth(m):
        pts = " ".join(f"{'M' if i == 0 else 'L'}{x * GROW_W:.0f} {GROW_H * (1 - height(x)):.0f}" for i, x in enumerate(k / 40 for k in range(41)))
        return (m.group(0) + f'<svg viewBox="0 0 {GROW_W} {GROW_H}" aria-hidden="true"><defs><linearGradient id="h2m-grow"><stop stop-color="var(--accent2)"/><stop offset="1" stop-color="var(--accent)"/></linearGradient></defs>'
                f'<path class="draw" pathLength="1" d="{pts}"/></svg>')

    def mark(m):
        x = _num(_attr(m.group(1), "data-at"), 50, 2, 98) / 100; up = GROW_H * height(x)
        x = min(.86, max(.14, x)); up = height(x)
        half = 110 / GROW_W                                            # clear of the line along the card's whole width; a stem joins it to its dot
        below = re.search(r"\bbelow\b", _attr(m.group(1), "class") or ""); gap = 5 + 100 * ((height(x) - height(max(0, x - half * 1.4))) if below else (height(min(1, x + half * 1.4)) - height(x)))
        side = f"top:{100 - up * 100 + gap:.1f}%;--g:{gap:.1f}cqh" if below else f"bottom:{up * 100 + gap:.1f}%;--g:{gap:.1f}cqh"
        return f'<div{_style(m.group(1), f"left:{x * 100:.1f}%;{side};")}>'

    inner = re.sub(DIV % "countdown" + r"(.*?)</div>", countdown, inner, flags=re.S)
    inner = re.sub(DIV % "ticker" + r"(.*?)</div>", ticker, inner, flags=re.S)
    inner = re.sub(DIV % "dotmap" + r"(.*?)</div>", dotmap, inner, flags=re.S)
    if re.search(DIV % "growth", inner): inner = re.sub(DIV % "mark", mark, re.sub(DIV % "growth", growth, inner))
    return inner


RULES = """

# Ready-made moving parts (use these instead of drawing your own; the Studio draws them, exactly and in time)
- A countdown: `<div class="countdown" data-from="10" data-secs="5" data-end="logo" data-c="2" style="width:300px"></div>` ticks from 10 down to 0, one number a second (a real ten seconds:
  it carries on under the sentences that follow), inside a ring that empties, then lands on the brand logo (or, without data-end, on a tick; or on what you put inside it: text or one image, no div). Any timer
  in the script is one of these. Make it large (300px or more) and the centre of its slide.
- A moving strip of logos: `<div class="ticker" data-c="1"><img data-asset="ID" alt="…"> …</div>` with 6 or more logos, the full width of the slide. For "our
  customers" and the like; nothing else goes inside it.
- A world map of dots: `<div class="dotmap" data-c="1" style="width:760px"><i data-pin="LAT,LON" data-label="Place" data-c="1" data-cue="words"></i> …</div>`: each pin lights up on
  its own words. Use it when a slide tells you to; the coordinates are given to you. The pins carry the place names: never repeat the places in cards or labels beside the map.
- A line that grows: `<div class="growth" data-c="0"><div class="mark card" data-at="30" data-c="1" data-cue="words">…</div> …</div>` is as wide as what it is in (about a third as high) and draws a rising curve; each
  mark sits on it at data-at percent of the way along (add the class `below` to hang it under the line). Marks are 220px wide: keep them 28 apart, between 14 and 86, and put
  `below` only past 50. Leave 130px free above it for the highest mark. For growth, history and "we're just getting started". Nothing else goes inside it but marks.
"""
