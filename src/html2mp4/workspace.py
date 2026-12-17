"""Whose work a request or a background job is doing, in the hosted Studio (sign-in on): each person has their own modules,
media, videos and uploads under /data/users/<id>/. On a laptop (no sign-in) there is no workspace and every folder is the usual
one, so nothing changes.

The sign-in gate sets the workspace for each request (a context variable; FastAPI carries it into the thread that runs the
request). A background thread doesn't inherit it, so threads that do someone's work are started with `thread()`, which hands
the starting request's workspace to the thread explicitly; long-lived workers set it per job with `using()`.
"""
import contextlib, contextvars, os, pathlib, threading

_current = contextvars.ContextVar("html2mp4_workspace", default=None)


def users_root():
    from html2mp4 import config
    return pathlib.Path(os.environ.get("HTML2MP4_USERS", config.CONFIG_DIR.parent / "users"))


def for_user(user):
    """The workspace of a signed-in user: {"user_id", "username", "root"}."""
    if not user: return None
    return {"user_id": int(user["id"]), "username": user["username"], "root": str(users_root() / str(int(user["id"])))}


def current(): return _current.get()


def owner():
    """The id of the person whose work this is, or None on a laptop."""
    ws = _current.get()
    return ws["user_id"] if ws else None


def use(ws): return _current.set(ws)


def reset(token): _current.reset(token)


@contextlib.contextmanager
def using(ws):
    """Do some work as `ws` (a workspace dict, or None for no workspace)."""
    token = _current.set(ws)
    try: yield ws
    finally: _current.reset(token)


def folder(kind, default):
    """The folder for `kind` (modules, media, videos, uploads) in the current workspace, else `default` (the laptop folder)."""
    ws = _current.get()
    if not ws: return pathlib.Path(default)
    return pathlib.Path(ws["root"]) / kind


def thread(target, *args, **kwargs):
    """Start a daemon thread that does `target(*args, **kwargs)` as the current workspace (captured now, explicitly)."""
    ws = _current.get()
    def run():
        with using(ws): target(*args, **kwargs)
    t = threading.Thread(target=run, daemon=True); t.start()
    return t


def bound(fn):
    """`fn`, working in the current workspace on whatever thread it is called (a thread pool's threads start without one)."""
    ws = _current.get()
    def run(*args, **kwargs):
        with using(ws): return fn(*args, **kwargs)
    return run


def mine(job):
    """Whether a job (a dict with an "owner") belongs to whoever is asking. On a laptop everything is everyone's."""
    ws = _current.get()
    return ws is None or job.get("owner") == ws["user_id"]
