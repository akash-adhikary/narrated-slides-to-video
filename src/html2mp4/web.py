"""The assistant on the web: it searches and reads pages through Claude's own tools, and finds, looks at and keeps pictures and short clips through these.

Claude's web fetch reads only text, web pages and PDFs, so pictures and clips are fetched here. Everything fetched is checked first: only http(s), only
public addresses (never this computer, the server's own network or a cloud's metadata service), a size limit, and a type that really is a picture or a
clip. What is kept goes into the person's media library with where it came from, so it can be credited or replaced.
"""
import base64, html, http.client, io, ipaddress, re, socket, urllib.parse, urllib.request

from html2mp4 import media
from html2mp4.cloudvoice import tls

AGENT = "Mozilla/5.0 (compatible; html2mp4-studio/1.0; narrated training videos)"
PAGE_MAX, PICTURE_MAX, CLIP_MAX = 4 * 1024 * 1024, 25 * 1024 * 1024, 120 * 1024 * 1024
SEARCHES, READS, KEEPS = 5, 8, 8           # most a single message may do: searches and page reads (Claude's tools), and pictures kept

SERVER_TOOLS = [{"type": "web_search_20260209", "name": "web_search", "max_uses": SEARCHES, "allowed_callers": ["direct"]},
                {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": READS, "max_content_tokens": 20000, "allowed_callers": ["direct"]}]
TOOLS = [
    {"name": "find_pictures", "description": "List the pictures, video clips and drawings on a web page (their addresses, sizes where known, and alt text), largest first; a logo is often a drawing in the page (an svg: address), which keeps sharp at any size. Use it on a page found with web_search or named by the person, when they want a picture or clip from it.",
     "input_schema": {"type": "object", "properties": {"page": {"type": "string", "description": "The page's address (http or https)."}}, "required": ["page"], "additionalProperties": False}},
    {"name": "look_at_picture", "description": "See a picture from the web before keeping it: is it the right thing, good enough, without a watermark or text that doesn't belong?",
     "input_schema": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"], "additionalProperties": False}},
    {"name": "keep_picture", "description": "Put a picture (PNG, JPG, WebP, GIF or SVG) or a short video clip (MP4 or WebM, a minute at most) from the web into the person's media library, under a name, so a script can use it with `Image: NAME`. Its source is recorded.",
     "input_schema": {"type": "object", "properties": {"url": {"type": "string"}, "page": {"type": ["string", "null"], "description": "The page it was on, for the credit."},
                      "name": {"type": "string", "description": "A short clear name, 2 to 6 words."}, "kind": {"type": "string", "enum": list(media.KINDS)}},
                      "required": ["url", "page", "name", "kind"], "additionalProperties": False}},
]


class WebError(ValueError):
    """Something on the web couldn't be fetched; the message is for the assistant (and so for the person)."""


def _public(host):
    """Every address the name resolves to is on the public internet. Returns one of them, the one to connect to."""
    try: infos = socket.getaddrinfo(host, None)
    except socket.gaierror: raise WebError(f"“{host}” couldn't be found.")
    for *_, sa in infos:
        ip = ipaddress.ip_address(sa[0].split("%")[0])
        if not ip.is_global or ip.is_multicast: raise WebError("That address is on a private network, so it isn't fetched.")
    if not infos: raise WebError(f"“{host}” couldn't be found.")
    return infos[0][4][0]


def _connect(host, port, timeout):
    """A connection to the address that was checked, never to whatever the name says a moment later (a name can be made to change between
    the check and the connection, to reach this server's own network)."""
    return socket.create_connection((_public(host), port), timeout)


class _HTTP(http.client.HTTPConnection):
    def connect(self): self.sock = _connect(self.host, self.port, self.timeout)


class _HTTPS(http.client.HTTPSConnection):
    def connect(self): self.sock = self._context.wrap_socket(_connect(self.host, self.port, self.timeout), server_hostname=self.host)


class _HTTPOpen(urllib.request.HTTPHandler):
    def http_open(self, req): return self.do_open(_HTTP, req)


class _HTTPSOpen(urllib.request.HTTPSHandler):
    def https_open(self, req): return self.do_open(_HTTPS, req, context=self._context)


class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check(newurl); return super().redirect_request(req, fp, code, msg, headers, newurl)          # a redirect is checked like the address itself


def _check(url):
    u = urllib.parse.urlsplit(str(url or "").strip())
    if u.scheme not in ("http", "https") or not u.hostname: raise WebError("Only http and https addresses can be fetched.")
    if u.username or u.password: raise WebError("Addresses with a user name or password in them aren't fetched.")
    _public(u.hostname); return u.geturl()


def get(url, limit):
    """(bytes, content type, final address) of an address, at most `limit` bytes."""
    url = _check(url)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _Redirects, _HTTPOpen(), _HTTPSOpen(context=tls()))     # (no proxy: it would be the one checked)
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "*/*"})
    try:
        with opener.open(req, timeout=25) as r:
            n = int(r.headers.get("Content-Length") or 0)
            if n > limit: raise WebError(f"That is too large ({n // 1048576} MB).")
            data = r.read(limit + 1)
            if len(data) > limit: raise WebError("That is too large.")
            return data, (r.headers.get("Content-Type") or "").split(";")[0].strip().lower(), r.geturl()
    except WebError: raise
    except Exception as e: raise WebError(f"It couldn't be fetched ({getattr(e, 'code', '') or type(e).__name__}).")         # noqa: BLE001


def find(page):
    """The pictures and clips on a page, largest first: [{url, kind, alt, w, h}]."""
    data, kind, final = get(page, PAGE_MAX)
    if "html" not in kind: raise WebError("That isn't a web page.")
    text = data.decode("utf-8", "replace"); out, seen = [], set()
    def add(src, what, alt="", w=0, h=0):
        src = html.unescape((src or "").strip())
        if not src or src.startswith("data:") or len(out) >= 60: return
        full = urllib.parse.urljoin(final, src)
        if full in seen:                                                         # the same picture again: its own description beats "the page's preview picture"
            x = next(x for x in out if x["url"] == full); x["alt"] = (html.unescape(alt)[:120] or x["alt"]) if x["alt"] in ("", "the page's preview picture") else x["alt"]; x["w"], x["h"] = max(int(w or 0), x["w"]), max(int(h or 0), x["h"]); return
        if not full.startswith(("http://", "https://")): return
        seen.add(full); out.append({"url": full, "kind": what + (" (a logo, by its name)" if re.search(r"logo", urllib.parse.urlsplit(full).path, re.I) else ""), "alt": html.unescape(alt)[:120], "w": int(w or 0), "h": int(h or 0)})
    attr = lambda tag, n: (re.search(rf'\s{n}\s*=\s*"([^"]*)"', tag) or re.search(rf"\s{n}\s*=\s*'([^']*)'", tag) or [None, ""])[1]
    for m in re.finditer(r'<meta[^>]+(?:property|name)\s*=\s*["\'](?:og:image|twitter:image)["\'][^>]*>', text, re.I): add(attr(m.group(0), "content"), "picture", "the page's preview picture")
    for m in re.finditer(r"<img\b[^>]*>", text, re.I):
        t = m.group(0); srcset = attr(t, "srcset")
        best = max(((p.split()[0], int(re.sub(r"\D", "", p.split()[1]) or 0) if len(p.split()) > 1 else 0) for p in srcset.split(",") if p.strip()), key=lambda x: x[1], default=None) if srcset else None
        add(best[0] if best else attr(t, "src") or attr(t, "data-src"), "picture", attr(t, "alt"), re.sub(r"\D", "", attr(t, "width")) or (best[1] if best else 0), re.sub(r"\D", "", attr(t, "height")) or 0)
    for m in re.finditer(r"<(?:video|source)\b[^>]*>", text, re.I):
        s = attr(m.group(0), "src")
        if s and re.search(r"\.(mp4|webm|mov|m4v)(\?|$)", s, re.I): add(s, "clip")
    for m in re.finditer(r'["\'(]([^"\'()\s]+\.(?:svg|png))(?:\?[^"\'()\s]*)?["\')]', text): add(m.group(1), "picture")       # logos named in the page's code
    for k, (svg, near) in enumerate(inline(text)):                                                      # logos are often drawn in the page itself
        out.append({"url": f"svg:{final}#{k}", "kind": "drawing in the page" + (" (looks like the site's logo)" if near else ""), "alt": next((g for g in (re.search(r'aria-label="([^"]+)"|<title>([^<]+)', svg) or re.match("()", "")).groups() if g), "")[:80], "w": 0, "h": 0})
    out.sort(key=lambda x: ("site's logo" not in x["kind"], x["kind"] != "clip", "logo" not in x["kind"], -(x["w"] * (x["h"] or x["w"]))))
    return out


def inline(text):
    """[(svg, is it near the word logo)] drawn in a page, the ones worth keeping: real drawings, not tiny icons."""
    out = []
    for m in re.finditer(r"<svg\b.*?</svg>", text, re.S | re.I):
        svg = m.group(0)
        if len(svg) < 300 or len(svg) > 400_000 or "<use" in svg and len(svg) < 600: continue
        before = text[max(0, m.start() - 400):m.start()].lower(); link = before[before.rfind("<a "):] if "<a " in before else ""
        home = bool(re.search(r'href="(?:/|https?://[^/"]+/?)"', link)) and "</a>" not in link                           # the drawing in the link to the home page is the site's logo
        out.append((svg, home or "logo" in before[-200:] or "logo" in svg[:300].lower()))
        if len(out) >= 12: break
    return out


def _inline(url):
    """The drawing an address like svg:https://…#3 means, as SVG bytes ready to keep."""
    page, _, k = url[4:].rpartition("#"); data, kind, _ = get(page, PAGE_MAX); found = inline(data.decode("utf-8", "replace"))
    try: svg = found[int(k)][0]
    except (ValueError, IndexError): raise WebError("That drawing isn't on the page any more.")
    if "xmlns=" not in svg[:300]: svg = svg.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
    svg = re.sub(r'\sfill="currentColor"', ' fill="#ffffff"', svg)                                      # (drawn in the page's text colour: white reads on our slides)
    return svg.encode("utf-8"), page


def picture(url):
    """A picture from the web as a JPEG Claude can look at, and its size."""
    data, kind = (_inline(url)[0], "image/svg+xml") if str(url).startswith("svg:") else get(url, PICTURE_MAX)[:2]
    if kind == "image/svg+xml" or data.lstrip()[:5].lower() in (b"<?xml", b"<svg "):
        tmp = media.add(data, "web.svg", name="(checking)", kind="other")
        try: return media.svg_picture(media.get(tmp["id"])), "an SVG drawing"
        finally: media.delete(tmp["id"])
    from PIL import Image
    try: im = Image.open(io.BytesIO(data)); im.load()
    except Exception: raise WebError("That isn't a picture.")                                         # noqa: BLE001
    w, h = im.size; im = im.convert("RGBA"); im.thumbnail((900, 900)); bg = Image.new("RGB", im.size, (238, 238, 242)); bg.paste(im, (0, 0), im)
    buf = io.BytesIO(); bg.save(buf, "JPEG", quality=82); return buf.getvalue(), f"{w}×{h}"


def keep(url, name, kind, page=None):
    """Put a picture or a clip from the web into the media library. Returns the new item."""
    if str(url).startswith("svg:"):
        data, src = _inline(url)
        try: it = media.add(data, "web.svg", name=str(name)[:60] or "From the web", kind=kind if kind in media.KINDS else None, description=f"From the web: drawn in {page or src}"[:400])
        except media.MediaError as e: raise WebError(str(e))
        _source(it["id"], page or src); return media.get(it["id"])
    clip = bool(re.search(r"\.(mp4|webm|mov|m4v)(\?|$)", urllib.parse.urlsplit(url).path, re.I))
    data, ctype, final = get(url, CLIP_MAX if clip else PICTURE_MAX)
    if ctype.startswith("text/html"): raise WebError("That address is a web page, not a picture: use find_pictures on it.")
    ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/gif": ".gif", "image/svg+xml": ".svg", "video/mp4": ".mp4", "video/webm": ".webm", "video/quicktime": ".mov"}.get(ctype) \
        or (pathlib_suffix(final) or ".png")
    credit = f"From the web: {page or final}" + (f" (picture: {final})" if page and page != final else "")
    try: it = media.add(data, f"web{ext}", name=str(name)[:60] or "From the web", kind=kind if kind in media.KINDS else None, description=credit[:400])
    except media.MediaError as e: raise WebError(str(e))
    _source(it["id"], page or final); return media.get(it["id"])


def _source(iid, url):
    """Where a picture came from, kept with it in the library (to credit it, or check it may be used)."""
    with media._lock:
        items = media.listing(); x = next(i for i in items if i["id"] == iid); x["source"] = str(url)[:500]; media._save(items)


def pathlib_suffix(url):
    m = re.search(r"\.(png|jpe?g|webp|gif|svg|mp4|webm|mov|m4v)$", urllib.parse.urlsplit(url).path, re.I); return "." + m.group(1).lower() if m else ""


class Toolbox:
    """The assistant's own web tools for one message. `kept`: the library items it saved, to show in the conversation."""
    def __init__(self, on_stage=None):
        self.kept, self.on_stage, self.calls = [], on_stage, 0

    def run(self, name, args):
        """(content, is_error). Never raises: a problem is told to the assistant, which can try another page or picture."""
        self.calls += 1
        try:
            if self.calls > 30: return "That's enough fetching for one message. Answer with what you have.", True
            if name == "find_pictures":
                self.on_stage and self.on_stage("Looking for pictures on the page…"); found = find(args["page"])
                if not found: return "There are no pictures or clips on that page that can be fetched (it may draw them with code).", False
                return "\n".join(f"- {x['kind']}: {x['url']}" + (f" ({x['w']}×{x['h']})" if x["w"] and x["h"] else f" ({x['w']} wide)" if x["w"] else "") + (f" “{x['alt']}”" if x["alt"] else "") for x in found[:40]), False
            if name == "look_at_picture":
                self.on_stage and self.on_stage("Looking at a picture…"); jpeg, size = picture(args["url"])
                return [{"type": "text", "text": f"{args['url']} ({size}):"}, {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(jpeg).decode()}}], False
            if name == "keep_picture":
                if len(self.kept) >= KEEPS: return f"{KEEPS} pictures is the most for one message.", True
                self.on_stage and self.on_stage("Saving it to the media library…"); it = keep(args["url"], args.get("name") or "", args.get("kind") or "", args.get("page"))
                self.kept.append(it); return f"Kept as “{it['name']}” (ID {it['id']}, {it['w']}×{it['h']}" + (", a clip" if it["format"] in media.VIDEO_FORMATS else "") + "). Use it with `Image: " + it["name"] + "`.", False
        except WebError as e: return str(e), True
        except Exception as e: return f"That didn't work ({type(e).__name__}).", True                     # noqa: BLE001
        return "There is no such tool here.", True
