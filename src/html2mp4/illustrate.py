"""Draw an illustration from words: a layered SVG in the brand's colours, kept in the media library like any picture."""
import re

from html2mp4 import ai, config, media

SCHEMA = {"type": "object", "properties": {"svg": {"type": "string"}, "alt": {"type": "string"}}, "required": ["svg", "alt"], "additionalProperties": False}
SYSTEM = """You are an illustrator drawing one spot illustration for a company's videos, as a single SVG: rich, dimensional and modern, in the style of premium product art, never a thin line icon.
- viewBox="0 0 480 480", transparent background, the subject filling about 85% of it and centred. One clear object or idea that reads at a glance at 120 px.
- Build depth from layers: 8 to 40 shapes; smooth linear and radial gradients; a lighter edge where light falls from the top left; a soft darker underside; one or two small floating accents
  (a dot, a spark, a small card). Rounded, confident shapes with correct geometry and clean overlaps.
- Use only the palette you are given and tints or shades of it. It sits on a dark background: no large near-black areas, no white box behind it.
- No text or letters, no logo, no people's faces, no external references, no scripts, no filters heavier than a small blur. Give gradients ids that start with the prefix you are given.
`alt` says what it shows in under 12 words."""


def draw(what, name=None, call=None):
    """(library item, cost)."""
    what = re.sub(r"\s+", " ", str(what or "")).strip()[:300]
    if len(what) < 3: raise media.MediaError("Say what to draw, like “a shield with a tick, for trust”.")
    b = config.brand(); from html2mp4 import compose
    palette = ", ".join(sorted({c["hex"] for _, c in compose.palette_names(b)} | {b["accent"], b["accent2"], b["text"]})); prefix = re.sub(r"[^a-z0-9]+", "-", what.lower())[:20].strip("-") + "-"
    data, usage = (call or ai.structured)(SYSTEM, f"Draw: {what}\nPalette: {palette}\nMain colours: {b['accent']} and {b['accent2']}. Gradient id prefix: {prefix}", SCHEMA, effort="medium", max_tokens=16000)
    svg = data["svg"].strip(); svg = svg[svg.find("<svg"):] if "<svg" in svg else svg
    if re.search(r"<\s*(script|foreignObject|image|text)\b|\son\w+\s*=|(?:href|src)\s*=\s*[\"'](?!#)", svg, re.I): raise media.MediaError("That drawing had something in it that isn't allowed. Try again.")
    title = (name or re.sub(r"^(an?|the)\s+", "", what.split(",")[0], flags=re.I))[:60].strip()
    it = media.add(svg.encode("utf-8"), "drawing.svg", name=title[:1].upper() + title[1:], kind="icon", description=f"Illustration: {data['alt']}"[:400], note="drawn by Claude")
    return it, ai.cost(usage)
