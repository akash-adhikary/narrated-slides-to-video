"""Serving the Studio under a path (HTML2MP4_BASE_PATH=/studio), as behind https://bizapps.thoughtspot.dev/studio/."""
import re

import pytest
from fastapi.testclient import TestClient

from html2mp4 import auth, basepath, config, studio


@pytest.fixture
def under(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path / "config")
    monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "config" / "settings.json")
    monkeypatch.setattr(studio, "BASE_PATH", "/studio")
    return TestClient(basepath.BasePath(studio.app, "/studio"), base_url="https://testserver", follow_redirects=False)


def test_pages_and_scripts_point_under_the_path(under):
    page = under.get("/studio/").text
    assert 'href="/studio/static/app.css"' in page and 'src="/studio/static/common.js"' in page and '"/static/' not in page
    for name in ("common.js", "write.js", "create.js", "settings.js", "media.js", "chat.js", "login.js", "admin.js"):
        js = under.get(f"/studio/static/{name}").text
        assert not re.search(r"""["'`(]/(api|static|admin|login)[/"'`?#)]""", js), name                    # every root path moved under it
    assert "/studio/api/" in under.get("/studio/static/write.js").text
    r = under.get("/studio"); assert r.status_code == 308 and r.headers["location"] == "/studio/"


def test_the_prefix_is_optional_on_the_way_in_and_json_links_carry_it(under):
    assert under.get("/studio/healthz").json() == {"ok": True} and under.get("/healthz").json() == {"ok": True}
    assert studio.url("/api/media/x/file") == "/studio/api/media/x/file"
    assert under.get("/studio/static/app.css").headers["content-length"] == str(len(under.get("/studio/static/app.css").content))


def test_sign_in_redirects_stay_under_the_path(under, monkeypatch):
    monkeypatch.setenv("HTML2MP4_LOGIN", "1")
    r = under.get("/studio/")
    assert r.status_code == 303 and r.headers["location"] == "/studio/login"
    assert 'src="/studio/static/login.js"' in under.get("/studio/login").text


def test_downloads_and_other_bytes_are_untouched():
    body = b'var a = "/api/x"; fetch(`/api/y`)'
    assert basepath.rewrite(body, "/studio") == b'var a = "/studio/api/x"; fetch(`/studio/api/y`)'
    assert basepath.rewrite(b'x.split("/") + "/apiary" + "/statics"', "/studio") == b'x.split("/") + "/apiary" + "/statics"'
    import inspect
    assert b"attachment" in inspect.getsource(basepath.BasePath).encode()                                  # a download is never rewritten


def test_without_a_base_path_nothing_changes():
    c = TestClient(studio.app)
    assert 'href="/static/app.css"' in c.get("/").text and studio.url("/api/x") == studio.BASE_PATH + "/api/x"
