"""Google's Gemini voices: natural, directable narration through the Gemini API (a key from Google AI Studio).

A voice spec 'gg:<voice name>' (for example 'gg:Zephyr') is spoken by Gemini. Gemini is told how to read each sentence in plain words
(a warm, upbeat presenter; plus the sentence's own tone, such as excited), which is what makes its delivery human. It returns no word
timings, so they are estimated from the sentence's letters (only cue-timed reveals use them). The key lives in Settings
(config.google_key) or GEMINI_API_KEY / GOOGLE_API_KEY.
"""
import base64, os, re, time, urllib.error

import numpy as np

from html2mp4 import usage
from html2mp4.cloudvoice import VoiceServiceError, fetch

API = "https://generativelanguage.googleapis.com/v1beta"
SR = 24000

MODELS = {   # id -> (name, description), best first: the first one a key can use is its default
    "gemini-3.8-flash-tts":         ("Flash 3.8", "Newest and quick; acts on tone tags such as [excited]"),
    "gemini-3.8-flash-lite-tts":    ("Lite 3.8", "Quickest and cheapest, a little plainer"),
    "gemini-3.1-flash-tts-preview": ("Flash 3.1", "Earlier preview of the 3.x voices"),
    "gemini-2.5-flash-preview-tts": ("Flash 2.5", "Follows a written reading style; slower than 3.8"),
    "gemini-2.5-pro-preview-tts":   ("Pro 2.5", "Rich delivery, follows a written reading style (slower)"),
}
DEFAULT_MODEL = "gemini-3.8-flash-tts"

VOICES = {   # Gemini's prebuilt voices, with Google's own one-word character
    "Zephyr": "Bright", "Puck": "Upbeat", "Laomedeia": "Upbeat", "Sadachbia": "Lively", "Fenrir": "Excitable", "Aoede": "Breezy",
    "Autonoe": "Bright", "Leda": "Youthful", "Achird": "Friendly", "Sulafat": "Warm", "Callirrhoe": "Easy-going", "Umbriel": "Easy-going",
    "Kore": "Firm", "Charon": "Informative", "Iapetus": "Clear", "Erinome": "Clear", "Algieba": "Smooth", "Despina": "Smooth",
    "Vindemiatrix": "Gentle", "Achernar": "Soft", "Schedar": "Even", "Gacrux": "Mature", "Pulcherrima": "Forward",
    "Zubenelgenubi": "Casual", "Sadaltager": "Knowledgeable", "Rasalgethi": "Informative", "Orus": "Firm", "Alnilam": "Firm",
    "Enceladus": "Breathy", "Algenib": "Gravelly",
}
FEMALE = {"Zephyr", "Laomedeia", "Aoede", "Autonoe", "Leda", "Sulafat", "Callirrhoe", "Kore", "Erinome", "Despina", "Vindemiatrix",
          "Achernar", "Gacrux", "Pulcherrima"}
DEFAULT_VOICE = "Zephyr"
STYLE = "Read this aloud as a warm, upbeat presenter in a friendly explainer video, naturally, like you're talking to one person"


class GoogleVoiceError(VoiceServiceError):
    """Gemini couldn't voice a sentence."""


_RESTING = {}                                   # a key that has nothing left, or doesn't work -> when to try it again
PROBE = "gemini-2.5-pro-preview-tts"            # a voice model that has no free allowance: how a key shows whether its project has billing on


def first_key():
    from html2mp4 import config
    return config.google_key() or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or None


def key():
    """A key to use, or None when Google isn't set up: the first one, else a fallback."""
    from html2mp4 import config
    return first_key() or next((k for k in config.google_fallback_keys() if k), None)


def billed(api_key):
    """Does this key's project have billing on? True or False; None when it couldn't be told (offline, a busy service). It asks for one word in a
    voice that has no free allowance: Google answers a free key with the name of the free quota it ran into."""
    body = {"contents": [{"parts": [{"text": "Hi."}]}], "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": DEFAULT_VOICE}}}}}
    try: _request(f"/models/{PROBE}:generateContent", body, api_key=api_key, timeout=60); return True
    except GoogleVoiceError as e: return False if getattr(e, "free", False) else None


def _generate(model, body, timeout=90):
    """One reading, with the first key; with a fallback when the first has nothing left today or doesn't work. The voice is the same, so nobody hears it.
    Fallbacks cost money, so a moment's "slow down" is simply waited for, and their monthly limit is kept."""
    from html2mp4 import config
    path, first, spare, problem = f"/models/{model}:generateContent", first_key(), [k for k in config.google_fallback_keys() if k and k != first_key()], None
    if not spare: return _request(path, body, timeout=timeout)
    if first and _RESTING.get(first, 0) <= time.time():
        try: return _request(path, body, api_key=first, timeout=timeout)
        except GoogleVoiceError as e:
            if not e.fatal: raise
            problem = e; _RESTING[first] = usage.next_pacific_midnight() if "used up" in str(e) else time.time() + 900
            print(f"[html2mp4] Google: {e} Carrying on with a fallback key.", flush=True)
    limit = config.google_fallback()["limit"]
    for k in spare:
        if _RESTING.get(k, 0) > time.time(): continue
        if usage.google_fallback_spent() >= limit:
            raise GoogleVoiceError(f"Google's free allowance is used up for today, and the fallback keys have reached their ${limit:.2f} limit for this month (Settings → Voice).", fatal=True) from problem
        try: got = _request(path, body, api_key=k, timeout=timeout)
        except GoogleVoiceError as e:
            if not e.fatal: raise
            problem = e; _RESTING[k] = time.time() + 3600; continue
        u = got.get("usageMetadata") or {}; usage.count_google_fallback(usage.gemini_cost(model, u.get("promptTokenCount", 0), u.get("candidatesTokenCount", 0))); return got
    raise problem or GoogleVoiceError("None of the Google keys can be used right now (Settings → Voice).", fatal=True)


def voices():
    return [{"id": n, "name": n, "desc": f"{d} · {'female' if n in FEMALE else 'male'}"} for n, d in VOICES.items()]


def _request(path, body=None, api_key=None, timeout=90):
    k = api_key or key()
    if not k: raise GoogleVoiceError("No Google (Gemini) API key is set. Add one in Settings → Voice.", fatal=True)
    try:
        got = fetch(f"{API}{path}", body, {"x-goog-api-key": k}, timeout)
        if ":generateContent" in path and k == first_key() and PROBE not in path: usage.count_google()                # Google doesn't say what's left, so the Studio counts
        return got
    except urllib.error.HTTPError as e:
        try: err = __import__("json").loads(e.read()).get("error", {})
        except Exception: err = {}                                         # noqa: BLE001
        msg, status = err.get("message", ""), err.get("status", "")
        if e.code in (400, 401, 403) and ("API key" in msg or status in ("PERMISSION_DENIED", "UNAUTHENTICATED")):
            raise GoogleVoiceError("Google didn't accept the API key. Check it in Settings → Voice (a key from aistudio.google.com).", fatal=True)
        if e.code == 429:
            wait = re.search(r"retry in ([\d.]+)s", msg)
            daily = "per day" in msg.lower() or "PerDay" in msg
            free = "FreeTier" in __import__("json").dumps(err.get("details", "")) or "free_tier" in msg
            if daily and k == first_key() and PROBE not in path: usage.used_up("google")
            e2 = GoogleVoiceError("Google's free allowance for today is used up." if daily else "Google asked to slow down (too many requests a minute).",
                                  fatal=daily)
            e2.free = free; raise e2 from _Wait(float(wait.group(1)) if wait else 20.0)
        if e.code == 404: raise GoogleVoiceError(f"This Google key can't use that voice model ({msg[:120]}).", fatal=True)
        raise GoogleVoiceError(f"Google returned an error ({e.code}{': ' + msg[:160] if msg else ''}).", fatal=e.code in (401, 403))
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise GoogleVoiceError(f"Couldn't reach Google ({getattr(e, 'reason', e)}). Check the internet connection.")


class _Wait(Exception):
    def __init__(self, seconds): super().__init__(seconds); self.seconds = seconds


def account(api_key=None):
    """{'ok': True, 'models': [the voice models this key can use]} for a working key."""
    got = _request("/models?pageSize=200", api_key=api_key, timeout=20).get("models", [])
    tts = [m["name"].split("/")[-1] for m in got if "tts" in m.get("name", "")]
    return {"ok": True, "models": tts}


def prompt(text, tone=(), pace=1.0, model=DEFAULT_MODEL):
    """What Gemini is sent. The 2.5 models follow a written reading style ("Read this aloud as ...: text"); the newer ones read such a
    style out loud, but act on tags in square brackets, as ElevenLabs' v3 does."""
    if not model.startswith("gemini-2.5"):
        tags = list(tone or ()) + (["slowly"] if pace < 0.95 else ["quickly"] if pace > 1.05 else [])
        return (" ".join(f"[{t}]" for t in tags) + " " + text).strip()
    how = STYLE
    if tone: how += f", sounding {' and '.join(tone)}"
    if pace < 0.95: how += ", a little slower than usual"
    elif pace > 1.05: how += ", a little quicker than usual"
    return f"{how}:\n{text}"


def synthesize(text, voice, model=None, pace=1.0, tone=()):
    """(audio as float32 at 24 kHz, [(word, estimated seconds), ...]) for one sentence."""
    model = model or DEFAULT_MODEL
    body = {"contents": [{"parts": [{"text": prompt(text, tone, pace, model)}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    for attempt in range(5):
        try:
            r = _generate(model, body)
            break
        except GoogleVoiceError as e:
            if e.fatal or attempt == 4: raise
            wait = e.__cause__.seconds if isinstance(e.__cause__, _Wait) else 2.0 * (attempt + 1)
            time.sleep(min(65.0, wait + 1))
    try: part = next(p["inlineData"] for p in r["candidates"][0]["content"]["parts"] if "inlineData" in p)
    except (KeyError, IndexError, StopIteration):
        raise GoogleVoiceError("Google returned no sound for a sentence (it may have been blocked as unsafe).")
    audio = decode(base64.b64decode(part["data"]), part.get("mimeType", ""))
    return audio, estimate_words(text, audio)


def decode(raw, mime=""):
    """Google's sound as float32 at 24 kHz. The 2.5 models send bare 16-bit samples (audio/L16); the newer ones send a whole WAV file,
    with a header before the sound and a Content Credentials (C2PA) block after it. Read as bare samples, that block (several KB of
    text) plays as a loud burst at the end of every clip, so a WAV is read by its chunks and only its sound is kept."""
    if raw[:4] == b"RIFF" or "wav" in mime.lower():
        import io, soundfile as sf
        a, sr = sf.read(io.BytesIO(raw), dtype="float32")
        if a.ndim > 1: a = a.mean(1)
        if sr != SR: a = np.interp(np.arange(int(len(a) * SR / sr)) * sr / SR, np.arange(len(a)), a).astype(np.float32)
        return a
    m = re.search(r"rate=(\d+)", mime)
    a = np.frombuffer(raw[:len(raw) // 2 * 2], "<i2").astype(np.float32) / 32768.0
    sr = int(m.group(1)) if m else SR
    if sr != SR: a = np.interp(np.arange(int(len(a) * SR / sr)) * sr / SR, np.arange(len(a)), a).astype(np.float32)
    return a


def passage_prompt(lines, model=DEFAULT_MODEL):
    """The narration of one or more slides as one reading: each sentence on its own line, with its own [tone] tags, and a [long pause] between them.
    Read together, the voice hears where the thought goes, so its rise and fall and emphasis follow the meaning instead of starting
    afresh each sentence. The long pauses are where the reading is cut back into sentences (the video then sets each pause itself)."""
    if not model.startswith("gemini-2.5"):
        return "\n[long pause]\n".join(prompt(t, tone, pace, model) for t, tone, pace in lines)
    return f"{STYLE}, as one flowing passage, with a clear pause between the sentences:\n" + "\n\n".join(t for t, _, _ in lines)


def read_passage(lines, voice, model=None):
    """Sentences voiced together in one request, as one recording (None when it can't be all of them). `lines`: [(text, tones, pace)]."""
    model = model or DEFAULT_MODEL
    body = {"contents": [{"parts": [{"text": passage_prompt(lines, model)}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    for attempt in range(5):
        try:
            r = _generate(model, body, timeout=240)      # a few slides take longer than a sentence
            break
        except GoogleVoiceError as e:
            if e.fatal or attempt == 4: raise
            wait = e.__cause__.seconds if isinstance(e.__cause__, _Wait) else 2.0 * (attempt + 1)
            time.sleep(min(65.0, wait + 1))
    try: part = next(p["inlineData"] for p in r["candidates"][0]["content"]["parts"] if "inlineData" in p)
    except (KeyError, IndexError, StopIteration): return None
    audio = decode(base64.b64decode(part["data"]), part.get("mimeType", ""))
    letters = sum(len(re.sub(r"\W", "", t)) for t, _, _ in lines)
    return audio if len(audio) and 0.03 < len(audio) / SR / max(1, letters) < 0.25 else None   # far too short or long: words were skipped or added


def pauses_in(audio, sr=SR, least=0.15):
    """The pauses inside a clip, as (start, end) seconds: 10 ms steps quieter than 6% of its loud level, for `least` seconds or longer. A click or a
    breath shorter than 0.1 s between two of them is part of one pause; the silence before the first word and after the last is not a pause."""
    hop = sr // 100; k = len(audio) // hop
    if k < 3: return []
    rms = np.sqrt((np.asarray(audio[:k * hop], np.float32).reshape(k, hop) ** 2).mean(1))
    q = np.concatenate([[False], rms < max(0.004, 0.06 * float(np.percentile(rms, 95))), [False]]).astype(np.int8)
    out = []
    for i, j in zip(np.where(np.diff(q) == 1)[0], np.where(np.diff(q) == -1)[0]):
        if (j - i) * 0.01 < least - 1e-9 and i and j < k: continue
        if out and i - out[-1][1] < 10: out[-1][1] = j                               # too little sound between them to be a word
        else: out.append([i, j])
    return [(round(i * 0.01, 2), round(j * 0.01, 2)) for i, j in out if i >= 10 and j <= k - 10 and (j - i) * 0.01 >= least - 1e-9]


STOP = re.compile(r"[,.;:!?…—–][\"”’')\]]*$")


def estimate_words(text, audio, sr=SR):
    """Word start times, for a voice that sends none. The clip's own pauses split it into stretches of speech; each pause is given to the gap
    between two words it fits best (by the letters said before it, and rather at a comma or a stop), and the words of a stretch are spread over
    it by their letters, with a little extra after punctuation. So a word after a pause starts when the voice does, not while it is still silent
    (spread over the whole clip, such a word came up to half a second early)."""
    words = text.split()
    loud = np.where(np.abs(audio) > 0.01)[0]
    if not words or not len(loud): return []
    start, end, n = loud[0] / sr, loud[-1] / sr, len(words)
    size = [len(re.sub(r"\W", "", w)) + 3 * len(re.findall(r"\d", w)) + 1 for w in words]          # (a digit is said as a word)
    cum = np.concatenate([[0], np.cumsum(size)]) / sum(size)
    gaps = sorted(sorted(((s, e) for s, e in pauses_in(audio, sr) if s > start and e < end), key=lambda g: g[0] - g[1])[:n - 1])      # the longest, at most one between two words
    said = list(zip([start] + [e for _, e in gaps], [s for s, _ in gaps] + [end])); total = sum(b - a for a, b in said) or 1e-6
    best = {0: (0.0, ())}                                              # the word a stretch starts at -> (how badly it fits so far, where the stretches before it start)
    for i, (a, b) in enumerate(said[:-1]):
        nxt = {}
        for j, (c, path) in best.items():
            for k in range(j + 1, n - (len(gaps) - 1 - i)):
                c2 = c + (cum[k] - cum[j] - (b - a) / total) ** 2 + (0 if STOP.search(words[k - 1]) else 0.05)
                if k not in nxt or c2 < nxt[k][0]: nxt[k] = (c2, path + (k,))
        best = nxt
    path = min((c + (1 - cum[j] - (said[-1][1] - said[-1][0]) / total) ** 2, p) for j, (c, p) in best.items())[1]
    out = []
    for (a, b), i, j in zip(said, (0,) + path, path + (n,)):
        w = [s + (3 if re.search(r"[,.;:!?]$", words[k]) else 0) for k, s in zip(range(i, j), size[i:j])]        # a word before a comma or a stop is drawn out
        out += [(words[k], float(a + (b - a) * sum(w[:k - i]) / sum(w))) for k in range(i, j)]
    return out
