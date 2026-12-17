"""Groq voices: Canopy Labs' Orpheus, served by Groq, through the OpenAI-style speech endpoint.

A voice spec 'gq:<voice>' (for example 'gq:hannah') is spoken by Orpheus. It acts on short directions in square brackets, such as
[cheerful] or [whisper], so a sentence's tone is sent that way. A request takes at most 200 characters, so a longer sentence is said in
parts, split where a reader would breathe, and joined. It returns no word timings, so they are estimated (only cue-timed reveals use
them). The key lives in Settings (config.groq_key) or GROQ_API_KEY.
"""
import io, json, os, re, time, urllib.error, urllib.request

import numpy as np

from html2mp4 import usage
from html2mp4.cloudvoice import VoiceServiceError, tls

API = "https://api.groq.com/openai/v1"
SR = 24000
MODEL = "canopylabs/orpheus-v1-english"
MAX_CHARS = 200
VOICES = {   # Orpheus' English voices
    "hannah": "Bright and friendly · female", "autumn": "Warm · female", "diana": "Clear · female",
    "troy": "Energetic · male", "austin": "Casual · male", "daniel": "Calm · male",
}
DEFAULT_VOICE = "hannah"


class GroqVoiceError(VoiceServiceError):
    """Groq couldn't voice a sentence."""


TERMS_URL = "https://console.groq.com/playground?model=canopylabs/orpheus-v1-english"
_RESTING = {}                                   # a key that has nothing left for now -> when to try it again


def first_key():
    from html2mp4 import config
    return config.groq_key() or os.environ.get("GROQ_API_KEY") or None


def key():
    """A key to use, or None when Groq isn't set up: the first one, else the backup."""
    from html2mp4 import config
    return first_key() or config.groq_backup_key()


def voices(): return [{"id": v, "name": v.title(), "desc": d} for v, d in VOICES.items()]


def _request(path, body=None, api_key=None, timeout=60, raw=False):
    k = api_key or key()
    if not k: raise GroqVoiceError("No Groq API key is set. Add one in Settings → Voice.", fatal=True)
    req = urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {k}", "Content-Type": "application/json",
                                          "User-Agent": "html2mp4-studio/1.0"},          # the default Python agent is turned away
                                 method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=tls()) as r:
            data = r.read()
            try:
                if k == first_key(): usage.note_groq(r.headers)                                # what's left, as Groq reports it with every answer
            except Exception: pass                                         # noqa: BLE001
            return data if raw else json.loads(data)
    except urllib.error.HTTPError as e:
        try: err = json.loads(e.read()).get("error", {})
        except Exception: err = {}                                         # noqa: BLE001
        msg, code = err.get("message", ""), err.get("code", "")
        if e.code == 401 or code == "invalid_api_key":
            raise GroqVoiceError("Groq didn't accept the API key. Check it in Settings → Voice (a key from console.groq.com).", fatal=True)
        if "terms" in msg.lower() or code == "model_terms_required":
            raise GroqVoiceError("Groq needs the Orpheus voice's terms accepted once for this account: open console.groq.com/playground?model=canopylabs/orpheus-v1-english "
                                 "and accept them, then try again.", fatal=True)
        if e.code == 429:
            wait = float(e.headers.get("retry-after") or 0) or (float(m.group(1)) if (m := re.search(r"try again in ([\d.]+)s", msg)) else 15.0)
            daily = "per day" in msg.lower() or "(rpd)" in msg.lower() or "(tpd)" in msg.lower()
            if daily and k == first_key(): usage.used_up("groq")
            raise GroqVoiceError("Groq's free allowance for today is used up." if daily else "Groq asked to slow down (too many requests a minute).",
                                 fatal=daily) from _Wait(wait)
        raise GroqVoiceError(f"Groq returned an error ({e.code}{': ' + msg[:160] if msg else ''}).", fatal=e.code == 403)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise GroqVoiceError(f"Couldn't reach Groq ({getattr(e, 'reason', e)}). Check the internet connection.")


class _Wait(Exception):
    def __init__(self, seconds): super().__init__(seconds); self.seconds = seconds


def account(api_key=None):
    """{'ok': True, 'voice_model': bool} for a working key (whether it lists the Orpheus voice model)."""
    got = _request("/models", api_key=api_key, timeout=20).get("data", [])
    return {"ok": True, "voice_model": any(m.get("id") == MODEL for m in got)}


def pieces(text, limit=MAX_CHARS):
    """The sentence in parts of at most `limit` characters, split at the latest comma, dash or semicolon (else a space) that fits."""
    out, rest = [], " ".join(text.split())
    while len(rest) > limit:
        cut = max((m.end() for m in re.finditer(r"[,;:—–]\s", rest[:limit + 1])), default=0) or rest.rfind(" ", 0, limit + 1)
        if cut <= 0: cut = limit
        out.append(rest[:cut].strip()); rest = rest[cut:].strip()
    return out + ([rest] if rest else [])


def directions(tone=(), pace=1.0):
    tags = list(tone or ()) + (["slowly"] if pace < 0.95 else ["quickly"] if pace > 1.05 else [])
    return " ".join(f"[{t}]" for t in tags)


def together(lines):
    """Several sentences as one request: each with its directions where they change, so one feeling carries on instead of being announced at every
    sentence. `lines`: [(_, _, directions, text)]."""
    out, now = [], None
    for _, _, lead, text in lines:
        if lead and lead != now: out.append(lead)
        now = lead; out.append(text)
    return " ".join(out)


def terms_accepted(api_key):
    """Can this key's account use the voice? True, or False when its one-time terms still have to be accepted. None: it couldn't be told (the
    allowance is used up, offline). It says one word, as Groq has no other way to ask."""
    try: _request("/audio/speech", {"model": MODEL, "voice": DEFAULT_VOICE, "input": "Hi.", "response_format": "wav"}, api_key=api_key, timeout=40, raw=True); return True
    except GroqVoiceError as e: return False if "terms" in str(e) else None


def _speech(body):
    """The sound of one request, with the first key; with the backup when the first has nothing left today, or can't be used. The voice is the same, so
    nobody hears the change. The first key is tried again after a while, as its requests come back through the day."""
    from html2mp4 import config
    first, backup = first_key(), config.groq_backup_key(); problem = None
    if first and not (backup and _RESTING.get(first, 0) > time.time()):
        try: return _request("/audio/speech", body, timeout=90, raw=True, **({"api_key": first} if backup else {}))
        except GroqVoiceError as e:
            if not backup or not e.fatal: raise
            problem = e; _RESTING[first] = time.time() + max(300.0, min(1800.0, getattr(e.__cause__, "seconds", 900.0)))
            print(f"[html2mp4] Groq: {e} Carrying on with the backup key.", flush=True)
    if not backup: return _request("/audio/speech", body, timeout=90, raw=True)                     # (says that no key is set)
    limit = config.groq_backup()["limit"]
    if usage.backup_spent() + len(body["input"]) * usage.GROQ_PER_LETTER > limit:
        raise GroqVoiceError(f"Groq's free allowance is used up for now, and the backup key has reached its ${limit:.2f} limit for this month (Settings → Voice).", fatal=True) from problem
    data = _request("/audio/speech", body, api_key=backup, timeout=90, raw=True); usage.count_backup(len(body["input"])); return data


HOLES = (1216, 1584, 1888, 3088, 4096)          # samples: the sizes of the pieces that go missing


def lost(audio):
    """Seconds of a recording that Groq lost. Often enough to matter (about one saved sentence in ten, December 2026) its sound comes back with pieces
    replaced by digital silence, up to half of it, so the voice stutters like a bad phone line. The pieces have a few exact sizes, again and again, which
    tells them from real pauses: those can be pure silence too, but are of any length."""
    z = np.abs(np.asarray(audio)) <= 1e-4; d = np.diff(np.r_[0, z.astype(int), 0]); s, e = np.where(d == 1)[0], np.where(d == -1)[0]
    inside = [int(y - x) for x, y in zip(s, e) if x > 0 and y < len(z) and y - x >= 400]
    again = lambda n: sum(abs(n - m) <= 2 for m in inside) >= 3                                       # a size not seen before, but the same one over and over: no reader pauses like that
    runs = [n for n in inside if any(abs(n - h) <= 30 for h in HOLES) or again(n)]
    return sum(runs) / SR if len(runs) > 1 else 0.0


TAKES = 4                                       # how often a damaged recording is asked for again


def _say(text, voice):
    """One request, whole: a recording with pieces missing is asked for again, and the best one is kept."""
    best, gone = None, None
    for take in range(TAKES):
        try: a = _once(text, voice)
        except GroqVoiceError:
            if best is None: raise
            break                                                          # nothing left to ask with: the best so far
        now = lost(a)
        if best is None or now < gone: best, gone = a, now
        if not now: break
        print(f"[html2mp4] Groq sent a recording with {now:.1f} s missing; asking again", flush=True)
    return best


def _once(text, voice):
    body = {"model": MODEL, "voice": voice, "input": text, "response_format": "wav"}
    for attempt in range(5):
        try:
            data = _speech(body)
            break
        except GroqVoiceError as e:
            if e.fatal or attempt == 4: raise
            time.sleep(min(65.0, (e.__cause__.seconds if isinstance(e.__cause__, _Wait) else 2.0 * (attempt + 1)) + 0.5))
    import soundfile as sf
    a, sr = sf.read(io.BytesIO(data), dtype="float32")
    if a.ndim > 1: a = a.mean(1)
    if sr != SR: a = np.interp(np.arange(int(len(a) * SR / sr)) * sr / SR, np.arange(len(a)), a).astype(np.float32)
    return a


def synthesize(text, voice, pace=1.0, tone=()):
    """(audio as float32 at 24 kHz, [(word, estimated seconds), ...]) for one sentence."""
    lead = directions(tone, pace)
    budget = MAX_CHARS - (len(lead) + 1 if lead else 0)
    parts = [_say((lead + " " + p).strip(), voice) for p in pieces(text, budget)]
    gap = np.zeros(int(0.12 * SR), np.float32)                          # a breath where a long sentence was split
    audio = np.concatenate([x for p in parts for x in (p, gap)][:-1]) if parts else np.zeros(0, np.float32)
    from html2mp4.googlevoice import estimate_words
    return audio, estimate_words(text, audio, SR)
