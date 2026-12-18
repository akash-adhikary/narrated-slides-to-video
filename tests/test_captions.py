"""Captions: a caption is a thought that stays long enough to read, starts on its words, breaks where it reads well, and says who speaks."""
import random
import numpy as np
import pytest
from html2mp4 import cli, compose

SR = cli.TTS_SR


def voice(seconds, *quiet):
    """A clip of steady sound with silence at each (from, to) in `quiet`."""
    a = (np.random.RandomState(1).rand(int(seconds * SR)).astype("float32") - 0.5) * 0.2
    for s, e in quiet: a[int(s * SR):int(e * SR)] = 0
    return a


def texts(cues): return [x for _, _, x in cues]


def test_a_caption_stays_up_at_least_a_second_and_a_little_after_its_last_word():
    c = cli.caption_cues([(2.0, voice(0.46), "Hey you!", ""), (6.0, voice(2.0), "And now something else entirely.", "")])
    assert c[0] == (2.0, 3.0, "Hey you!")                                      # 0.46 s of sound, a second on screen
    assert c[1][1] == pytest.approx(8.0 + cli.LINGER)


def test_a_caption_too_quick_to_read_is_shown_with_its_neighbour():
    # video B, Spotter's first line as the tool cut it: 0.46 s, 1.04 s and 0.63 s pieces
    clips = [(2.451, voice(0.46), "Hey you!", "Spotter"), (3.361, voice(1.035), "Interview on the calendar?", "Spotter"), (4.776, voice(0.632), "Thought so.", "Spotter")]
    c = cli.caption_cues(clips)
    assert texts(c) == ["Hey you! Interview on the calendar?", "Thought so."] and c[0][:2] == (2.451, 4.776)
    assert all(e - s >= cli.MIN_CUE and len(x) / (e - s) <= cli.MAX_CPS for s, e, x in c)
    fast = [(0.0, voice(0.865), "Most people talk too much;", ""), (1.165, voice(0.816), "listen more.", "")]            # 30 letters a second by itself
    assert texts(cli.caption_cues(fast)) == ["Most people talk too much; listen more."]
    apart = [(0.0, voice(0.46), "Ready?", ""), (2.46, voice(0.8), "Here we go.", "")]                                  # a written two-second pause: never joined across it
    assert texts(cli.caption_cues(apart)) == ["Ready?", "Here we go."]


def test_a_label_stays_with_what_it_introduces():
    # video B: "Step one:" was a caption of its own, and the two steps shared the next one
    a = voice(4.6, (0.83, 1.57), (2.23, 2.60))
    c = cli.caption_cues([(6.758, voice(0.85), "Step one:", ""), (7.788, a, "know the role. Step two: ask everyone the same questions.", "")])
    assert texts(c) == ["Step one: know the role.", "Step two: ask everyone the same questions."]
    assert c[1][0] == pytest.approx(7.788 + 1.57, abs=0.03) and c[0][1] == c[1][0]                # the second step appears as "Step two" is said


def test_a_caption_starts_on_its_words_not_on_its_share_of_the_letters():
    # video A: "ThoughtSpot deepened..." was on screen 3.9 s before it was said. "2026" is four letters and a second of speech.
    text = "Most recently, in November 2026, ThoughtSpot deepened its integration with Claude to take agentic analytics further for enterprises."
    a = voice(10.36, (3.41, 3.89)); words = [["most", 0.03], ["recently", 0.19], ["in", 0.91], ["november", 0.99], ["2026", 1.39], ["thought", 3.79], ["spot", 4.11], ["deepened", 4.47],
        ["its", 4.83], ["integration", 5.07], ["with", 5.71], ["claude", 5.95], ["to", 6.39], ["take", 6.51], ["agentic", 6.91], ["analytics", 7.59], ["further", 8.15], ["for", 8.59], ["enterprises", 8.87]]
    c = cli.caption_cues([(11.143, a, text, "")], [words])
    assert texts(c) == ["Most recently, in November 2026,", "ThoughtSpot deepened\nits integration with Claude", "to take agentic analytics\nfurther for enterprises."]
    assert c[1][0] == pytest.approx(11.143 + 3.89, abs=0.03) and c[2][0] == pytest.approx(11.143 + 6.39, abs=0.01)
    plain = cli.caption_cues([(11.143, a, text, "")])                              # no word times: still whole, in order, two lines at most
    assert " ".join(texts(plain)).replace("\n", " ") == text and all(len(l) <= cli.LINE for x in texts(plain) for l in x.split("\n"))


def test_a_line_never_ends_on_a_small_word_or_starts_with_a_dash():
    two = lambda t: (lambda w, k: (" ".join(w[:k]), " ".join(w[k:])))(t.split(), cli.best_break(t.split()))
    assert two("ThoughtSpot deepened its integration with Claude") == ("ThoughtSpot deepened", "its integration with Claude")
    assert two("Teams at Canva and Atlassian use our product every day.") == ("Teams at Canva and Atlassian", "use our product every day.")
    assert two("know the role. Step two: ask everyone the same questions.")[0] == "know the role. Step two:"      # after punctuation, not after "ask"
    c = cli.caption_cues([(0.0, voice(4.1, (1.0, 1.7), (2.45, 3.2)), "Here's the thing: it gets easier — every single time.", "")])
    assert texts(c) == ["Here's the thing: it gets easier —", "every single time."]
    assert cli.best_break(["Supercalifragilisticexpialidocious-and-then-some-more-letters"]) == 0                  # one word too long for a line: left whole


def test_captions_say_who_speaks_when_a_character_takes_over():
    clips = [(0.6, voice(1.3), "Hi, and welcome!", ""), (2.45, voice(1.5), "Hello there, I am the dog.", "Spotter"), (4.4, voice(1.5), "I find the answers fast.", "Spotter"),
             (6.4, voice(1.5), "Thank you, Spotter.", "")]
    assert texts(cli.caption_cues(clips)) == ["Hi, and welcome!", "Spotter: Hello there, I am the dog.", "I find the answers fast.", "Thank you, Spotter."]
    assert not any("Spotter:" in x for x in texts(cli.caption_cues(clips, names=False)))
    alone = [(t, a, x, "Stella") for t, a, x, _ in clips]                          # one voice for the whole video (a presenter): no names
    assert not any(x.startswith("Stella:") for x in texts(cli.caption_cues(alone)))
    assert texts(cli.burned_cues(clips)) == texts(cli.caption_cues(clips))         # printed into the picture: the same captions


def test_nothing_said_is_lost_and_no_two_captions_overlap():
    rnd = random.Random(7); W = "a the of to with Claude ThoughtSpot analytics every single time, question? Wow! done. list: first; second — well e.g. 3:30 Dr. enterprises I it".split()
    for _ in range(150):
        clips, words, t = [], [], 0.6
        for _ in range(rnd.randint(1, 5)):
            text = " ".join(rnd.choice(W) for _ in range(rnd.randint(1, 28))); dur = max(0.2, len(text) * rnd.uniform(0.03, 0.09))
            a = voice(dur, *[(s, s + rnd.uniform(0.05, 0.8)) for s in [rnd.uniform(0, dur) for _ in range(rnd.randint(0, 3))]])
            ws = [cli._norm_word(w) for w in text.split() if cli._norm_word(w)]
            words.append(list(zip(ws, sorted(rnd.uniform(0, dur) for _ in ws))) if rnd.random() < 0.6 else None)
            clips.append((t, a, text, rnd.choice(["", "", "Spotter"]))); t += dur + rnd.choice([0.18, 0.45, 0.85, 1.6])
        c = cli.caption_cues(clips, words)
        assert " ".join(x.replace("\n", " ") for x in texts(c)).replace("Spotter: ", "") == " ".join(x[2] for x in clips)
        assert all(s < e for s, e, _ in c) and all(c[i][1] <= c[i + 1][0] for i in range(len(c) - 1))
        assert all(len(x.split("\n")) <= 2 and all(len(l) <= cli.LINE or " " not in l for l in x.split("\n")) for x in texts(c))


def test_every_clip_of_the_timeline_gets_its_own_word_times():
    sc = [{"id": "s1", "chunks": ["Ready? Here we go.", "Done."]}]; one = voice(2.0); said = [[[("ready", 0.0), ("here", 1.0), ("we", 1.3), ("go", 1.6)], [("done", 0.1)]]]
    cuts = {(0, 0): [(0.8, 0.45, 1)]}
    _, clips, _ = cli.build_timeline(sc, [[one, one]], [{}], cuts=cuts); w = cli.piece_words(sc, said, cuts)
    assert len(w) == len(clips) == 3 and w[0] == [("ready", 0.0)] and w[1] == [("here", 0.2), ("we", 0.5), ("go", 0.8)] and w[2] == [("done", 0.1)]
    assert cli.piece_words(sc, None) == [[], []]                                   # no word times saved: the captions fall back on letters


def test_a_shortened_pause_keeps_its_clip_and_moves_the_words_after_it_earlier():
    sc = [{"id": "s1", "chunks": ["Here's the thing: it gets easier, every time."]}]; one = voice(2.1)
    said = [[[("here's", 0.0), ("easier", 1.3), ("every", 1.8)]]]
    cuts = {(0, 0): [(0.95, -0.23, 3), (1.6, 0.5, 5)]}                              # the middle of one pause taken out, a breath added at another
    _, clips, _ = cli.build_timeline(sc, [[one]], [{}], cuts=cuts); w = cli.piece_words(sc, said, cuts)
    assert len(w) == len(clips) == 2                                               # only the added breath starts a clip
    assert w[0] == [("here's", 0.0), ("easier", 1.07)] and w[1] == [("every", 0.2)]


def test_the_caption_files_have_the_same_cues(tmp_path):
    clips = [(0.6, voice(1.3), "Hi, and welcome!", ""), (2.45, voice(1.5), "Hello there, I am the dog.", "Spotter")]
    cli.captions(clips, tmp_path / "v.srt", tmp_path / "v.vtt")
    srt, vtt = (tmp_path / "v.srt").read_text(), (tmp_path / "v.vtt").read_text()
    assert srt.startswith("1\n00:00:00,600 --> 00:00:02,450\nHi, and welcome!\n\n2\n00:00:02,450 --> 00:00:04,450\nSpotter: Hello there, I am the dog.\n")
    assert vtt.startswith("WEBVTT\n\n00:00:00.600 --> 00:00:02.450\nHi, and welcome!\n")


def test_the_page_names_a_character_in_its_caption_too():
    js = compose.PLAYER_JS
    assert "function capName()" in js and "capName() + flat[pos][2]" in js
