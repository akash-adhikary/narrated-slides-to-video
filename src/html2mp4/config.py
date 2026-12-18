"""User settings: the Anthropic API key and the brand kit.

Settings live in ~/.config/html2mp4/settings.json (override with HTML2MP4_CONFIG), not in the cache, so clearing the
cache never loses them. The file is written with owner-only permissions because it can hold an API key.
"""
import contextvars, json, os, pathlib, re

CONFIG_DIR = pathlib.Path(os.environ.get("HTML2MP4_CONFIG", pathlib.Path.home() / ".config" / "html2mp4"))
SETTINGS_FILE = CONFIG_DIR / "settings.json"

DESIGN_MODEL = "claude-opus-5-5"     # designs slides from scripts

FONTS = ["Inter", "Geist", "IBM Plex Sans", "Source Sans 3", "Poppins", "DM Sans", "Merriweather", "Lora"]
STYLES = ("dark", "light")

DEFAULT_BRAND = {
    "style": "dark",                 # dark or light slides
    "background": "#0f1222",         # slide background
    "text": "#f4f5fa",               # main text
    "accent": "#7c83ff",             # headings, highlights, progress
    "accent2": "#3dd6c6",            # secondary highlight
    "heading_font": "Inter",
    "body_font": "Inter",
    "footer_text": "",
    "logo_on_dark": "",              # data URI of a light-coloured logo, used on dark slides
    "logo_on_light": "",             # data URI of a dark logo, used on light slides
    "logo": "",                      # older single-logo setting; used when the two above are empty
    # filled by importing a brand kit (brandkit.py); passed to the slide designer
    "palette": [],                   # [{name, hex, group, usage}]
    "rules": [],                     # design rules from the guidelines
    "kit_name": "",
    "reference": "",                 # file name of the module used as a style reference
}
BUNDLED = pathlib.Path(__file__).parent / "defaults" / "thoughtspot"   # the brand a fresh install starts with


def default_brand():
    """The brand a fresh install starts with: the bundled ThoughtSpot kit, or the neutral one if HTML2MP4_BRAND=neutral."""
    if os.environ.get("HTML2MP4_BRAND") == "neutral": return dict(DEFAULT_BRAND)
    try: return {**DEFAULT_BRAND, **json.loads((BUNDLED / "brand.json").read_text())["brand"]}
    except (OSError, ValueError, KeyError): return dict(DEFAULT_BRAND)


def install_default_fonts():
    """Copy the bundled typefaces into the config folder once, so they are available like any imported kit font."""
    src, dst = BUNDLED / "fonts", CONFIG_DIR / "fonts"
    if os.environ.get("HTML2MP4_BRAND") == "neutral" or not (src / "fonts.json").exists() or (dst / "fonts.json").exists(): return
    try:
        dst.mkdir(parents=True, exist_ok=True)
        for f in src.iterdir(): (dst / f.name).write_bytes(f.read_bytes())
    except OSError: pass


KIT_FIELDS = ("palette", "rules", "kit_name", "reference", "logo", "logo_on_dark", "logo_on_light")
LOGO_MAX_BYTES = 512 * 1024


# ---------------------------------------------------------------- layers: yours, the team's, built in
# On a laptop there is one settings file (SETTINGS_FILE) and nothing below changes anything. In the hosted Studio (sign-in on), the
# settings file holds the TEAM's defaults (only admins change them), and each person has their own overrides in their workspace
# (/data/users/<id>/settings.json): what they read is theirs over the team's over the built-in defaults, and what they change goes
# into their own file only. An admin edits the team's defaults by working in the "team" scope. API keys are stored encrypted with
# SECRET_KEY, and a key from the team (or from the server's environment) is never shown to anyone, in any form.

KEY_FIELDS = ("anthropic_api_key", "elevenlabs_api_key", "google_api_key", "groq_api_key", "groq_backup_key")
KEY_LISTS = ("google_fallback_keys",)                                      # lists of keys (empty slots are None)
TEAM_ONLY = ("groq_backup_key", "groq_backup_limit", "google_fallback_keys", "google_fallback_limit")   # spend the team's money: only the team's defaults hold them
_scope = contextvars.ContextVar("html2mp4_settings_scope", default="mine")


def use_scope(scope):
    """'team' while an admin edits the team's defaults; 'mine' otherwise. Returns a token for reset_scope()."""
    return _scope.set("team" if scope == "team" else "mine")


def reset_scope(token): _scope.reset(token)


def scope(): return _scope.get()


def _hosted(): return os.environ.get("HTML2MP4_LOGIN", "").strip().lower() in ("1", "true", "yes", "on")


def _user_file():
    """This person's own settings file, in the hosted Studio; None on a laptop (or for work that belongs to nobody)."""
    from html2mp4 import workspace
    ws = workspace.current()
    return pathlib.Path(ws["root"]) / "settings.json" if ws else None


def _fernet():
    """The cipher for API keys in the hosted Studio, from SECRET_KEY (or a key made once and kept in the config folder)."""
    import base64, hashlib, secrets
    from cryptography.fernet import Fernet
    secret = os.environ.get("SECRET_KEY", "")
    if not secret:
        f = CONFIG_DIR / "secret.key"
        if not f.exists():
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as out: out.write(secrets.token_urlsafe(48))
        secret = f.read_text().strip()
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"html2mp4 settings keys\0" + secret.encode()).digest()))


def _seal(data):
    """Keys encrypted for storage (hosted Studio only; a laptop keeps its file as it always has)."""
    if not _hosted(): return data
    out, f = dict(data), None
    def seal(v):
        nonlocal f; f = f or _fernet()
        return v if not v or str(v).startswith("enc:") else "enc:" + f.encrypt(str(v).encode()).decode()
    for k in KEY_FIELDS:
        if out.get(k): out[k] = seal(out[k])
    for k in KEY_LISTS:
        if isinstance(out.get(k), list): out[k] = [seal(v) if v else None for v in out[k]]
    return out


def _open(data):
    out = dict(data)
    def unseal(v):
        if not (isinstance(v, str) and v.startswith("enc:")): return v
        try: return _fernet().decrypt(v[4:].encode()).decode()
        except Exception: return None                    # noqa: BLE001 — made with another SECRET_KEY: as if not set
    for k in KEY_FIELDS:
        if k in out:
            out[k] = unseal(out[k])
            if out[k] is None: out.pop(k)
    for k in KEY_LISTS:
        if isinstance(out.get(k), list): out[k] = [unseal(v) for v in out[k]]
    return out


def _read(path):
    try: return _open(json.loads(path.read_text()))
    except (FileNotFoundError, ValueError, TypeError): return {}


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(_seal(data), f, indent=1)
    os.replace(tmp, path)


def team_settings(): return _read(SETTINGS_FILE)


def own_settings():
    """This person's own overrides (hosted Studio), {} otherwise."""
    f = _user_file()
    return _read(f) if f else {}


def load():
    team = _read(SETTINGS_FILE)
    mine = own_settings() if scope() != "team" else {}
    data = {**team, **{k: v for k, v in mine.items() if k != "brand" and k not in TEAM_ONLY}}
    if "brand" not in data and "brand" not in mine: install_default_fonts()
    data["brand"] = {**default_brand(), **team.get("brand", {}), **mine.get("brand", {})}
    return data


def save(data):
    """Write settings: on a laptop (or in the team scope) the settings file; in the hosted Studio, only what differs from the team's."""
    f = _user_file()
    if not f or scope() == "team":
        _write(SETTINGS_FILE, data); return
    team = load_team_effective()
    mine = {k: v for k, v in data.items() if k != "brand" and k not in TEAM_ONLY and team.get(k) != v}
    brand = {k: v for k, v in (data.get("brand") or {}).items() if team["brand"].get(k) != v}
    if brand: mine["brand"] = brand
    _write(f, mine)


def load_team_effective():
    team = _read(SETTINGS_FILE)
    team["brand"] = {**default_brand(), **team.get("brand", {})}
    return team


def seal_all():
    """Encrypt any key still stored as plain text (the team's settings and everyone's own), once, at start-up in the hosted Studio."""
    from html2mp4 import workspace
    if not _hosted(): return 0
    n = 0
    for f in [SETTINGS_FILE, *workspace.users_root().glob("*/settings.json")]:
        try: raw = json.loads(f.read_text())
        except (FileNotFoundError, ValueError): continue
        if _seal(raw) != raw: _write(f, _open(raw)); n += 1
    return n


def reset_own_settings(keep_keys=True):
    """Back to the team's defaults: this person's overrides go (their own API keys stay, unless keep_keys is False)."""
    f = _user_file()
    if not f: return
    kept = {k: v for k, v in own_settings().items() if keep_keys and k in KEY_FIELDS}
    if kept: _write(f, kept)
    else: f.unlink(missing_ok=True)


def overridden():
    """The settings this person has changed from the team's defaults (names), in the hosted Studio."""
    mine = own_settings()
    return sorted([k for k in mine if k != "brand"] + (["brand"] if mine.get("brand") else []))


def _key_status(field, envs, head=4):
    """Whether a key is set and where it comes from, for Settings. On a laptop: "settings" or "environment", with a masked key.
    In the hosted Studio: "yours" (masked, it's your own), or "team" (the team's or the server's: nothing of it is shown, except to an
    admin editing the team's defaults)."""
    env = next((os.environ.get(e) for e in envs if os.environ.get(e)), None)
    mask = lambda k: f"{k[:head]}…{k[-4:]}" if len(k) > head + 10 else "set"
    if not _hosted():
        saved = load().get(field)
        key, source = (saved, "settings") if saved else (env, "environment")
        if not key: return {"set": False, "source": None, "masked": None}
        return {"set": True, "source": source, "masked": mask(key)}
    team_key = _read(SETTINGS_FILE).get(field) or env
    if scope() == "team":
        saved = _read(SETTINGS_FILE).get(field)
        if saved: return {"set": True, "source": "settings", "masked": None, "team": True}
        if env: return {"set": True, "source": "environment", "masked": None, "team": True}
        return {"set": False, "source": None, "masked": None, "team": True}
    own = own_settings().get(field)
    if own: return {"set": True, "source": "yours", "masked": f"…{own[-4:]}" if len(own) > 16 else "set", "team_key": bool(team_key)}
    if team_key: return {"set": True, "source": "team", "masked": None, "team_key": True}
    return {"set": False, "source": None, "masked": None, "team_key": False}


# ---------------------------------------------------------------- API key

def api_key():
    """The key to use: one saved in Settings wins over ANTHROPIC_API_KEY. None lets the SDK resolve credentials
    itself (ANTHROPIC_AUTH_TOKEN or an `ant auth login` profile)."""
    return load().get("anthropic_api_key") or os.environ.get("ANTHROPIC_API_KEY") or None


def api_key_status(): return _key_status("anthropic_api_key", ("ANTHROPIC_API_KEY",), head=7)


def set_api_key(key):
    data = load(); data["anthropic_api_key"] = key.strip(); save(data)


def clear_api_key():
    data = load(); data.pop("anthropic_api_key", None); save(data)


# ---------------------------------------------------------------- design quality

DESIGN_EFFORTS = {"balanced": "medium", "thorough": "high"}     # how hard Claude thinks when designing slides


def design_quality(): return load().get("design_quality", "balanced")


def set_design_quality(value):
    if value not in DESIGN_EFFORTS: raise ValueError("design quality must be balanced or thorough")
    data = load(); data["design_quality"] = value; save(data)


def design_effort(): return DESIGN_EFFORTS.get(design_quality(), "medium")


# ---------------------------------------------------------------- motion

MOTIONS = ("lively", "calm")
HOLDS = {"standard": 0.0, "comfortable": 1.5, "relaxed": 3.0}     # extra seconds a finished slide stays up before the next one


def motion(): return load().get("motion", "lively")


BACKGROUNDS = ("living", "still")                               # slow light and specks behind every slide, or the plain background


def background(): return load().get("background") if load().get("background") in BACKGROUNDS else "living"


def set_background(value):
    if value not in BACKGROUNDS: raise ValueError("background must be living or still")
    data = load(); data["background"] = value; save(data)


TRANSITIONS = ("push", "zoom", "fade")                           # how one slide gives way to the next


def transition(): return load().get("transition") if load().get("transition") in TRANSITIONS else "push"


def set_transition(value):
    if value not in TRANSITIONS: raise ValueError("transition must be push, zoom or fade")
    data = load(); data["transition"] = value; save(data)


def hold(): return load().get("hold", "standard") if load().get("hold") in HOLDS else "standard"


def hold_seconds(): return HOLDS[hold()]


def set_hold(value):
    if value not in HOLDS: raise ValueError("hold must be standard, comfortable or relaxed")
    data = load(); data["hold"] = value; save(data)


def set_motion(value):
    if value not in MOTIONS: raise ValueError("motion must be lively or calm")
    data = load(); data["motion"] = value; save(data)


# ---------------------------------------------------------------- glossary

DEFAULT_GLOSSARY = {"pronunciations": {}, "banned": [], "approved": []}


def default_pronunciations():
    if os.environ.get("HTML2MP4_BRAND") == "neutral": return {}
    try: return dict(json.loads((BUNDLED / "brand.json").read_text()).get("pronunciations", {}))
    except (OSError, ValueError): return {}


def glossary():
    """Pronunciations ({written: spoken}), banned terms (the designer must not use them) and approved terms.
    Until the glossary is first saved, pronunciations start from the bundled brand's list."""
    saved = load().get("glossary")
    g = saved or {}
    out = {k: g.get(k, v) for k, v in DEFAULT_GLOSSARY.items()}
    if saved is None: out["pronunciations"] = default_pronunciations()
    return out


def set_glossary(changes):
    g = glossary()
    if "pronunciations" in changes:
        g["pronunciations"] = {str(k).strip(): str(v).strip() for k, v in dict(changes["pronunciations"]).items() if str(k).strip() and str(v).strip()}
    for k in ("banned", "approved"):
        if k in changes: g[k] = [str(x).strip() for x in changes[k] if str(x).strip()]
    data = load(); data["glossary"] = g; save(data)
    return g


# ---------------------------------------------------------------- brand

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def brand():
    return load()["brand"]


def update_brand(changes):
    """Validate and save brand fields; unknown fields are ignored. Returns the full brand."""
    b = brand()
    for k, v in changes.items():
        if k not in DEFAULT_BRAND or k in KIT_FIELDS: continue
        if k in ("background", "text", "accent", "accent2"):
            if not HEX.match(str(v)): raise ValueError(f"{k} must be a colour like #1a2b3c")
        elif k in ("heading_font", "body_font"):
            if v not in available_fonts(): raise ValueError(f"{k} must be one of: {', '.join(available_fonts())}")
        elif k == "style":
            if v not in STYLES: raise ValueError("style must be dark or light")
        elif k == "footer_text":
            v = str(v)[:80]
        b[k] = v
    data = load(); data["brand"] = b; save(data)
    return b


def available_fonts():
    """Fonts installed from a brand kit first, then the built-in Google Fonts choices."""
    try: custom = [f["family"] for f in json.loads((CONFIG_DIR / "fonts" / "fonts.json").read_text())]
    except (FileNotFoundError, ValueError): custom = []
    return custom + [f for f in FONTS if f not in custom]


def set_logo(data_uri, slot="logo_on_dark"):
    data = load(); data["brand"][slot] = data_uri; save(data)


def logo_for(b):
    """The logo for this brand's slide style."""
    return (b.get("logo_on_dark") if b.get("style", "dark") == "dark" else b.get("logo_on_light")) or b.get("logo", "")


def reset_brand():
    f = _user_file()
    if f and scope() != "team":                                   # in the hosted Studio, your brand goes back to the team's
        mine = own_settings(); mine.pop("brand", None); _write(f, mine); return brand()
    data = load(); data["brand"] = default_brand(); save(data)
    if not _user_file() or scope() == "team": (CONFIG_DIR / "reference.html").unlink(missing_ok=True)     # the brand kit's reference is the team's
    return data["brand"]


# ---------------------------------------------------------------- voice

KOKORO_DEFAULT = "af_heart"          # the voice on this computer, used when ElevenLabs isn't set up (or fails)


def elevenlabs_key(): return load().get("elevenlabs_api_key") or None


def elevenlabs_key_status(): return _key_status("elevenlabs_api_key", ("ELEVENLABS_API_KEY",))


def set_elevenlabs_key(key):
    data = load(); data["elevenlabs_api_key"] = key.strip(); save(data)


def clear_elevenlabs_key():
    data = load(); data.pop("elevenlabs_api_key", None); save(data)


def elevenlabs_model():
    from html2mp4 import elevenlabs
    m = load().get("elevenlabs_model")
    return m if m in elevenlabs.MODELS else elevenlabs.DEFAULT_MODEL


def set_elevenlabs_model(model):
    from html2mp4 import elevenlabs
    if model not in elevenlabs.MODELS: raise ValueError(f"model must be one of: {', '.join(elevenlabs.MODELS)}")
    data = load(); data["elevenlabs_model"] = model; save(data)


def chosen_voice():
    """The narrator voice chosen in Settings, or None (then: ElevenLabs' default voice when a key is set, else Kokoro)."""
    return load().get("narrator_voice") or None


def narrator_voice():
    """The voice the narrator speaks with by default. An online voice needs its service's key: without one, the next service that has
    a key, else Kokoro. Groq comes first: its expressive Orpheus voices have the most generous free allowance (100 requests a day,
    against Gemini's 10 and ElevenLabs' monthly credits), so everyday building uses it and the others stay for when they're chosen."""
    from html2mp4 import elevenlabs, googlevoice, groqvoice
    v = chosen_voice()
    keys = {"el:": bool(elevenlabs.key()), "gg:": bool(googlevoice.key()), "gq:": bool(groqvoice.key())}
    if v and (keys.get(v[:3], True)): return v
    for prefix, mod in (("gq:", groqvoice), ("el:", elevenlabs), ("gg:", googlevoice)):
        if keys[prefix]: return f"{prefix}{mod.DEFAULT_VOICE}"
    return KOKORO_DEFAULT


def groq_key(): return load().get("groq_api_key") or None


def groq_key_status(): return _key_status("groq_api_key", ("GROQ_API_KEY",))


def set_groq_key(key):
    data = load(); data["groq_api_key"] = key.strip(); save(data)


def clear_groq_key():
    data = load(); data.pop("groq_api_key", None); save(data)


# A second Groq key, from a paid account: used only when the first has nothing left for now. It has its own monthly limit, as it costs someone money.
BACKUP_LIMIT = 5.0


def groq_backup_key(): return load().get("groq_backup_key") or None


def _shown(key):
    """How much of a key Settings shows: on a laptop the start and end, in the hosted Studio nothing (these are the team's)."""
    return None if not key or _hosted() else f"{key[:4]}…{key[-4:]}"


def groq_backup():
    """What the Settings page shows about it (never the key)."""
    d = load(); key = d.get("groq_backup_key")
    return {"set": bool(key), "masked": _shown(key), "limit": float(d.get("groq_backup_limit", BACKUP_LIMIT))}


def set_groq_backup(key=None, limit=None):
    data = load()
    if key is not None: data["groq_backup_key"] = key.strip()
    if limit is not None: data["groq_backup_limit"] = round(float(limit), 2)
    save(data)


def clear_groq_backup():
    data = load(); data.pop("groq_backup_key", None); save(data)


def set_narrator_voice(voice):
    data = load(); data["narrator_voice"] = voice; save(data)


def google_key(): return load().get("google_api_key") or None


def google_key_status(): return _key_status("google_api_key", ("GEMINI_API_KEY", "GOOGLE_API_KEY"))


def set_google_key(key, models=()):
    """Save the key, and the voice models it can use (the first known one becomes the model, unless one was chosen)."""
    from html2mp4 import googlevoice
    data = load(); data["google_api_key"] = key.strip()
    if models: data["google_models"] = list(models)
    if data.get("google_model") not in (models or googlevoice.MODELS):
        data["google_model"] = next((m for m in googlevoice.MODELS if m in models), (list(models) or [googlevoice.DEFAULT_MODEL])[0])
    save(data)


def clear_google_key():
    data = load()
    for k in ("google_api_key", "google_models"): data.pop(k, None)
    save(data)


# Up to two more Google keys, from projects with billing on: used, in order, when the first has nothing left today. One monthly limit covers both.
GOOGLE_FALLBACKS = 2


def google_fallback_keys():
    """[key or None] for each slot."""
    saved = load().get("google_fallback_keys") or []
    return [(saved[i] if i < len(saved) else None) or None for i in range(GOOGLE_FALLBACKS)]


def google_fallback():
    """What the Settings page shows about them (never the keys)."""
    return {"keys": [{"set": bool(k), "masked": _shown(k)} for k in google_fallback_keys()], "limit": float(load().get("google_fallback_limit", BACKUP_LIMIT))}


def set_google_fallback(slot=None, key=None, limit=None):
    """Save a key in a slot (None clears it), and/or the monthly limit."""
    data = load()
    if slot is not None: keys = google_fallback_keys(); keys[slot] = key.strip() if key else None; data["google_fallback_keys"] = keys
    if limit is not None: data["google_fallback_limit"] = round(float(limit), 2)
    save(data)


def google_models():
    """The Gemini voice models to choose from: the ones the key reported, else the known ones."""
    from html2mp4 import googlevoice
    return load().get("google_models") or list(googlevoice.MODELS)


def google_model():
    from html2mp4 import googlevoice
    m = load().get("google_model")
    return m if m and (m in google_models() or m in googlevoice.MODELS) else googlevoice.DEFAULT_MODEL


def set_google_model(model):
    if model not in google_models(): raise ValueError(f"model must be one of: {', '.join(google_models())}")
    data = load(); data["google_model"] = model; save(data)


# ---------------------------------------------------------------- writing tone

TONES = {   # id -> (name, one line for the picker, how to write it)
    "professional": ("Professional", "Clear, polished and confident",
                     "Clear, polished and confident. Plain business English, no slang, no jokes; calm authority and precise wording."),
    "friendly":     ("Friendly", "Warm, plain and encouraging",
                     "Warm, plain and encouraging, like a helpful colleague. Contractions, \"you\" and \"we\", the odd light touch of humour."),
    "chill":        ("Chill startup", "Relaxed and conversational, informal with crisp facts",
                     "Relaxed and conversational, like a smart teammate explaining over coffee: contractions, casual phrasing (\"here's the thing\", "
                     "\"honestly\"), a quick joke or playful aside now and then, mixed with crisp, accurate facts. Informal but never sloppy; no "
                     "corporate jargon (\"leverage\", \"synergy\", \"best-in-class\")."),
    "witty":        ("Witty", "Clever and playful, jokes that stay on topic",
                     "Clever and playful: wordplay and surprising analogies drawn from the topic itself, a light punchline on some slides, "
                     "while every point lands clearly. The humour serves the lesson; one joke at a time, never a detour."),
    "sassy":        ("Sassy", "Bold and cheeky, with attitude",
                     "Bold, cheeky and confident, with a bit of attitude about the topic: short punchy lines, a playful eye-roll at the old way "
                     "of doing things or at the problem (never at the viewer, a person, a group or a competitor by name), and a confident wink at "
                     "the end. The attitude is in how the point is made, never a side trip away from it."),
    "inspiring":    ("Inspiring", "Upbeat and motivating, big picture",
                     "Upbeat and motivating: energy, momentum and the bigger picture, with vivid, active verbs and a rallying close."),
}
DEFAULT_TONE = "chill"
HOUSE_STYLE_MAX = 600


def writing_tone(): return load().get("writing_tone") if load().get("writing_tone") in TONES else DEFAULT_TONE


def set_writing_tone(value):
    if value not in TONES: raise ValueError(f"tone must be one of: {', '.join(TONES)}")
    data = load(); data["writing_tone"] = value; save(data)


def house_style(): return (load().get("house_style") or "")[:HOUSE_STYLE_MAX]


def set_house_style(text):
    data = load(); data["house_style"] = " ".join(str(text or "").split())[:HOUSE_STYLE_MAX] if str(text or "").strip() else ""
    if not data["house_style"]: data.pop("house_style")
    save(data)


def tone_text(tone=None):
    """How the words should sound, for the assistant and the slide designer: the tone's guidance, the house style, and the limits every
    tone keeps."""
    t = tone if tone in TONES else writing_tone()
    name, _, how = TONES[t]
    out = f"Writing tone: {name}. {how}"
    if house_style(): out += f"\nHouse style from the team (follow it): {house_style()}"
    out += ("\nStay on the topic, whatever the tone: every line teaches or moves the point forward, and the fun comes from the subject "
            "itself (a sharp comparison, a playful aside about the problem), not from tangents. At most one joke or aside per slide, and "
            "never at the cost of the point; fun and engaging, but the viewer always knows what they just learned.")
    out += ("\nEvery tone keeps the facts exactly right, stays kind and inclusive, and is written for the ear (no emoji, no hashtags, "
            "no text-speak). Humour never touches people's pay, jobs, health, identity or anything sensitive, and a serious subject "
            "(safety, compliance, a loss) is handled straight whatever the tone.")
    return out
