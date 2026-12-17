"""Real maps for slides: a place (or several) found on OpenStreetMap, drawn from its map tiles with a pin and a label for each.

A script asks for one with a `Map:` line (`Map: Mountain View, California · Bangalore, India`); the map becomes an ordinary picture in
the media library (kind "map"), so the slide designer places it like a photo and every module carries it. A real map, like a real photo,
makes a video feel made by people rather than drawn by a machine.

Places are looked up with OpenStreetMap's Nominatim and the tiles come from tile.openstreetmap.org, both used gently (one request a
second for look-ups, a handful of tiles per map, everything cached) and credited on the map itself, as their policies ask.
"""
import io, json, math, pathlib, re, time, urllib.parse, urllib.request

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from html2mp4.cloudvoice import tls

AGENT = "html2mp4-studio/1.0 (narrated slides; maps for training videos)"
GEOCODE = "https://nominatim.openstreetmap.org/search"
TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
TILE = 256
CREDIT = "© OpenStreetMap contributors"
SPLIT = re.compile(r"\s*(?:[·•|;]|→|->|=>|⟶|—>)\s*")
ARROW = re.compile(r"→|->|=>|⟶|—>")          # "Map: Mountain View → Bangalore": the author asks for a route drawn between the places
PIN = (234, 67, 53)                     # the familiar map-pin red
_last = [0.0]


class MapError(RuntimeError):
    """A map couldn't be made; the message says why in plain words."""


def _cache():
    from html2mp4 import cli
    d = cli.CACHE / "maps"; d.mkdir(parents=True, exist_ok=True); return d


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept-Language": "en"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=tls()) as r: return r.read()
    except Exception as e:                                                      # noqa: BLE001
        raise MapError(f"Couldn't reach OpenStreetMap ({getattr(e, 'reason', e)}). Check the internet connection.")


def places_in(text):
    """'Mountain View, CA · Bangalore, India' -> ['Mountain View, CA', 'Bangalore, India']."""
    return [p.strip(" .") for p in SPLIT.split(DOTS.sub("", text or "")) if p.strip(" .")]


def geocode(place):
    """{'name', 'lat', 'lon', 'box': [south, north, west, east]} for a place, from OpenStreetMap (cached). A name the map doesn't know
    ("ThoughtSpot, Mountain View, California") is looked up without its first part ("Mountain View, California") and keeps its own label."""
    parts = [p.strip() for p in place.split(",") if p.strip()]
    for k in range(len(parts)):
        try:
            got = _geocode(", ".join(parts[k:]))
            return {**got, "name": place.strip()}
        except MapError:
            if k == len(parts) - 1: raise MapError(f"Couldn't find “{place}” on the map. Try adding the city or country, like “Mountain View, California”.")


def _geocode(place):
    key = re.sub(r"\s+", " ", place.strip().lower())
    cache = _cache() / "places.json"
    known = json.loads(cache.read_text()) if cache.exists() else {}
    if key in known: return known[key]
    wait = 1.05 - (time.time() - _last[0])                                     # Nominatim asks for at most one request a second
    if wait > 0: time.sleep(wait)
    _last[0] = time.time()
    got = json.loads(_get(f"{GEOCODE}?{urllib.parse.urlencode({'q': place, 'format': 'json', 'limit': 1})}"))
    if not got: raise MapError(f"Couldn't find “{place}” on the map. Try adding the city or country, like “Mountain View, California”.")
    g = got[0]; s, n, w, e = (float(x) for x in g["boundingbox"])
    out = {"name": place.strip(), "lat": float(g["lat"]), "lon": float(g["lon"]), "box": [s, n, w, e], "full": g.get("display_name", "")}
    known[key] = out; cache.write_text(json.dumps(known, indent=1))
    return out


def _xy(lat, lon, z):
    """World pixel position of a point at zoom z (Web Mercator)."""
    lat = max(-85.0, min(85.0, lat))
    n = TILE * 2 ** z
    x = (lon + 180) / 360 * n
    y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def _zoom(spots, w, h, pad):
    """The closest zoom at which every place (and, for one place, its own area) fits inside the picture with room around it."""
    if len(spots) == 1:
        s, n, west, east = spots[0]["box"]
        pts = [(s, west), (n, east)]
        top = 15
    else:
        pts = [(p["lat"], p["lon"]) for p in spots]
        top = 12
    for z in range(top, 1, -1):
        xs, ys = zip(*(_xy(a, b, z) for a, b in pts))
        if max(xs) - min(xs) <= w - 2 * pad and max(ys) - min(ys) <= h - 2 * pad: return z
    return 2


def _tile(z, x, y):
    n = 2 ** z; x %= n
    if not 0 <= y < n: return Image.new("RGB", (TILE, TILE), (170, 211, 223))  # beyond the poles: sea
    f = _cache() / f"{z}-{x}-{y}.png"
    if not f.exists(): f.write_bytes(_get(TILES.format(z=z, x=x, y=y)))
    return Image.open(f).convert("RGB")


def _font(size, weight=600):
    from html2mp4 import config
    path = pathlib.Path(config.__file__).parent / "defaults" / "thoughtspot" / "fonts" / "Geist-VariableFont_wght.ttf"
    try:
        f = ImageFont.truetype(str(path), size)
        try: f.set_variation_by_axes([weight])
        except Exception: pass                                                  # noqa: BLE001
        return f
    except OSError: return ImageFont.load_default()


def _pin(draw, x, y, s):
    """A teardrop map pin whose point is at (x, y)."""
    r = s * 0.42
    cx, cy = x, y - s * 0.95
    draw.polygon([(x, y), (cx - r * 0.82, cy + r * 0.55), (cx + r * 0.82, cy + r * 0.55)], fill=PIN)
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=PIN)
    draw.ellipse([cx - r * 0.38, cy - r * 0.38, cx + r * 0.38, cy + r * 0.38], fill=(255, 255, 255))


DOTS = re.compile(r"^\s*dots?\s*:\s*", re.I)


def wants_dots(text):
    """"Map: dots: Mountain View, California · Bangalore, India": the world as dots with glowing pins, instead of a street map."""
    return bool(DOTS.match(text or ""))


def wants_route(text): return bool(ARROW.search(text or ""))


def _layout(places, w, h):
    """(places found, zoom, world pixel of each place, left, top): where the picture sits on the world map."""
    spots = [geocode(p) for p in places]
    if not spots: raise MapError("Say which place to show, like “Map: Mountain View, California”.")
    pad = int(min(w, h) * 0.16)
    z = _zoom(spots, w, h, pad)
    pts = [_xy(p["lat"], p["lon"], z) for p in spots]
    if len(spots) == 1:
        s, n, west, east = spots[0]["box"]
        (x0, y0), (x1, y1) = _xy(n, west, z), _xy(s, east, z)
        cx, cy = pts[0][0], (pts[0][1] + (y0 + y1) / 2) / 2
    else:
        xs, ys = zip(*pts); cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    cy -= h * 0.04                                                             # a little room above, where the pins stand
    return spots, z, pts, cx - w / 2, cy - h / 2


def pins(places, w=1600, h=1000):
    """Where each place's pin is on the map picture, in its pixels: [{name, x, y}] (x, y: the pin's point, on the ground)."""
    spots, _z, pts, left, top = _layout(places, w, h)
    return [{"name": p["name"], "x": round(px - left, 1), "y": round(py - top, 1)} for p, (px, py) in zip(spots, pts)]


def route_svg(places, w=1600, h=1000):
    """An overlay that draws the route between the places in order, one leg at a time: an arc that draws itself from one pin to the
    next, and a dot that pops at the place it reaches. It covers the map picture exactly (same aspect), so the legs land on the pins.
    The designer gives each leg's arc and dot the step (data-c) and cue of the sentence that names where it goes."""
    import math as m
    ps = pins(places, w, h)
    s = max(34, int(min(w, h) * 0.055)); lift = s * 0.95                       # from the pin's round head, not its point
    legs = []
    for k, (a, b) in enumerate(zip(ps, ps[1:]), 1):
        x1, y1, x2, y2 = a["x"], a["y"] - lift, b["x"], b["y"] - lift
        dx, dy = x2 - x1, y2 - y1; d = m.hypot(dx, dy) or 1
        bend = min(0.28 * d, h * 0.3)
        nx, ny = -dy / d, dx / d
        if ny > 0: nx, ny = -nx, -ny                                            # bow upwards, like a flight path
        qx, qy = (x1 + x2) / 2 + nx * bend, (y1 + y2) / 2 + ny * bend
        legs.append(f'  <path class="route draw" pathLength="1" d="M{x1:.0f} {y1:.0f} Q{qx:.0f} {qy:.0f} {x2:.0f} {y2:.0f}" '
                    f'data-c="STEP" data-cue="WORDS"/>  <!-- leg {k}: {a["name"]} to {b["name"]} -->\n'
                    f'  <circle class="route-end" cx="{x2:.0f}" cy="{y2:.0f}" r="{s * 0.62:.0f}" data-c="STEP" data-cue="WORDS"/>')
    return (f'<div class="map-wrap" data-c="STEP">\n  <img data-asset="MAP_ID" alt="Map">\n'
            f'  <svg class="map-route" viewBox="0 0 {w} {h}" preserveAspectRatio="none" aria-hidden="true">\n' + "\n".join(legs) + "\n  </svg>\n</div>")


def render(places, w=1600, h=1000, labels=True):
    """The map as a PNG: every place pinned and labelled, the area around them from OpenStreetMap, credited in the corner."""
    spots, z, pts, left, top = _layout(places, w, h)
    canvas = Image.new("RGB", (w, h))
    for ty in range(int(top // TILE), int((top + h) // TILE) + 1):
        for tx in range(int(left // TILE), int((left + w) // TILE) + 1):
            canvas.paste(_tile(z, tx, ty), (int(tx * TILE - left), int(ty * TILE - top)))
    canvas = canvas.convert("RGBA")
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0)); sd = ImageDraw.Draw(shadow)
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
    s = max(34, int(min(w, h) * 0.055))
    font = _font(int(s * 0.62))
    for p, (px, py) in zip(spots, pts):
        x, y = px - left, py - top
        sd.ellipse([x - s * 0.3, y - s * 0.08, x + s * 0.3, y + s * 0.08], fill=(0, 0, 0, 90))
        _pin(d, x, y, s)
        if labels:
            text = p["name"]
            tw = d.textlength(text, font=font)
            bx0, by0 = x + s * 0.45, y - s * 1.55
            if bx0 + tw + s * 0.7 > w: bx0 = x - s * 0.45 - tw - s * 0.6               # near the right edge: label on the left
            box = [bx0, by0, bx0 + tw + s * 0.6, by0 + s * 0.9]
            sd.rounded_rectangle([box[0] + 2, box[1] + 4, box[2] + 2, box[3] + 4], radius=s * 0.45, fill=(0, 0, 0, 70))
            d.rounded_rectangle(box, radius=s * 0.45, fill=(255, 255, 255, 245))
            d.text((box[0] + s * 0.3, box[1] + s * 0.45), text, font=font, fill=(32, 33, 36), anchor="lm")
    canvas = Image.alpha_composite(canvas, shadow.filter(ImageFilter.GaussianBlur(s * 0.12)))
    canvas = Image.alpha_composite(canvas, layer)
    cd = ImageDraw.Draw(canvas); cf = _font(max(12, int(h * 0.016)), 450)
    cw = cd.textlength(CREDIT, font=cf); m = int(h * 0.012)
    cd.rectangle([w - cw - 3 * m, h - cf.size - 2.4 * m, w, h], fill=(255, 255, 255, 200))
    cd.text((w - cw - 1.5 * m, h - 1.2 * m), CREDIT, font=cf, fill=(60, 60, 60), anchor="ls")
    buf = io.BytesIO(); canvas.convert("RGB").save(buf, "PNG", optimize=True)
    return buf.getvalue(), spots


def map_name(places): return "Map: " + " · ".join(places)


def ensure(text):
    """The media-library item for the map a `Map:` line asks for: the one already there with that name, or a new one."""
    from html2mp4 import media
    places = places_in(text)
    if not places: raise MapError("Say which place to show, like “Map: Mountain View, California”.")
    name = map_name(places)
    for it in media.listing():
        if it["name"].lower() == name.lower() and it.get("kind") == "map": return it
    png, spots = render(places)
    where = "; ".join(f"{p['name']} ({p['full'][:80]})" if p.get("full") else p["name"] for p in spots)
    desc = (f"A real street map (OpenStreetMap) with a red pin {'and a label ' if len(spots) == 1 else 'and label at each place '}for: {where}. "
            f"Opaque, landscape; credit “{CREDIT}” in its bottom-right corner, which must stay visible.")
    return media.add(png, filename="map.png", name=name, kind="map", description=desc, note="map")
