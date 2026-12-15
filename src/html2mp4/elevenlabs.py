"""ElevenLabs voices: lifelike narration with natural inflection, as an alternative to the local Kokoro voice.

A voice spec 'el:<voice id>' (see cli.split_voice) is spoken by ElevenLabs. Sentences are sent one at a time with the sentences around
them as context, so the delivery flows like one read-through, and each comes back with character timings, turned into word timings for
cue-timed reveals. The key lives in Settings (config.elevenlabs_key) or ELEVENLABS_API_KEY.
"""
import base64, json, os, time, urllib.error, urllib.request

from html2mp4.cloudvoice import VoiceServiceError, tls

import numpy as np

API = "https://api.elevenlabs.io"
SR = 24000                                  # pcm_24000: the same rate as the Kokoro clips

MODELS = {   # id -> (name, description)
    "eleven_multilingual_v2": ("Natural", "Most lifelike and steady · Multilingual v2"),
    "eleven_v3":              ("Expressive", "Most emotional range; acts on [excited], [whispers], [laughs]… · v3"),
    "eleven_turbo_v2_5":      ("Fast", "Quicker and half the credits, a little less rich · Turbo v2.5"),
}
DEFAULT_MODEL = "eleven_multilingual_v2"

# ElevenLabs' own default voices (available on every plan). Jessica is the default narrator: bright, warm and upbeat.
DEFAULT_VOICE = "cgSgspJ2msm6clMCkdW9"
PREMADE = {
    "cgSgspJ2msm6clMCkdW9": ("Jessica", "Playful, bright and warm · US female"),
    "FGY2WhTYpPnrIDTdsKH5": ("Laura", "Enthusiastic and quirky · US female"),
    "EXAVITQu4vr4xnSDxMaL": ("Sarah", "Confident and reassuring · US female"),
    "Xb7hH8MSUJpSbSDYk0k2": ("Alice", "Clear and engaging · UK female"),
    "XrExE9yKIg1WjnnlVkGX": ("Matilda", "Knowledgeable and friendly · US female"),
    "iP95p4xoKVk53GoZ742B": ("Chris", "Charming and down-to-earth · US male"),
    "TX3LPaxmHKxFdv7VOQHJ": ("Liam", "Energetic and upbeat · US male"),
    "bIHbv24MWmeRgasZH58o": ("Will", "Relaxed optimist · US male"),
    "cjVigY5qzO86Huf0OWal": ("Eric", "Smooth and trustworthy · US male"),
    "JBFqnCBsd6RMkjVDRZzb": ("George", "Warm storyteller · UK male"),
}
LIVELY = {"excited", "energetic", "enthusiastic", "upbeat", "cheerful", "happy", "playful", "amazed", "surprised", "dramatic", "emphatic", "proud"}


class ElevenLabsError(VoiceServiceError):
    """ElevenLabs couldn't voice a sentence. `fatal` (bad key, out of credits) means every further request will fail the same way."""


def key():
    from html2mp4 import config
    return config.elevenlabs_key() or os.environ.get("ELEVENLABS_API_KEY") or None


def _request(path, body=None, api_key=None, timeout=60):
    k = api_key or key()
    if not k: raise ElevenLabsError("No ElevenLabs API key is set. Add one in Settings → Voice.", fatal=True)
    req = urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"xi-api-key": k, "Content-Type": "application/json", "Accept": "application/json"},
                                 method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=tls()) as r: return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try: detail = json.loads(e.read()).get("detail")
        except Exception: detail = None                                    # noqa: BLE001
        status = (detail or {}).get("status", "") if isinstance(detail, dict) else ""
        msg = (detail or {}).get("message", "") if isinstance(detail, dict) else str(detail or "")
        if (e.code == 401 and status != "missing_permissions") or (e.code in (400, 401) and "api key" in msg.lower()):
            raise ElevenLabsError("ElevenLabs didn't accept the API key. Check it in Settings → Voice.", fatal=True)
        if status in ("quota_exceeded", "insufficient_credits") or "quota" in msg.lower() or "credits" in msg.lower():
            raise ElevenLabsError("Your ElevenLabs credits for this month are used up.", fatal=True)
        if e.code == 429: raise ElevenLabsError("ElevenLabs is busy (too many requests at once).")
        raise ElevenLabsError(f"ElevenLabs returned an error ({e.code}{': ' + msg if msg else ''}).", fatal=e.code in (401, 402, 403))
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ElevenLabsError(f"Couldn't reach ElevenLabs ({getattr(e, 'reason', e)}). Check the internet connection.")


def account(api_key=None):
    """{'ok': True, 'used': n, 'limit': n, 'tier': name} for a working key (used/limit are None if the key may not read them)."""
    try:
        s = _request("/v1/user/subscription", api_key=api_key, timeout=15)
        return {"ok": True, "used": s.get("character_count"), "limit": s.get("character_limit"), "tier": s.get("tier"),
                "resets_at": s.get("next_character_count_reset_unix")}
    except ElevenLabsError as e:
        if "didn't accept" in str(e): raise
        _request("/v1/models", api_key=api_key, timeout=15)               # a key limited to text-to-speech can still list models
        return {"ok": True, "used": None, "limit": None, "tier": None}


_VOICES = {"at": 0.0, "list": None}


def voices():
    """The voices this account can use: its own and the default ones, as [{id, name, desc}]. Without a key, the default ones."""
    if _VOICES["list"] is not None and time.time() - _VOICES["at"] < 600: return _VOICES["list"]
    out = [{"id": i, "name": n, "desc": d} for i, (n, d) in PREMADE.items()]
    if key():
        try:
            got = _request("/v1/voices", timeout=15).get("voices", [])
            seen = {v["id"] for v in out}
            for v in got:
                if v.get("voice_id") in seen: continue
                lab = v.get("labels") or {}
                desc = " · ".join(x for x in (lab.get("description") or lab.get("descriptive"), lab.get("accent"), lab.get("gender")) if x)
                out.append({"id": v["voice_id"], "name": v.get("name", "Voice"), "desc": desc or v.get("category", "")})
        except ElevenLabsError: pass
    _VOICES.update(at=time.time(), list=out)
    return out


def voice_name(voice_id):
    return next((v["name"] for v in voices() if v["id"] == voice_id), PREMADE.get(voice_id, ("ElevenLabs voice",))[0])


def settings_for(model, tone, pace):
    """Voice settings: a little less stable than the default for more lively delivery; a lively tone lifts the style further."""
    lively = bool(set(tone or ()) & LIVELY)
    if model == "eleven_v3":                                                 # v3 takes only 0 (creative), 0.5 (natural) or 1 (robust)
        return {"stability": 0.5, "similarity_boost": 0.8, "use_speaker_boost": True}
    return {"stability": 0.32 if lively else 0.42, "similarity_boost": 0.8, "style": 0.5 if lively else 0.3, "use_speaker_boost": True,
            "speed": round(max(0.7, min(1.2, pace)), 3)}


def synthesize(text, voice_id, model=None, pace=1.0, tone=(), previous="", following=""):
    """(audio as float32 at 24 kHz, [(word, seconds), ...]) for one sentence."""
    model = model or DEFAULT_MODEL
    said = (" ".join(f"[{t}]" for t in tone) + " " + text).strip() if model == "eleven_v3" and tone else text
    body = {"text": said, "model_id": model, "voice_settings": settings_for(model, tone, pace)}
    if model != "eleven_v3":                                                 # the sentences around it, so the delivery flows
        if previous: body["previous_text"] = previous[-600:]
        if following: body["next_text"] = following[:600]
    for attempt in range(4):
        try:
            r = _request(f"/v1/text-to-speech/{voice_id}/with-timestamps?output_format=pcm_24000", body)
            break
        except ElevenLabsError as e:
            if e.fatal or attempt == 3: raise
            time.sleep(1.5 * (attempt + 1))
    audio = np.frombuffer(base64.b64decode(r["audio_base64"]), "<i2").astype(np.float32) / 32768.0
    if model == "eleven_v3" and abs(pace - 1) > 0.02: audio = _tempo(audio, pace)  # v3 has no speed setting
    else: pace = 1.0
    words = _words(r.get("alignment") or r.get("normalized_alignment") or {})
    return audio, [(w, t / pace) for w, t in words]


def _words(al):
    """Word start times from ElevenLabs' character timings, skipping [tags]."""
    chars, starts = al.get("characters") or [], al.get("character_start_times_seconds") or []
    out, cur, at, tag = [], "", 0.0, False
    for c, s in zip(chars, starts):
        if c == "[": tag = True
        if tag:
            if c == "]": tag = False
            continue
        if c.isspace():
            if cur: out.append((cur, at)); cur = ""
            continue
        if not cur: at = s
        cur += c
    if cur: out.append((cur, at))
    return out


def _tempo(audio, factor):
    import subprocess
    from html2mp4.cli import FFMPEG
    out = subprocess.run([FFMPEG, "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af", f"atempo={factor:.4f}",
                          "-f", "f32le", "-"], input=np.asarray(audio, "<f4").tobytes(), capture_output=True, check=True).stdout
    return np.frombuffer(out, "<f4").copy()
