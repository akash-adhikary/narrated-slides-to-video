"""Settings > Usage: what each AI service has left, as each one can tell (or as the Studio counts it)."""
import time

import pytest

from html2mp4 import config, elevenlabs, googlevoice, groqvoice, usage


@pytest.fixture(autouse=True)
def own_config(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path / "cfg")
    monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "cfg" / "settings.json")
    monkeypatch.setattr(groqvoice, "key", lambda: "gsk_x"); monkeypatch.setattr(googlevoice, "key", lambda: "AIza_x")
    monkeypatch.setattr(elevenlabs, "key", lambda: "el_x")
    monkeypatch.setattr(elevenlabs, "account", lambda: {"ok": True, "used": 1000, "limit": 40000, "tier": "starter", "resets_at": time.time() + 86400 * 20})


def row(name): return next(r for r in usage.summary() if r["service"].startswith(name))


def test_groq_reports_what_is_left_and_it_comes_back_through_the_day(monkeypatch):
    assert usage.duration("14m24s") == 864 and usage.duration("1h2m3.5s") == 3723.5 and usage.duration("150ms") == 0.15
    assert row("Groq")["headline"] == "Shown after the next use"
    usage.note_groq({"x-ratelimit-limit-requests": "100", "x-ratelimit-remaining-requests": "40", "x-ratelimit-reset-requests": "14m24s",
                     "x-ratelimit-limit-tokens": "1200"})
    r = row("Groq")
    assert r["left"] == 40 and r["limit"] == 100 and "40 of 100 requests left today" in r["headline"] and "every 14 min" in r["detail"]
    later = time.time() + 864 * 3 + 5
    monkeypatch.setattr(usage.time, "time", lambda: later)
    assert row("Groq")["left"] == 43                                                   # three came back since


def test_google_is_counted_per_pacific_day_and_a_used_up_day_says_so():
    for _ in range(3): usage.count_google()
    r = row("Google")
    assert r["left"] == 7 and "3 requests made by the Studio today" in r["detail"] and "midnight Pacific" in r["detail"]
    assert r["resets_at"] > time.time()
    usage.used_up("google")
    assert row("Google")["left"] == 0 and "used up" in row("Google")["headline"]


def test_elevenlabs_and_claude():
    r = row("ElevenLabs")
    assert r["left"] == 39000 and "39,000 of 40,000 characters left" in r["headline"] and "Resets" in r["detail"]
    usage.spend(0.25); usage.spend(0.1)
    c = row("Claude")
    assert "$0.35 today" in c["headline"] and "$0.35 this month" in c["headline"] and "2 calls today" in c["detail"]


def test_the_services_report_into_it(monkeypatch):
    import inspect
    from html2mp4 import ai
    assert "usage.note_groq(r.headers)" in inspect.getsource(groqvoice._request)
    assert "usage.count_google()" in inspect.getsource(googlevoice._request) and 'usage.used_up("google")' in inspect.getsource(googlevoice._request)
    assert "usage.spend(cost(msg.usage))" in inspect.getsource(ai.structured)
