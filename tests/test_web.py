"""The assistant on the web: what it fetches is checked, pictures and drawn logos are found on a page, and what it keeps goes into the library with its source."""
import http.server, io, threading
import pytest
from PIL import Image
from html2mp4 import ai, chat, media, web

PNG = io.BytesIO(); Image.new("RGB", (400, 300), (30, 120, 200)).save(PNG, "PNG")
LOGO = '<svg width="209" height="33" viewBox="0 0 209 33"><path fill="currentColor" d="M0 0h40v8H0zM0 12h30v8H0z"/><title>Acme</title>' + "<!--" + "x" * 300 + "-->" + "</svg>"
PAGE = (f'<html><head><meta property="og:image" content="/big.png"></head><body><a href="/" aria-label="Acme home">{LOGO}</a>'
        '<img src="/big.png" alt="Our office" width="400" height="300"><img srcset="/a.png 200w, /big.png 1200w" alt="team"><video src="/clip.mp4"></video></body></html>')


@pytest.fixture
def site(monkeypatch):
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body, kind = {"/": (PAGE.encode(), "text/html"), "/big.png": (PNG.getvalue(), "image/png"), "/a.png": (PNG.getvalue(), "image/png"), "/away": (b"", "text/html")}.get(self.path, (b"no", "text/plain"))
            if self.path == "/away": self.send_response(302); self.send_header("Location", "http://169.254.169.254/latest/"); self.end_headers(); return
            self.send_response(200); self.send_header("Content-Type", kind); self.end_headers(); self.wfile.write(body)
        def log_message(self, *a): pass
    s = http.server.HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
    real = web._public; monkeypatch.setattr(web, "_public", lambda host: host if host == "127.0.0.1" else real(host))   # (this test's own little site is on this computer)
    yield f"http://127.0.0.1:{s.server_port}"; s.shutdown()


def test_nothing_private_is_fetched():
    for url in ("http://127.0.0.1/", "http://localhost:8765/", "http://169.254.169.254/latest/meta-data/", "http://10.1.2.3/", "http://[::1]/", "file:///etc/passwd", "ftp://example.com/", "http://a:b@example.com/"):
        with pytest.raises(web.WebError): web.get(url, 100)


def test_the_web_fetches_only_the_address_it_checked(monkeypatch):
    """A name that resolves to a public address when it is checked, and to this server's own network a moment later, is never connected to the second
    (from the deployment session's check of the live server)."""
    import ipaddress
    answers = iter(["93.184.215.14", "127.0.0.1", "127.0.0.1", "127.0.0.1"]); asked = []
    monkeypatch.setattr(web.socket, "getaddrinfo", lambda host, *a, **k: [(2, 1, 6, "", (next(answers), 0))])
    monkeypatch.setattr(web.socket, "create_connection", lambda addr, *a, **k: asked.append(addr[0]) or (_ for _ in ()).throw(OSError("stop")))
    with pytest.raises(web.WebError): web.get("http://rebind.example/x.png", 1000)
    assert all(ipaddress.ip_address(a).is_global for a in asked)                               # only ever an address that was checked: here it refuses before connecting


def test_a_library_file_opened_by_itself_cannot_run_a_script():
    from fastapi.testclient import TestClient
    from html2mp4 import studio
    it = media.add(b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10"/></svg>', "a.svg", name="Square")
    for kind in ("file", "preview"):
        h = TestClient(studio.app).get(f"/api/media/{it['id']}/{kind}").headers
        assert h["content-security-policy"].startswith("sandbox; default-src 'none'") and h["x-content-type-options"] == "nosniff"


def test_a_redirect_to_a_private_address_is_refused(site):
    with pytest.raises(web.WebError): web.get(site + "/away", 1000)


def test_a_pages_pictures_its_drawn_logo_first(site):
    found = web.find(site + "/")
    assert found[0]["url"] == f"svg:{site}/#0"
    assert found[0]["kind"].endswith("(looks like the site's logo)") and any(x["url"].endswith("/big.png") and x["alt"] == "Our office" for x in found)
    assert any(x["kind"] == "clip" for x in found) and not any(x["url"].endswith("/a.png") for x in found)                # (the largest of a srcset)


def test_what_is_kept_goes_into_the_library_with_its_source(site):
    box = web.Toolbox(); out, bad = box.run("keep_picture", {"url": site + "/big.png", "page": site + "/", "name": "Our office", "kind": "photo"})
    it = box.kept[0]; assert not bad and "Image: Our office" in out and it["source"] == site + "/" and it["description"].startswith("From the web:") and (it["w"], it["h"]) == (400, 300)
    svg = web.find(site + "/")[0]["url"]; out, bad = box.run("keep_picture", {"url": svg, "page": None, "name": "Acme logo", "kind": "logo"})
    logo = box.kept[1]; assert not bad and logo["format"] == "svg" and logo["source"] == site + "/" and 'fill="#ffffff"' in media.path(logo).read_text() and "currentColor" not in media.path(logo).read_text()
    content, bad = box.run("look_at_picture", {"url": site + "/big.png"}); assert not bad and content[1]["type"] == "image"
    assert box.run("keep_picture", {"url": site + "/", "page": None, "name": "x", "kind": "photo"})[1] and box.run("find_pictures", {"page": "http://10.0.0.1/"}) == ("That address is on a private network, so it isn't fetched.", True)


def test_the_assistant_has_the_web_and_says_what_it_kept(site):
    seen = {}
    def call(system, content, schema, tools=None, run_tool=None, rounds=None, **k):
        seen["tools"] = [t.get("type", t["name"]) for t in tools]; run_tool("keep_picture", {"url": site + "/big.png", "page": site + "/", "name": "Our office", "kind": "photo"})
        return {"reply": "Kept it.", "script": None, "edits": [], "summary": [], "visual_requests": [], "suggestions": [], "image_ops": []}, type("U", (), {"input_tokens": 1, "output_tokens": 1})()
    got = []; chat.turn([{"role": "user", "content": "find a photo"}], "", call=call, on_web=got.extend)
    assert {"web_search_20260209", "web_fetch_20260209", "find_pictures", "keep_picture"} <= set(seen["tools"]) and [i["name"] for i in got] == ["Our office"]


def test_searches_are_counted_in_the_cost():
    u = type("U", (), {"input_tokens": 0, "output_tokens": 0, "server_tool_use": type("S", (), {"web_search_requests": 3})()})()
    assert ai.cost(u) == pytest.approx(0.03) and ai._add(u, u).searches == 6
