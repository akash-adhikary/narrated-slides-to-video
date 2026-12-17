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


def key():
    from html2mp4 import config
    return config.groq_key() or os.environ.get("GROQ_API_KEY") or None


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
            try: usage.note_groq(r.headers)                                # what's left, as Groq reports it with every answer
            except Exception: pass                                         # noqa: BLE001
            return data if raw else json.loads(data)
    except urllib.error.HTTPError as e:
        try: err = json.loads(e.read()).get("error", {})
        except Exception: err = {}                                         # noqa: BLE001
        msg, code = err.get("message", ""), err.get("code", "")
        if e.code == 401 or code == "invalid_api_key":
            raise GroqVoiceError("Groq didn't accept the API key. Check it in Settings → Voice (a key from console.groq.com).", fatal=True)
        if "terms" in msg.lower() or code == "model_terms_required":
            raise GroqVoiceError("Groq needs the Orpheus voice's terms accepted once: open console.groq.com/playground?model=canopylabs/orpheus-v1-english "
                                 "and accept them, then try again.", fatal=True)
        if e.code == 429:
            wait = float(e.headers.get("retry-after") or 0) or (float(m.group(1)) if (m := re.search(r"try again in ([\d.]+)s", msg)) else 15.0)
            daily = "per day" in msg.lower() or "(rpd)" in msg.lower() or "(tpd)" in msg.lower()
            if daily: usage.used_up("groq")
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


def _say(text, voice):
    body = {"model": MODEL, "voice": voice, "input": text, "response_format": "wav"}
    for attempt in range(5):
        try:
            data = _request("/audio/speech", body, timeout=90, raw=True)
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
