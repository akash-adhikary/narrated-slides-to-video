import os

# Tests assume the plain neutral brand unless a test opts in to the bundled ThoughtSpot default.
os.environ.setdefault("HTML2MP4_BRAND", "neutral")

import pytest


@pytest.fixture(autouse=True)
def _own_media_library(tmp_path, monkeypatch):
    """Every test gets an empty media library of its own: tests never read or write the real one."""
    from html2mp4 import media
    monkeypatch.setattr(media, "MEDIA", tmp_path / "media-library")


HIDDEN = ("elevenlabs_api_key", "google_api_key", "groq_api_key", "narrator_voice")


@pytest.fixture(autouse=True)
def _no_real_voice_keys(monkeypatch):
    """Tests never use the voice-service keys saved on this computer (no calls to ElevenLabs, Google or Groq, no credits spent):
    reading the real settings file leaves them out. A test with a settings file of its own is not affected."""
    from html2mp4 import config
    real, load = config.SETTINGS_FILE, config.load
    def without_keys():
        data = load()
        if config.SETTINGS_FILE == real:
            for k in HIDDEN: data.pop(k, None)
        return data
    monkeypatch.setattr(config, "load", without_keys)
    save = config.save
    def keeping_keys(data):                       # a test that saves to the real file must not drop the keys hidden from it
        if config.SETTINGS_FILE == real:
            import json
            try: kept = {k: v for k, v in json.loads(real.read_text()).items() if k in HIDDEN}
            except (OSError, ValueError): kept = {}
            data = {**data, **kept}
        save(data)
    monkeypatch.setattr(config, "save", keeping_keys)
    for k in ("ELEVENLABS_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "GROQ_API_KEY", "ANTHROPIC_API_KEY", "SECRET_KEY"): monkeypatch.delenv(k, raising=False)


@pytest.fixture(autouse=True)
def _own_usage_counts(monkeypatch, tmp_path):
    """Tests never add to this computer's Settings > Usage counts (fake Claude or Google calls would)."""
    from html2mp4 import config, usage
    real = config.CONFIG_DIR
    monkeypatch.setattr(usage, "_file", lambda: (config.CONFIG_DIR if config.CONFIG_DIR != real else tmp_path / "usage-cfg") / "usage.json")
