"""Sign-in for the hosted Studio. Off unless HTML2MP4_LOGIN=1, so the desktop Studio is unchanged.

Users live in a small SQLite database next to the settings (`users.sqlite3` in the config folder, /data/config in the container).
Passwords are hashed with scrypt; sessions are random tokens kept only as hashes, carried in an HttpOnly, SameSite=Lax cookie that
is Secure unless HTML2MP4_COOKIE_SECURE=0 (plain-http local testing). The first admin is created from ADMIN_USERNAME and
ADMIN_INITIAL_PASSWORD when there are no users yet, and must choose a new password at first sign-in; so must anyone given a
temporary password by an admin.

Every page and API call needs a session except the sign-in page and its assets, /healthz, and the sign-in API itself. A write
(anything but GET/HEAD/OPTIONS) must also carry the header `X-Studio-Request: 1`, which a cross-site form can't send. Admin pages
and the Settings writes (shared by everyone until each user has their own settings) are for admins only.
"""
import base64, hashlib, hmac, os, re, secrets, sqlite3, threading, time

from html2mp4 import config

COOKIE = "h2m_session"
SESSION_SECONDS = 14 * 24 * 3600
CSRF_HEADER = "x-studio-request"
MIN_PASSWORD = 10
FAILS_PER_IP, FAILS_PER_USER, FAIL_WINDOW = 20, 6, 15 * 60
OPEN_PATHS = {"/healthz", "/login", "/api/auth/login", "/api/auth/me", "/static/app.css", "/static/login.js", "/favicon.ico"}
CHANGE_PATHS = {"/api/auth/me", "/api/auth/password", "/api/auth/logout", "/login", "/static/app.css", "/static/login.js"}
SAFE = {"GET", "HEAD", "OPTIONS"}
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._@-]{1,63}$")


class AuthError(ValueError):
    """A sign-in or account change that can't be done; the message is for the person."""


class TooMany(AuthError):
    def __init__(self, seconds): super().__init__(f"Too many attempts. Try again in {max(1, round(seconds / 60))} minute(s)."); self.seconds = seconds


def enabled(): return os.environ.get("HTML2MP4_LOGIN", "").strip().lower() in ("1", "true", "yes", "on")


def secure_cookie(): return os.environ.get("HTML2MP4_COOKIE_SECURE", "1").strip() not in ("0", "false", "no", "off")


# ---------------------------------------------------------------- storage

_lock = threading.RLock()


def db_path(): return config.CONFIG_DIR / "users.sqlite3"


def _db():
    path = db_path(); path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10); conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE, password TEXT NOT NULL,
            is_admin INTEGER NOT NULL DEFAULT 0, disabled INTEGER NOT NULL DEFAULT 0, must_change INTEGER NOT NULL DEFAULT 1,
            created REAL NOT NULL, last_login REAL);
        CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created REAL NOT NULL, expires REAL NOT NULL);""")
    return conn


def _hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return "scrypt$16384$8$1$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(digest).decode()


def _check_password(password, stored):
    try:
        _, n, r, p, salt, digest = stored.split("$")
        got = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(got, base64.b64decode(digest))
    except (ValueError, TypeError): return False


_DUMMY = _hash_password(secrets.token_hex(8))           # checked when the name is unknown, so a wrong name takes as long as a wrong password


def _token_hash(token): return hashlib.sha256(token.encode()).hexdigest()


def _view(row): return {"id": row["id"], "username": row["username"], "is_admin": bool(row["is_admin"]), "disabled": bool(row["disabled"]),
                        "must_change": bool(row["must_change"]), "created": row["created"], "last_login": row["last_login"]}


def check_password_rules(password, username=""):
    if len(password) < MIN_PASSWORD: raise AuthError(f"Use at least {MIN_PASSWORD} characters.")
    if username and password.strip().lower() == username.strip().lower(): raise AuthError("The password can't be your username.")


def temporary_password(): return "-".join(secrets.token_urlsafe(4) for _ in range(4))


# ---------------------------------------------------------------- users

def bootstrap():
    """The first admin, from ADMIN_USERNAME and ADMIN_INITIAL_PASSWORD, when there are no users yet. Returns its name, or None."""
    name, password = os.environ.get("ADMIN_USERNAME", "").strip(), os.environ.get("ADMIN_INITIAL_PASSWORD", "")
    if not (name and password): return None
    with _lock, _db() as conn:
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]: return None
        conn.execute("INSERT INTO users (username, password, is_admin, must_change, created) VALUES (?, ?, 1, 1, ?)", (name, _hash_password(password), time.time()))
    return name


def users():
    with _db() as conn: return [_view(r) for r in conn.execute("SELECT * FROM users ORDER BY username COLLATE NOCASE")]


def get_user(uid):
    with _db() as conn:
        r = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    return _view(r) if r else None


def add_user(username, is_admin=False):
    """A new user with a temporary password (returned once) that they must change at first sign-in."""
    username = (username or "").strip()
    if not NAME.match(username): raise AuthError("Use 2 to 64 letters, digits, dots, dashes, underscores or @, starting with a letter or digit.")
    temp = temporary_password()
    with _lock, _db() as conn:
        if conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone(): raise AuthError(f"There is already a user called “{username}”.")
        cur = conn.execute("INSERT INTO users (username, password, is_admin, must_change, created) VALUES (?, ?, ?, 1, ?)",
                           (username, _hash_password(temp), int(bool(is_admin)), time.time()))
        uid = cur.lastrowid
    return get_user(uid), temp


def reset_password(uid):
    """A new temporary password (returned once); the user must change it, and their sessions end."""
    temp = temporary_password()
    with _lock, _db() as conn:
        if not conn.execute("UPDATE users SET password = ?, must_change = 1 WHERE id = ?", (_hash_password(temp), uid)).rowcount: raise AuthError("No such user.")
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
    return temp


def _admins(conn): return conn.execute("SELECT COUNT(*) FROM users WHERE is_admin = 1 AND disabled = 0").fetchone()[0]


def update_user(uid, acting_uid, disabled=None, is_admin=None):
    with _lock, _db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
        if not row: raise AuthError("No such user.")
        if uid == acting_uid and (disabled or is_admin is False): raise AuthError("You can't disable yourself or remove your own admin rights.")
        if row["is_admin"] and not row["disabled"] and (disabled or is_admin is False) and _admins(conn) <= 1:
            raise AuthError("There must always be at least one admin.")
        if disabled is not None:
            conn.execute("UPDATE users SET disabled = ? WHERE id = ?", (int(bool(disabled)), uid))
            if disabled: conn.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
        if is_admin is not None: conn.execute("UPDATE users SET is_admin = ? WHERE id = ?", (int(bool(is_admin)), uid))
    return get_user(uid)


# ---------------------------------------------------------------- signing in

_fails = {}                                              # ("ip", address) / ("user", name) -> [times of failed attempts]


def _recent(key, now):
    times = [t for t in _fails.get(key, []) if now - t < FAIL_WINDOW]
    _fails[key] = times
    return times


def login(username, password, ip=""):
    """A new session token for the right name and password. Raises AuthError (TooMany when there were too many failures)."""
    now, name = time.time(), (username or "").strip().lower()
    with _lock:
        for key, limit in ((("ip", ip), FAILS_PER_IP), (("user", name), FAILS_PER_USER)):
            times = _recent(key, now)
            if len(times) >= limit: raise TooMany(FAIL_WINDOW - (now - times[0]))
    with _db() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username.strip(),)).fetchone() if username else None
    ok = _check_password(password or "", row["password"] if row else _DUMMY) and row is not None
    if not ok or row["disabled"]:
        with _lock:
            for key in (("ip", ip), ("user", name)): _fails.setdefault(key, []).append(now)
        raise AuthError("That username and password don't match." if not (ok and row["disabled"]) else "This account is disabled. Ask an admin.")
    with _lock:
        _fails.pop(("user", name), None)
    token = secrets.token_urlsafe(32)
    with _lock, _db() as conn:
        conn.execute("DELETE FROM sessions WHERE expires < ?", (now,))
        conn.execute("INSERT INTO sessions (token_hash, user_id, created, expires) VALUES (?, ?, ?, ?)", (_token_hash(token), row["id"], now, now + SESSION_SECONDS))
        conn.execute("UPDATE users SET last_login = ? WHERE id = ?", (now, row["id"]))
    return token, get_user(row["id"])


def session_user(token):
    """The signed-in user for a session token, or None (no such session, expired, or the user is disabled)."""
    if not token: return None
    with _db() as conn:
        row = conn.execute("SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ? AND s.expires > ?",
                           (_token_hash(token), time.time())).fetchone()
    return _view(row) if row and not row["disabled"] else None


def logout(token):
    if token:
        with _lock, _db() as conn: conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))


def change_password(uid, current, new, keep_token=None):
    with _db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    if not row or not _check_password(current or "", row["password"]): raise AuthError("Your current password isn't right.")
    if new == current: raise AuthError("Choose a password that's different from the current one.")
    check_password_rules(new or "", row["username"])
    with _lock, _db() as conn:
        conn.execute("UPDATE users SET password = ?, must_change = 0 WHERE id = ?", (_hash_password(new), uid))
        conn.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?", (uid, _token_hash(keep_token or "")))   # sign out elsewhere
    return get_user(uid)


# ---------------------------------------------------------------- the gate

SCOPE_HEADER = "X-Settings-Scope"          # "team": an admin changing the team's defaults instead of their own settings
TEAM_PATHS = ("/api/settings/groq-backup", "/api/settings/google-fallback", "/api/brandkit/")      # the team's own: backup keys that spend its money, the brand kit's files


def team_path(path): return path.startswith(TEAM_PATHS)


def admin_only(path, method, headers=None):
    """Only admins: the admin pages, the team's defaults (asked for with SCOPE_HEADER, or changes to the team's own settings). Everyone may
    change their own settings, which apply only to them."""
    if path == "/admin" or path.startswith("/api/admin/"): return True
    if (headers or {}).get(SCOPE_HEADER, "").strip().lower() == "team": return True
    return team_path(path) and method not in SAFE


def gate(path, method, token, headers):
    """What to do with a request in login mode: (None, user) to let it through, else (status, detail) to refuse it."""
    if method not in SAFE and headers.get(CSRF_HEADER) != "1": return 403, "This request is missing the Studio's request header."
    if path in OPEN_PATHS: return None, session_user(token)
    user = session_user(token)
    if not user: return 401, "Sign in to use the Studio."
    if user["must_change"] and path not in CHANGE_PATHS: return 403, "Choose a new password first."
    if admin_only(path, method, headers) and not user["is_admin"]: return 403, "Only an admin can do that."
    return None, user
