"""What each AI service has used and has left, for Settings > Usage.

Each service tells us different things, so each is shown in its own terms:
- Groq sends its limits with every answer (requests left, and when the next one comes back): the last ones seen are kept.
- ElevenLabs has an account endpoint: characters used this month, the month's limit and when it resets (asked live).
- Google (Gemini) has no way to ask, so the Studio counts its own requests per Pacific day (when Google's free quota resets) and
  remembers when Google said the day's allowance was used up.
- Claude (Anthropic) has no balance for a normal key: the Studio adds up what its own calls cost (from each call's token counts).
Kept in usage.json beside the settings; nothing here is ever sent anywhere."""
import datetime as dt, json, re, threading, time

LOCK = threading.Lock()
GOOGLE_FREE_PER_DAY = 10                      # Gemini TTS free tier, per model (Google can change it; shown as "about")


def _file():
    from html2mp4 import config
    return config.CONFIG_DIR / "usage.json"


def _load():
    try: return json.loads(_file().read_text())
    except (FileNotFoundError, ValueError): return {}


def _save(d):
    f = _file(); f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(d, indent=1))


def pacific_day(t=None):
    """Google's day (its free quota resets at midnight Pacific time), as 'YYYY-MM-DD'."""
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.fromtimestamp(t or time.time(), ZoneInfo("America/Los_Angeles")).date().isoformat()
    except Exception: return dt.datetime.utcfromtimestamp((t or time.time()) - 8 * 3600).date().isoformat()  # noqa: BLE001


def next_pacific_midnight(t=None):
    """Unix time of the next midnight in Pacific time."""
    from zoneinfo import ZoneInfo
    now = dt.datetime.fromtimestamp(t or time.time(), ZoneInfo("America/Los_Angeles"))
    return (now.replace(hour=0, minute=0, second=0, microsecond=0) + dt.timedelta(days=1)).timestamp()


def duration(text):
    """Groq's '14m24s' / '1h2m3.5s' / '150ms' -> seconds."""
    if not text: return None
    t = str(text).strip()
    if re.fullmatch(r"[\d.]+ms", t): return float(t[:-2]) / 1000
    total, found = 0.0, False
    for n, unit in re.findall(r"([\d.]+)(h|m(?!s)|s)", t):
        total += float(n) * {"h": 3600, "m": 60, "s": 1}[unit]; found = True
    return total if found else None


GROQ_PER_LETTER = 22 / 1e6                    # Orpheus on a paid Groq account: US$ per character


# Gemini voices with billing on: US$ per million tokens (text in, sound out). Google doubles the 3.8 prices on 1 January 2027.
GEMINI_PRICES = {"gemini-3.8-flash-tts": (0.5, 9.0), "gemini-3.8-flash-lite-tts": (0.5, 6.0), "gemini-2.5-flash-preview-tts": (0.5, 10.0), "gemini-2.5-pro-preview-tts": (1.0, 20.0)}


def gemini_cost(model, tokens_in, tokens_out):
    a, b = GEMINI_PRICES.get(model, (1.0, 20.0)); k = 2 if model.startswith("gemini-3.8") and dt.date.today() >= dt.date(2027, 1, 1) else 1
    return (tokens_in * a + tokens_out * b) * k / 1e6


def google_fallback_spent():
    b = _load().get("google_fallback", {}); return b.get("spent", 0.0) if b.get("month") == dt.date.today().strftime("%Y-%m") else 0.0


def count_google_fallback(dollars):
    """Narration voiced with a fallback Google key."""
    with LOCK:
        d = _load(); b = d.setdefault("google_fallback", {}); month = dt.date.today().strftime("%Y-%m")
        if b.get("month") != month: b.update(month=month, spent=0.0, requests=0)
        b["spent"] = round(b.get("spent", 0) + dollars, 6); b["requests"] = b.get("requests", 0) + 1; b["at"] = time.time(); _save(d)


def backup_spent():
    """What the backup Groq key has cost this month, as the Studio reckons it."""
    b = _load().get("groq_backup", {}); return b.get("spent", 0.0) if b.get("month") == dt.date.today().strftime("%Y-%m") else 0.0


def count_backup(letters):
    """Narration voiced with the backup Groq key."""
    with LOCK:
        d = _load(); b = d.setdefault("groq_backup", {}); month = dt.date.today().strftime("%Y-%m")
        if b.get("month") != month: b.update(month=month, spent=0.0, requests=0)
        b["spent"] = round(b.get("spent", 0) + letters * GROQ_PER_LETTER, 6); b["requests"] = b.get("requests", 0) + 1; b["at"] = time.time(); _save(d)


def note_groq(headers):
    """The limits Groq sent with an answer."""
    h = {k.lower(): v for k, v in dict(headers or {}).items()}
    if "x-ratelimit-limit-requests" not in h: return
    snap = {"at": time.time(), "limit": int(float(h.get("x-ratelimit-limit-requests", 0))),
            "left": int(float(h.get("x-ratelimit-remaining-requests", 0))), "next_in": duration(h.get("x-ratelimit-reset-requests")),
            "tokens_per_minute": int(float(h.get("x-ratelimit-limit-tokens", 0) or 0))}
    with LOCK: d = _load(); d["groq"] = {**d.get("groq", {}), **snap}; _save(d)


def count_google():
    """One request to Gemini's voice."""
    with LOCK:
        d = _load(); g = d.setdefault("google", {}); day = pacific_day()
        if g.get("day") != day: g.update(day=day, requests=0, used_up_at=None)
        g["requests"] = g.get("requests", 0) + 1; _save(d)


def used_up(service):
    """A service said today's allowance is used up."""
    with LOCK:
        d = _load(); s = d.setdefault(service, {}); s["used_up_at"] = time.time()
        if service == "google": s["day"] = pacific_day()
        _save(d)


def spend(dollars):
    """What one Claude call cost, added to today's and this month's totals (local time)."""
    if not dollars: return
    with LOCK:
        d = _load(); c = d.setdefault("claude", {}); today, month = dt.date.today().isoformat(), dt.date.today().strftime("%Y-%m")
        if c.get("day") != today: c.update(day=today, today=0.0, calls_today=0)
        if c.get("month") != month: c.update(month=month, this_month=0.0)
        c["today"] = round(c.get("today", 0) + dollars, 4); c["this_month"] = round(c.get("this_month", 0) + dollars, 4)
        c["calls_today"] = c.get("calls_today", 0) + 1; _save(d)


def summary():
    """Each service as the Settings page shows it: [{service, set, headline, detail, left, limit, resets_at, note}]."""
    from html2mp4 import config, elevenlabs, googlevoice, groqvoice
    d, now, out = _load(), time.time(), []

    q = d.get("groq", {})
    row = {"service": "Groq", "set": bool(groqvoice.key()), "left": None, "limit": None, "resets_at": None}
    if q.get("limit"):
        back = max(0, int(round((q["next_in"] or 0) - (now - q["at"])))) if q.get("next_in") is not None else None
        per = (24 * 3600 / q["limit"]) if q["limit"] else None
        left = min(q["limit"], q["left"] + (int((now - q["at"]) // per) if per else 0))   # requests come back one by one through the day
        row.update(left=left, limit=q["limit"], headline=f"{left} of {q['limit']} requests left today",
                   detail=(f"One more comes back about every {round(per / 60)} min" if per else "") + (f" (next in {back // 60} min)" if back and left < q["limit"] else "") + ".",
                   note="About one request per sentence (a long one takes two). Last checked " + _ago(now - q["at"]) + ".")
    else:
        row.update(headline="Shown after the next use", detail="Groq reports what's left with every answer.", note="")
    if q.get("used_up_at") and now - q["used_up_at"] < 3600: row["note"] = "Groq said today's allowance was used up " + _ago(now - q["used_up_at"]) + ". " + row["note"]
    out.append(row)

    b = config.groq_backup()
    if b["set"]:
        spent, u = backup_spent(), d.get("groq_backup", {}); fresh = u.get("month") == dt.date.today().strftime("%Y-%m")
        out.append({"service": "Groq (backup key)", "set": True, "left": None, "limit": None, "resets_at": None, "headline": f"About ${spent:.2f} of ${b['limit']:.2f} used this month",
                    "detail": f"{u.get('requests', 0) if fresh else 0} requests, only when the first key had nothing left." + (f" Last used {_ago(now - u['at'])}." if fresh and u.get("at") else ""),
                    "note": "The Studio's own reckoning, at Groq's paid price ($22 per million characters). The account's owner sees the real bill at console.groq.com."})

    row = {"service": "ElevenLabs", "set": bool(elevenlabs.key()), "left": None, "limit": None, "resets_at": None}
    if row["set"]:
        try:
            a = elevenlabs.account()
            if a.get("limit"):
                left = max(0, a["limit"] - (a["used"] or 0))
                row.update(left=left, limit=a["limit"], resets_at=a.get("resets_at"), headline=f"{left:,} of {a['limit']:,} characters left this month",
                           detail=(f"Resets {_when(a['resets_at'])}." if a.get("resets_at") else ""),
                           note=f"About {left // 900} minutes of narration left." + (f" Plan: {a['tier']}." if a.get("tier") else ""))
            else: row.update(headline="Your key can't read its usage", detail="Give the key the 'User: read' permission in ElevenLabs to see it here.", note="")
        except Exception as e: row.update(headline="Couldn't check right now", detail=str(e)[:160], note="")  # noqa: BLE001
    else: row.update(headline="No key saved", detail="", note="")
    out.append(row)

    g = d.get("google", {}); today = pacific_day(); used = g.get("requests", 0) if g.get("day") == today else 0
    gone = g.get("used_up_at") and g.get("day") == today
    row = {"service": "Google (Gemini)", "set": bool(googlevoice.key()), "limit": GOOGLE_FREE_PER_DAY, "resets_at": next_pacific_midnight(),
           "left": 0 if gone else max(0, GOOGLE_FREE_PER_DAY - used)}
    row.update(headline=("Today's free allowance is used up" if gone else f"About {row['left']} of {GOOGLE_FREE_PER_DAY} requests left today"),
               detail=f"{used} request{'s' if used != 1 else ''} made by the Studio today. Resets {_when(row['resets_at'])} (midnight Pacific time).",
               note="Google doesn't report what's left, so this is the Studio's own count (one request reads about a minute and a half of narration). Its free limit can differ by model.")
    out.append(row)

    f = config.google_fallback()
    if any(k["set"] for k in f["keys"]):
        u = d.get("google_fallback", {}); fresh = u.get("month") == dt.date.today().strftime("%Y-%m")
        out.append({"service": "Google (fallback keys)", "set": True, "left": None, "limit": None, "resets_at": None, "headline": f"About ${google_fallback_spent():.2f} of ${f['limit']:.2f} used this month",
                    "detail": f"{u.get('requests', 0) if fresh else 0} requests, only when the first key had nothing left." + (f" Last used {_ago(now - u['at'])}." if fresh and u.get("at") else ""),
                    "note": "The Studio's own reckoning, at Google's paid prices. The real bill is in each project's Google Cloud billing."})

    c = d.get("claude", {}); t = dt.date.today()
    spent_today = c.get("today", 0) if c.get("day") == t.isoformat() else 0
    spent_month = c.get("this_month", 0) if c.get("month") == t.strftime("%Y-%m") else 0
    out.append({"service": "Claude (Anthropic)", "set": bool(config.api_key_status()["set"]), "left": None, "limit": None, "resets_at": None,
                "headline": f"${spent_today:.2f} today · ${spent_month:.2f} this month",
                "detail": f"{c.get('calls_today', 0) if c.get('day') == t.isoformat() else 0} calls today, by this Studio.",
                "note": "Anthropic doesn't show a key's balance to apps: see your credit balance and limits at console.anthropic.com (Settings > Billing)."})
    return out


def _ago(s):
    s = int(s)
    return "just now" if s < 60 else f"{s // 60} min ago" if s < 3600 else f"{s // 3600} h ago" if s < 86400 else f"{s // 86400} days ago"


def _when(t):
    """A reset time in the person's own time: 'today at 13:30', 'tomorrow at 01:30', or a date."""
    if not t: return ""
    at = dt.datetime.fromtimestamp(t); today = dt.date.today()
    day = "today" if at.date() == today else "tomorrow" if at.date() == today + dt.timedelta(days=1) else at.strftime("on %-d %B")
    return f"{day} at {at.strftime('%H:%M')}"
