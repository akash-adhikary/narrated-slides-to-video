"""Open a narrated HTML slide module that the Studio did not make (for example one Claude wrote in a chat) as a Write project.

The page keeps its own slides exactly as they are. What the Write page needs, a script, is rebuilt from the page: the video title,
each slide's heading, and the narration sentences in order. Nothing is redesigned and Claude is not used.

The page's own player (control bar, start screen, script) is swapped for the Studio's, so Studio voice, captions, seeking and the
slide list work as they do on any module; the slides, their CSS and their animations are not touched. A page that doesn't look
like it has a player of that kind is kept exactly as it is.
"""
import json
import re
from html.parser import HTMLParser

from html2mp4 import __version__, cli, compose, script

HEADINGS = ("h1", "h2", "h3", "h4")


class _Slides(HTMLParser):
    """Per slide section: its CSS classes and the text of its first heading."""
    def __init__(self, ids):
        super().__init__(convert_charrefs=True)
        self.ids, self.info, self.cur, self.tag, self.buf = set(ids), {}, None, None, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "br" and self.tag: self.buf.append(" "); return        # a line break inside a heading is a space
        if tag == "section" and a.get("id") in self.ids:
            self.cur = a["id"]; self.info[self.cur] = {"class": a.get("class", ""), "heading": ""}
        elif self.cur and tag in HEADINGS and not self.info[self.cur]["heading"] and self.tag is None:
            self.tag, self.buf = tag, []

    def handle_data(self, data):
        if self.tag: self.buf.append(data)

    def handle_endtag(self, tag):
        if tag == self.tag:
            self.info[self.cur]["heading"] = " ".join("".join(self.buf).split()); self.tag = None
        elif tag == "section": self.cur = None


def _line(text): return " ".join(str(text).split())


def script_from_page(page, fallback_title="Imported module"):
    """(script text, title) rebuilt from a narrated module's page. Raises cli.ConversionError when the page has no narration
    in a form we understand, and script.ScriptError if the rebuilt script is not a valid one (it should always be)."""
    scenes = cli.load_scenes(page)
    parser = _Slides([s["id"] for s in scenes]); parser.feed(page)
    title = _line(cli.page_title(page, "")) or next((i["heading"] for i in parser.info.values() if i["heading"]), "") or fallback_title
    lines, seen = [f"Title: {title}"], set()
    for n, sc in enumerate(scenes):
        info = parser.info.get(sc["id"], {"class": "", "heading": ""})
        chunks = [_line(c) for c in sc["chunks"] if _line(c)]
        if n == 0 and "title" in info["class"].split() and chunks:      # the opening title slide is the module's own: its words are the intro
            lines += [f"Say: {c}" for c in chunks]; continue
        if not chunks: continue
        heading = info["heading"].lstrip("#/ ").strip() or f"Slide {n + 1}"
        if heading.lower() in seen: heading = f"{heading} (slide {n + 1})"            # section dividers often repeat the course title
        seen.add(heading.lower())
        lines += ["", f"## {heading}"]
        if sc.get("hold"): lines.append(f"Hold: {sc['hold']:g}")
        lines += [f"Say: {c}" for c in chunks]
    text = "\n".join(lines) + "\n"
    script.parse(text)                                                   # fail here, not later, if it can't be opened
    return text, title


# ---------------------------------------------------------------- the Studio's player

PLAYER_ONLY = re.compile(r"^(#(bar|seek|track|fill|time|start|notice|voice|testv|capbox)\b|\.(ctl|tick)\b)")
PLAYER_IDS = ("bar", "start", "notice", "capbox")


def _remove_element(page, id_):
    """The element with this id, tags and all (nested tags of the same name included), cut out of the page."""
    m = re.search(r"<(\w+)\b[^>]*\bid\s*=\s*[\"']" + id_ + r"[\"'][^>]*>", page)
    if not m: return page
    tag, depth = m.group(1).lower(), 1
    if m.group(0).endswith("/>") or tag in ("input", "img", "br", "meta", "link"): return page[:m.start()] + page[m.end():]
    for t in re.finditer(r"<(/?)" + tag + r"\b[^>]*?(/?)>", page[m.end():], re.I):
        depth += -1 if t.group(1) else (0 if t.group(2) else 1)
        if depth == 0: return page[:m.start()] + page[m.end() + t.end():]
    return page


def _strip_player_css(css):
    """The style rules for the page's own controls removed (a rule shared with other selectors keeps those). Rules inside @media are
    filtered the same way; everything else, comments included, is left alone."""
    out, i = [], 0
    while i < len(css):
        brace = css.find("{", i)
        if brace < 0: out.append(css[i:]); break
        depth, j = 1, brace + 1
        while j < len(css) and depth:
            depth += {"{": 1, "}": -1}.get(css[j], 0); j += 1
        head, body = css[i:brace], css[brace + 1:j - 1]
        sel = re.sub(r"/\*.*?\*/", "", head, flags=re.S).strip()
        if sel.startswith("@"):
            out.append(head + "{" + (_strip_player_css(body) if sel.startswith(("@media", "@supports")) else body) + "}")
        else:
            keep = [x for x in (y.strip() for y in sel.split(",")) if not PLAYER_ONLY.match(x)]
            if keep:
                comment = "".join(re.findall(r"/\*.*?\*/\s*", head, flags=re.S))
                out.append(comment + ",".join(keep) + "{" + body + "}")
        i = j
    return "".join(out)


def adopt_studio_player(page):
    """The page with the Studio's player in place of its own. Returns the page unchanged if it isn't a page with a player of the usual
    kind: one script that holds the narration list and the speech code, and a #frame > #stage holding the slides."""
    try:
        scenes = cli.load_scenes(page)
        holders = [m for m in re.finditer(r"<script\b[^>]*>(.*?)</script>", page, re.S | re.I) if cli._SCENES_DECL.search(m.group(1))]
        if len(holders) != 1 or "speechSynthesis" not in holders[0].group(1) or 'id="frame"' not in page or "</head>" not in page: return page
        if "html2mp4" in page[:page.find("</head>")] and 'name="generator"' in page: return page
        rows = ",\n".join("  {id:%s, %schunks:%s}" % (json.dumps(s["id"]), ("hold:%g, " % s["hold"]) if s.get("hold") else "", json.dumps(s["chunks"], ensure_ascii=False))
                          for s in scenes)
        scene_js = ("var scenes = [\n%s\n];" % rows).replace("</", "<\\/")
        h = holders[0]
        out = page[:h.start()] + compose.PLAYER_BAR_HTML + "\n<script>\n" + scene_js + "\n" + compose.PLAYER_JS + "\n</script>" + page[h.end():]
        out = _strip_page_player(out)
        css = compose._marked(compose.PLAYER_CSS, "/*h2m:player-css*/")
        out = out.replace("</head>", f'<meta name="generator" content="html2mp4 {__version__} (imported)">\n<style>\n{css}\n#frame{{inset:0 0 70px 0}}\n</style>\n</head>', 1)
        return out
    except Exception:                                                    # an unusual page is kept as it is rather than half converted
        return page


def _strip_page_player(page):
    """The page's own start screen, control bar, notice and their CSS removed (the Studio's bar is already in the page, so it is spared)."""
    keep = re.search(r"<!--h2m:bar-->.*?<!--/h2m:bar-->", page, re.S).group(0)
    marker = "<!--KEEP-BAR-->"
    page = page.replace(keep, marker, 1)
    for id_ in PLAYER_IDS: page = _remove_element(page, id_)
    page = re.sub(r"(<style\b[^>]*>)(.*?)(</style>)", lambda m: m.group(1) + _strip_player_css(m.group(2)) + m.group(3), page, flags=re.S | re.I)
    return page.replace(marker, keep, 1)
