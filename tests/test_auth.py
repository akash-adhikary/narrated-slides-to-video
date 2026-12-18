"""Signing in to the hosted Studio (HTML2MP4_LOGIN=1): the gate, the first admin, people, passwords, and what stays open."""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from html2mp4 import auth, config, studio

H = {"X-Studio-Request": "1"}
PASSWORD = "first-admin-pass-123"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path / "config")
    monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "config" / "settings.json")
    monkeypatch.setenv("HTML2MP4_LOGIN", "1")
    monkeypatch.setenv("ADMIN_USERNAME", "akash")
    monkeypatch.setenv("ADMIN_INITIAL_PASSWORD", PASSWORD)
    auth._fails.clear()
    return monkeypatch


def client(): return TestClient(studio.app, base_url="https://testserver", follow_redirects=False)


def signed_in(name="akash", password=PASSWORD, new="akash-own-pass-456"):
    """A client signed in as the bootstrapped admin, its password already changed."""
    c = client()
    assert c.post("/api/auth/login", json={"username": name, "password": password}, headers=H).status_code == 200
    if c.get("/api/auth/me").json()["user"]["must_change"]:
        assert c.post("/api/auth/password", json={"current": password, "new": new}, headers=H).status_code == 200
    return c


def test_the_desktop_studio_is_unchanged_without_login(tmp_path, monkeypatch):
    monkeypatch.delenv("HTML2MP4_LOGIN", raising=False)
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path / "config")
    c = client()
    assert c.get("/").status_code == 200 and c.get("/api/options").status_code == 200
    assert c.get("/api/auth/me").json() == {"enabled": False, "user": None}
    assert c.get("/login").status_code == 404 and c.get("/admin").status_code == 404
    assert c.put("/api/settings/hold", json={"value": "standard"}).status_code != 403          # no request header needed on a laptop


def test_everything_needs_a_session_except_sign_in_and_health(env):
    auth.bootstrap(); c = client()
    assert c.get("/healthz").json() == {"ok": True}
    assert c.get("/login").status_code == 200 and c.get("/static/app.css").status_code == 200 and c.get("/static/login.js").status_code == 200
    r = c.get("/"); assert r.status_code == 303 and r.headers["location"] == "/login"
    assert c.get("/static/write.js").status_code == 303                                          # the Studio's own scripts too
    r = c.get("/api/options"); assert r.status_code == 401 and r.json()["signin"] is True
    assert c.get("/api/projects").status_code == 401 and c.get("/api/media").status_code == 401
    assert c.get("/api/auth/me").json() == {"enabled": True, "user": None}


def test_the_first_admin_signs_in_once_and_must_choose_a_new_password(env):
    assert auth.bootstrap() == "akash" and auth.bootstrap() is None                             # used once, only with no users
    c = client()
    r = c.post("/api/auth/login", json={"username": "akash", "password": PASSWORD}, headers=H)
    assert r.status_code == 200 and r.json()["user"]["must_change"] and r.json()["user"]["is_admin"]
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=lax" in cookie
    r = c.get("/api/options"); assert r.status_code == 403 and r.json()["password_change"] is True   # nothing else until it's changed
    assert c.get("/").headers["location"] == "/login"
    assert c.post("/api/auth/password", json={"current": PASSWORD, "new": "short"}, headers=H).status_code == 400
    assert c.post("/api/auth/password", json={"current": PASSWORD, "new": "akash"}, headers=H).status_code == 400
    assert c.post("/api/auth/password", json={"current": "wrong", "new": "akash-own-pass-456"}, headers=H).status_code == 400
    assert c.post("/api/auth/password", json={"current": PASSWORD, "new": "akash-own-pass-456"}, headers=H).status_code == 200
    assert c.get("/api/options").status_code == 200 and c.get("/").status_code == 200
    assert client().post("/api/auth/login", json={"username": "akash", "password": PASSWORD}, headers=H).status_code == 401  # the old one is gone


def test_writes_need_the_studio_header(env):
    auth.bootstrap(); c = signed_in()
    r = c.put("/api/settings/hold", json={"value": "standard"})
    assert r.status_code == 403 and "request header" in r.json()["detail"]
    assert client().post("/api/auth/login", json={"username": "akash", "password": PASSWORD}).status_code == 403
    assert c.put("/api/settings/hold", json={"value": "standard"}, headers=H).status_code == 200


def test_wrong_passwords_are_limited_and_say_nothing_about_who_exists(env):
    auth.bootstrap(); c = client()
    a = c.post("/api/auth/login", json={"username": "akash", "password": "nope"}, headers=H)
    b = c.post("/api/auth/login", json={"username": "nobody", "password": "nope"}, headers=H)
    assert a.status_code == b.status_code == 401 and a.json()["detail"] == b.json()["detail"]
    for _ in range(auth.FAILS_PER_USER): c.post("/api/auth/login", json={"username": "akash", "password": "nope"}, headers=H)
    r = c.post("/api/auth/login", json={"username": "akash", "password": PASSWORD}, headers=H)
    assert r.status_code == 429 and "Try again" in r.json()["detail"]                          # even the right password waits


def test_an_admin_adds_people_who_choose_their_own_password(env):
    auth.bootstrap(); admin = signed_in()
    r = admin.post("/api/admin/users", json={"username": "stella.carvalho"}, headers=H).json()
    temp, sid = r["temporary_password"], r["user"]["id"]
    assert r["user"]["must_change"] and not r["user"]["is_admin"] and len(temp) >= 16
    assert admin.post("/api/admin/users", json={"username": "Stella.Carvalho"}, headers=H).status_code == 400   # names are unique, any case
    assert admin.post("/api/admin/users", json={"username": "bad name!"}, headers=H).status_code == 400
    stella = signed_in("stella.carvalho", temp, "stellas-own-pass-1")
    assert stella.get("/api/options").status_code == 200 and stella.get("/api/projects").status_code == 200
    assert stella.get("/api/admin/users").status_code == 403 and stella.get("/admin").headers["location"] == "/"
    for path in ("/api/settings/groq-backup", "/api/settings/google-fallback"):
        assert stella.put(path, json={"limit": 900}, headers=H).status_code == 403                 # the team's backup keys are the admin's
    assert stella.put("/api/settings/hold", json={"value": "relaxed"}, headers={**H, "X-Settings-Scope": "team"}).status_code == 403   # and so are the team's defaults
    assert stella.put("/api/settings/hold", json={"value": "relaxed"}, headers=H).status_code == 200  # her own settings are hers
    assert stella.get("/api/settings").json()["hold"] == "relaxed" and admin.get("/api/settings").json()["hold"] == "standard"
    users = admin.get("/api/admin/users").json()["users"]
    assert [u["username"] for u in users] == ["akash", "stella.carvalho"] and all("password" not in u for u in users)
    new = admin.post(f"/api/admin/users/{sid}/reset", headers=H).json()["temporary_password"]
    assert stella.get("/api/options").status_code == 401                                            # a reset signs them out
    assert client().post("/api/auth/login", json={"username": "stella.carvalho", "password": new}, headers=H).json()["user"]["must_change"]


def test_disabling_signs_out_and_there_is_always_an_admin(env):
    auth.bootstrap(); admin = signed_in()
    me = admin.get("/api/auth/me").json()["user"]["id"]
    sid = admin.post("/api/admin/users", json={"username": "bob"}, headers=H).json()["user"]["id"]
    bob_temp = admin.post(f"/api/admin/users/{sid}/reset", headers=H).json()["temporary_password"]
    bob = signed_in("bob", bob_temp, "bobs-own-password-1")
    assert admin.patch(f"/api/admin/users/{sid}", json={"disabled": True}, headers=H).json()["user"]["disabled"]
    assert bob.get("/api/options").status_code == 401
    r = client().post("/api/auth/login", json={"username": "bob", "password": "bobs-own-password-1"}, headers=H)
    assert r.status_code == 401 and "disabled" in r.json()["detail"]
    assert admin.patch(f"/api/admin/users/{me}", json={"disabled": True}, headers=H).status_code == 400   # not yourself
    assert admin.patch(f"/api/admin/users/{me}", json={"admin": False}, headers=H).status_code == 400
    admin.patch(f"/api/admin/users/{sid}", json={"disabled": False, "admin": True}, headers=H)
    assert admin.patch(f"/api/admin/users/{sid}", json={"admin": False}, headers=H).status_code == 200      # another admin remains
    with pytest.raises(auth.AuthError, match="at least one admin"):                               # the last admin stays, whoever asks
        auth.update_user(me, acting_uid=sid, is_admin=False)
    with pytest.raises(auth.AuthError, match="at least one admin"):
        auth.update_user(me, acting_uid=sid, disabled=True)


def test_passwords_and_sessions_are_stored_only_as_hashes(env):
    auth.bootstrap(); c = signed_in()
    token = c.cookies.get(auth.COOKIE)
    with sqlite3.connect(auth.db_path()) as db:
        dump = "\n".join(str(r) for t in ("users", "sessions") for r in db.execute(f"SELECT * FROM {t}"))
    assert PASSWORD not in dump and "akash-own-pass-456" not in dump and token not in dump and "scrypt$" in dump
    c.post("/api/auth/logout", headers=H)
    assert auth.session_user(token) is None and c.get("/api/options").status_code == 401
