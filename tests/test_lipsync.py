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

