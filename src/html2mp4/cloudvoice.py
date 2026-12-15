"""What the online voice services (ElevenLabs, Google) have in common: the error a failing one raises, and how one is named.

A voice spec's base names its engine: 'el:<voice id>' is ElevenLabs, 'gg:<voice name>' is Google (Gemini), 'gq:<voice>' is Groq
(Orpheus), anything else is a Kokoro voice on this computer.
"""
import functools, json, ssl, urllib.error, urllib.request


class VoiceServiceError(RuntimeError):
    """An online voice couldn't voice a sentence. `fatal` (bad key, out of credits) means every further request will fail the same way."""
    def __init__(self, message, fatal=False):
        super().__init__(message); self.fatal = fatal


def engine(spec):
    base = str(spec).split("|")[0]
    return {"el:": "elevenlabs", "gg:": "google", "gq:": "groq"}.get(base[:3], "kokoro")


def online(spec): return engine(spec) != "kokoro"


PREFIXES = ("el:", "gg:", "gq:")
NAMES = {"elevenlabs": "ElevenLabs", "google": "Google", "groq": "Groq", "kokoro": "Kokoro"}


@functools.lru_cache(maxsize=1)
def tls():
    """Trusted certificates for HTTPS. Python from python.org doesn't use the system's, so use certifi's bundle when it's there."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError: return ssl.create_default_context()


def fetch(url, body=None, headers=None, timeout=60):
    """(status, parsed JSON or None) of an HTTPS request; raises urllib errors for the caller to word."""
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "Accept": "application/json", **(headers or {})},
                                 method="POST" if body is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout, context=tls()) as r: return json.loads(r.read())
