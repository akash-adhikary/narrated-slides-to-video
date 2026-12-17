import numpy as np
from html2mp4 import cli, media


def _speech(sr=24000):
    """Two bursts of 'speech' (a tone) with a quiet gap between them."""
    t = np.arange(int(sr * 0.5)) / sr
    burst = (np.sin(2 * np.pi * 180 * t) * np.hanning(len(t))).astype(np.float32)
    return np.concatenate([burst, np.zeros(int(sr * 0.4), np.float32), burst * 0.6])


def test_the_mouth_follows_the_voice_and_shuts_in_pauses():
    lv = cli.mouth_levels(_speech())
    fps = cli.FPS
    assert max(lv) <= 1.0 and min(lv) >= 0.0
    assert max(lv[: int(0.5 * fps)]) > 0.7                                   # open while the first burst is said
    gap = lv[int(0.62 * fps): int(0.84 * fps)]
    assert max(gap) < 0.15                                                    # shut in the pause (not still going round a loop)
    assert max(lv[int(0.95 * fps):]) > 0.4                                    # opens again for the next burst


def test_a_silent_sentence_keeps_the_mouth_shut():
    assert set(cli.mouth_levels(np.zeros(24000, np.float32))) == {0.0}


def test_each_talking_sprite_says_how_open_its_jaw_is_in_every_frame():
    t = media.jaw_table("character", 32)
    assert len(t) == 32 and min(t) == 0 and abs(max(t) - 1) < 1e-9
    assert media.jaw_table("talk", 10)[:4] == [0, .4, .75, 1] and len(media.jaw_table("talk", 10)) == 10
    assert media.jaw_table("loop", 8) == []


def test_a_talking_character_keeps_its_head_in_one_pose():
    from PIL import Image, ImageDraw
    from html2mp4 import media
    def frame(w):                                   # a head w pixels wide, on a body
        im = Image.new("RGBA", (200, 200), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        d.ellipse((100 - w // 2, 10, 100 + w // 2, 70), fill=(255, 255, 255, 255)); d.rectangle((80, 70, 120, 190), fill=(255, 255, 255, 255)); return im
    widths = [90, 80, 70, 60, 61, 62, 80, 90]       # the head swings away and back
    assert media.steady_frames([frame(w) for w in widths]) == {3, 4, 5}
    assert media.steady_frames([frame(60)] * 2) == {0, 1}   # too few to choose from: keep all


def test_a_mouth_position_lasts_three_frames_so_the_tail_does_not_twitch():
    mouth = [(1.0, [0.0, 0.2, 0.9, 0.1, 0.1, 0.0, 0.5])]
    got = [cli.mouth_at(mouth, 1.0 + k / cli.FPS) for k in range(7)]
    assert [g[0] for g in got] == [0.9] * 3 + [0.1] * 3 + [0.5] and [g[1] for g in got] == [1.0] * 3 + [1.1] * 3 + [1.2]
    assert cli.mouth_at(mouth, 0.9) == (None, None) and cli.mouth_at(mouth, 2.0) == (None, None)



def test_a_mouth_that_was_not_measured_is_not_guessed():
    """A clip's frames come in the clip's own order: a made-up jaw table opened the mouth when the voice was quiet."""
    assert media.jaw_table("character", 18) == []


def test_a_page_is_measured_from_its_own_pictures(tmp_path, monkeypatch):
    """A module made on another computer carries its own Spotter: this library's frame numbers don't fit it."""
    import base64, io
    from PIL import Image
    monkeypatch.setattr(cli, "CACHE", tmp_path); monkeypatch.setattr(media, "get", lambda i: None); seen = []
    b = io.BytesIO(); Image.new("RGBA", (180, 20), (9, 9, 9, 255)).save(b, "PNG"); uri = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
    page = (f'<style>.h2m-pic-spotter{{background-image:url({uri})}}</style><span class="h2m-sprite h2m-char h2m-pic-spotter" data-speaker="Spotter" '
            'data-jaw="0.00,0.97" style="animation-timing-function:steps(18,jump-none);"></span>')
    monkeypatch.setattr(media, "measure_row", lambda row, call=None: seen.append(len(row)) or ([0.0, 0.5, 1.0] * 6, 0.01))
    assert media.page_jaws(page)["spotter"] == {"jaw": [], "free": False, "speaker": "Spotter"} and "data-jaw" not in media.refresh_jaws(page)     # the guess is dropped
    assert media.page_jaws(page, measure=True)["spotter"]["free"] and seen == [18]
    media.page_jaws(page, measure=True); assert seen == [18]                                                                  # once per picture
    assert 'data-jaw="0.00,0.50,1.00' in media.refresh_jaws(page) and "data-jawfree>" in media.refresh_jaws(page)
