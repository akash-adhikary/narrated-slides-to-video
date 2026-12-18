"""The Characters rows of the Create page, in a real browser."""
import socket, threading, time
import pytest
import uvicorn
from playwright.sync_api import sync_playwright
from html2mp4 import __version__, compose, config, projects, script, studio

S = "Title: T\nVoice: Spotter = Puppy\nSay: Hi.\nSpotter say: Hey you!\n\n## One\nSay: Bye.\n"


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path / "config"); monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "config" / "settings.json")
    monkeypatch.setattr(projects, "MODULES", tmp_path / "modules"); monkeypatch.setattr(studio, "UPLOADS", tmp_path / "uploads")
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(studio.app, host="127.0.0.1", port=port, log_level="error"))
    t = threading.Thread(target=server.run, daemon=True); t.start()
    while not server.started: time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True; t.join(5)


def test_the_create_page_says_when_a_character_is_made_on_this_computer_beside_an_online_narrator(app, tmp_path):
    config.set_groq_key("gsk_" + "x" * 40)                                              # the narrator is Groq's Hannah by default (nothing is asked of Groq)
    f = tmp_path / "m.html"; f.write_text(compose.basic_module(script.parse(S), config.brand()), encoding="utf-8")
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1100, "height": 900})
        pg.add_init_script(f"localStorage.setItem('h2m-seen-version', '{__version__}')")
        pg.goto(app + "/#create"); pg.set_input_files("#fileInput", str(f)); pg.wait_for_selector(".cast-row")
        assert pg.evaluate("state.voice") == "gq:hannah" and "made on this computer" in pg.inner_text(".cast-mixed").lower()
        pg.evaluate("select('voice', 'af_heart', true)"); pg.wait_for_function("!document.querySelector('.cast-mixed')")      # a narrator on this computer: nothing to say
        pg.evaluate("select('voice', 'gq:hannah', true)"); pg.wait_for_selector(".cast-mixed")
        pg.select_option(".cast-voice", "gq:troy"); pg.wait_for_function("!document.querySelector('.cast-mixed')")           # Spotter moved to the narrator's service
        b.close()
