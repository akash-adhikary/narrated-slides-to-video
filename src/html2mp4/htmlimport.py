"""Open a narrated HTML slide module that the Studio did not make (for example one Claude wrote in a chat) as a Write project.

The page keeps its own slides exactly as they are. What the Write page needs, a script, is rebuilt from the page: the video title,
each slide's heading, and the narration sentences in order. Nothing is redesigned and Claude is not used.
"""
from html.parser import HTMLParser

from html2mp4 import cli, script

HEADINGS = ("h1", "h2", "h3", "h4")


class _Slides(HTMLParser):
    """Per slide section: its CSS classes and the text of its first heading."""
    def __init__(self, ids):
        super().__init__(convert_charrefs=True)
        self.ids, self.info, self.cur, self.tag, self.buf = set(ids), {}, None, None, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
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
