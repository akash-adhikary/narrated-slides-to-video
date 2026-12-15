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


def key():
    from html2mp4 import config
    return config.google_key() or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or None


def voices():
    return [{"id": n, "name": n, "desc": f"{d} · {'female' if n in FEMALE else 'male'}"} for n, d in VOICES.items()]


def _request(path, body=None, api_key=None, timeout=90):
    k = api_key or key()
    if not k: raise GoogleVoiceError("No Google (Gemini) API key is set. Add one in Settings → Voice.", fatal=True)
    try:
        got = fetch(f"{API}{path}", body, {"x-goog-api-key": k}, timeout)
        if ":generateContent" in path: usage.count_google()                # Google doesn't say what's left, so the Studio counts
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
            if daily: usage.used_up("google")
            raise GoogleVoiceError("Google's free allowance for today is used up." if daily else "Google asked to slow down (too many requests a minute).",
                                   fatal=daily) from _Wait(float(wait.group(1)) if wait else 20.0)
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
            r = _request(f"/models/{model}:generateContent", body)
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
    """One slide's narration as one reading: each sentence on its own line, with its own [tone] tags, and a [long pause] between them.
    Read together, the voice hears where the thought goes, so its rise and fall and emphasis follow the meaning instead of starting
    afresh each sentence. The long pauses are where the reading is cut back into sentences (the video then sets each pause itself)."""
    if not model.startswith("gemini-2.5"):
        return "\n[long pause]\n".join(prompt(t, tone, pace, model) for t, tone, pace in lines)
    return f"{STYLE}, as one flowing passage, with a clear pause between the sentences:\n" + "\n\n".join(t for t, _, _ in lines)


def _silences(audio, sr=SR, least=0.12):
    """[(start, end)] seconds of the quiet stretches inside a clip (not before the first word or after the last)."""
    hop = int(0.01 * sr)
    n = len(audio) // hop
    if not n: return []
    rms = np.sqrt((audio[:n * hop].reshape(n, hop) ** 2).mean(1))
    loud = np.where(rms > max(0.004, 0.08 * float(np.percentile(rms, 95))))[0]
    if not len(loud): return []
    quiet = rms <= max(0.004, 0.08 * float(np.percentile(rms, 95)))
    out, k = [], loud[0]
    while k <= loud[-1]:
        if quiet[k]:
            j = k
            while j <= loud[-1] and quiet[j]: j += 1
            if (j - k) * 0.01 >= least: out.append((k * 0.01, j * 0.01))
            k = j
        else: k += 1
    return out


POS_WEIGHT, LEN_CAP, RATE_SPREAD, MIN_BREAK = 3.0, 1.5, 1.6, 0.45     # tuned on joined clips: no wrong cuts


def split_passage(audio, texts, sr=SR):
    """Cut a passage into its sentences at the quiet stretches the voice left between them: the ones nearest where each sentence should
    end (by its share of the letters), preferring longer pauses. Returns [(clip, pause after it in seconds)], or None when the passage
    can't be cut cleanly (too few pauses), so the sentences are voiced one by one instead."""
    n = len(texts)
    if n == 1: return [(audio, 0.0)]
    gaps = _silences(audio, sr)
    if len(gaps) < n - 1: return None
    loud = np.where(np.abs(audio) > 0.01)[0]
    a0, a1 = loud[0] / sr, loud[-1] / sr
    w = [len(re.sub(r"\W", "", t)) + 4 for t in texts]
    want = [a0 + (a1 - a0) * sum(w[:k + 1]) / sum(w) for k in range(n - 1)]
    span = max(1e-6, a1 - a0)
    def cost(k, g): s, e = gaps[g]; return POS_WEIGHT * abs((s + e) / 2 - want[k]) / span - min(e - s, LEN_CAP)
    inf = float("inf")
    best = [[inf] * len(gaps) for _ in range(n - 1)]; back = [[-1] * len(gaps) for _ in range(n - 1)]
    for g in range(len(gaps)): best[0][g] = cost(0, g)
    for k in range(1, n - 1):
        for g in range(k, len(gaps)):
            j = min(range(k - 1, g), key=lambda x: best[k - 1][x])
            if best[k - 1][j] < inf: best[k][g] = best[k - 1][j] + cost(k, g); back[k][g] = j
    g = min(range(len(gaps)), key=lambda x: best[n - 2][x])
    if best[n - 2][g] == inf: return None
    picks = [g]
    for k in range(n - 2, 0, -1): picks.append(back[k][picks[-1]])
    picks = [gaps[x] for x in reversed(picks)]
    for (s, e), t in zip(picks, want):                                          # a cut far from where its sentence should end is a misreading,
        if abs((s + e) / 2 - t) > max(1.2, 0.25 * span) or e - s < MIN_BREAK: return None   # and a short one isn't the break asked for
    edges = [a0] + [x for s, e in picks for x in (s, e)] + [a1]
    rates = [(edges[2 * k + 1] - edges[2 * k]) / wk for k, wk in enumerate(w)]   # seconds per letter of each piece: a cut in the wrong
    mean = sum(edges[2 * k + 1] - edges[2 * k] for k in range(n)) / sum(w)       # place makes one piece far too fast and its neighbour
    if any(not mean / RATE_SPREAD <= r <= mean * RATE_SPREAD for r in rates): return None   # far too slow: voice those one by one
    pad = int(0.03 * sr)
    out = []
    for k in range(n):
        st, en = edges[2 * k], edges[2 * k + 1]
        if k: st -= min(0.15, (picks[k - 1][1] - picks[k - 1][0]) / 2)              # into the pause on each side: a soft start or a
        if k < n - 1: en += min(0.15, (picks[k][1] - picks[k][0]) / 2)              # fading word end is quieter than the cut level
        clip = audio[max(0, int(st * sr) - pad): int(en * sr) + pad]
        out.append((clip, round(picks[k][1] - picks[k][0], 3) if k < n - 1 else 0.0))
    return out


def synthesize_passage(lines, voice, model=None):
    """One slide's sentences voiced together. `lines`: [(text, tones, pace)]. Returns [(audio, words, pause after)] per sentence, or
    None when the reading can't be cut into its sentences (the caller then voices them one by one)."""
    model = model or DEFAULT_MODEL
    body = {"contents": [{"parts": [{"text": passage_prompt(lines, model)}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    for attempt in range(5):
        try:
            r = _request(f"/models/{model}:generateContent", body)
            break
        except GoogleVoiceError as e:
            if e.fatal or attempt == 4: raise
            wait = e.__cause__.seconds if isinstance(e.__cause__, _Wait) else 2.0 * (attempt + 1)
            time.sleep(min(65.0, wait + 1))
    try: part = next(p["inlineData"] for p in r["candidates"][0]["content"]["parts"] if "inlineData" in p)
    except (KeyError, IndexError, StopIteration): return None
    audio = decode(base64.b64decode(part["data"]), part.get("mimeType", ""))
    texts = [t for t, _, _ in lines]
    letters = sum(len(re.sub(r"\W", "", t)) for t in texts)
    if not len(audio) or not 0.03 < len(audio) / SR / max(1, letters) < 0.2: return None      # far too short or long: words were skipped or added
    parts = split_passage(audio, texts)
    if not parts: return None
    return [(a, estimate_words(t, a), pause) for (a, pause), t in zip(parts, texts)]


def estimate_words(text, audio, sr=SR):
    """Word start times spread over the spoken part of the clip by letter count, with a little extra after punctuation."""
    words = text.split()
    loud = np.where(np.abs(audio) > 0.01)[0]
    if not words or not len(loud): return []
    start, end = loud[0] / sr, loud[-1] / sr
    weights = [len(re.sub(r"\W", "", w)) + 1 + (3 if re.search(r"[,.;:!?]$", w) else 0) for w in words]
    total, acc, out = sum(weights), 0, []
    for w, k in zip(words, weights):
        out.append((w, start + (end - start) * acc / total)); acc += k
    return out
