"""Serving the Studio under a path, such as https://bizapps.thoughtspot.dev/studio/, set by HTML2MP4_BASE_PATH=/studio.

The Studio's pages and scripts are written for the site root ("/api/...", "/static/...", "/login", "/admin"). Behind a path, this
wrapper (1) takes the path off each request, so the Studio sees the paths it knows, whether or not the proxy in front already
took it off; (2) puts it back in front of those root paths in the HTML, JavaScript and CSS the Studio sends (never in downloads),
and in redirects. JSON that carries a link builds it with studio.url(). Unset: nothing changes.
"""
import re

ROOTS = re.compile(rb"""(["'`(])/(api|static|admin|login|healthz)(?=[/"'`?#)])""")
TEXT = (b"text/html", b"text/javascript", b"application/javascript", b"text/css")


def rewrite(body, base):
    return ROOTS.sub(lambda m: m.group(1) + base.encode() + b"/" + m.group(2), body)


class BasePath:
    def __init__(self, app, base):
        self.app, self.base = app, (base or "").rstrip("/")

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not self.base: return await self.app(scope, receive, send)
        path, base = scope["path"], self.base
        if path == base:                                            # /studio -> /studio/, so relative links resolve under it
            await send({"type": "http.response.start", "status": 308, "headers": [(b"location", (base + "/").encode()), (b"content-length", b"0")]})
            return await send({"type": "http.response.body", "body": b""})
        if path.startswith(base + "/"): path = path[len(base):]
        scope = dict(scope, path=path, raw_path=path.encode(), root_path="")
        held = {}

        async def send_back(message):
            if message["type"] == "http.response.start":
                headers = []
                for k, v in message.get("headers", []):
                    if k.lower() == b"location" and v.startswith(b"/") and not v.startswith(base.encode() + b"/"): v = base.encode() + v
                    headers.append((k, v))
                h = {k.lower(): v for k, v in headers}
                text = h.get(b"content-type", b"").startswith(TEXT) and b"attachment" not in h.get(b"content-disposition", b"")
                message = dict(message, headers=headers)
                if text: held.update(start=message, chunks=[]); return
                return await send(message)
            if message["type"] == "http.response.body" and "start" in held:
                held["chunks"].append(message.get("body", b""))
                if message.get("more_body"): return
                body = rewrite(b"".join(held["chunks"]), base)
                start = held.pop("start")
                start["headers"] = [(k, v) for k, v in start["headers"] if k.lower() != b"content-length"] + [(b"content-length", str(len(body)).encode())]
                await send(start)
                return await send({"type": "http.response.body", "body": body})
            return await send(message)

        await self.app(scope, receive, send_back)
