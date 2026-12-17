"""Direct the narration: Claude reads the whole script as a storyteller would and marks how it should be told: the feeling of the video and of each
slide (`Feel:`), and, only where they help, a tone, a pause, a change of pace or a stressed word inside a line. The marks go into the script itself, where
they can be seen, changed and undone. The words are never changed: every line is compared with the original, and one that differs is put back."""
import difflib, re

from html2mp4 import ai, cloudvoice, config, script

SCHEMA = {"type": "object", "properties": {"script": {"type": "string"}, "story": {"type": "string"}}, "required": ["script", "story"], "additionalProperties": False}

SYSTEM = """You are a voice director. You are given the script of a narrated slide video, and you mark it up so that a text-to-speech voice tells it as ONE person
telling ONE story to ONE listener: with feeling, rise and fall, and room to breathe, instead of reading a row of sentences.

# First, understand it
Read the whole script before marking anything. What is the story, and who is it for? Where does it open a question, where is the turn, what is the one line people
should remember, how should they feel at the end? Notice how it is written: a question to the viewer, a list that builds (three or four things in a row), a
repetition, a contrast ("not X. Y."), a short line after long ones, a joke, a callback to the opening. Those are where a good narrator does something.

# What you may add, and nothing else
1. `Feel: …` lines. One under the title lines for the whole video, and one directly under the `## ` heading of each slide. Start it with ONE of these words,
   because the voices act on that word: TONE_WORDS. You may add a few more words after a comma for the person reading the script ("Feel: proud, building to the reveal").
   Make the slides an arc, not a list of moods: neighbouring slides should usually be close, with one or two clear turns. The whole video has one overall feeling.
2. Inside a narration line (`Say:`, `NAME say:` or plain narration text), where it truly helps:
   - a tone at the START of the line, when that line departs from its slide's feeling: `[curious]`, `[excited]`, `[whispers]`, `[laughs]`, `[chuckles]`, `[sighs]`… from the same words;
   - `[pause 0.4s]` to `[pause 2s]`, or `[beat]`, exactly where the silence goes: before the line that matters, after a question the viewer should answer in their head,
     in the middle of "not this. [beat] This.";
   - `[slow]` at the start of the one line to remember; `[fast]` at the start of a quick, light run;
   - `*word*` around a word that should land: one or two words, the word that carries the meaning or the contrast.

# Restraint
- The slide's feeling already colours every line in it. Mark a line only when it should do something different. About one line in three carries a mark, and rarely more than two on one line.
- At most one stressed word in a line, and not in every line. At most two or three lines in the whole video are `[slow]`.
- A laugh, chuckle or sigh only where a real person would: something is actually funny, or a shared frustration. Usually none or one in a video. Never on a serious subject.
- The narrator already pauses after questions, exclamations and "…", and before "So…", "But…", "Here's the thing…". Add a pause there only for a longer beat.
- A character (like Spotter) is lighter and livelier than the narrator. Its lines can take a tone of their own.
- Marks that are already in the script were put there by the person: keep them.

# Never
Never change, add, remove, reorder or re-punctuate a word, a line, a heading or a label. Never add lines other than `Feel:` (if the script already has `Feel:` lines, you may replace them).

# What you return
`script`: the complete script with your marks, every other character as it was. `story`: one or two plain sentences for the person: the feeling you gave the video, how it moves, and the line you built up to."""

FEEL_LINE = re.compile(r"^\s*feel\s*:", re.I)


def bare(line):
    """A line with every mark taken out: what must be the same before and after."""
    t = script.TAG.sub(lambda m: " " if script._marker(m.group(1)) else m.group(0), script.STRESS.sub(r"\1", line))
    return re.sub(r"\s+([,.!?;:…])", r"\1", " ".join(t.split()))


def merge(old, new):
    """(the original script with the marks of `new`, lines put back): only marks are taken from `new`, line by line."""
    src = [l for l in old.replace("\r\n", "\n").split("\n")]; got = [l.rstrip() for l in new.replace("\r\n", "\n").strip("\n").split("\n")]
    keep = [l for l in src if not FEEL_LINE.match(l)]; words = [l for l in got if not FEEL_LINE.match(l)]
    pairs, back = {}, 0                                                    # original line -> its marked line
    sm = difflib.SequenceMatcher(None, [bare(l) for l in keep], [bare(l) for l in words], autojunk=False)
    for a, b, n in sm.get_matching_blocks():
        for k in range(n): pairs[a + k] = words[b + k]
    back = sum(1 for i, l in enumerate(keep) if i not in pairs and bare(l))
    feels, at = {}, None                                                   # heading (as bare text; None: the title part) -> its Feel: line
    for l in got:
        if l.startswith("## ") or script.SCENE.match(l.strip()): at = bare(l)
        elif FEEL_LINE.match(l) and at not in feels: feels[at] = "Feel: " + l.split(":", 1)[1].strip()
    before = {}; at = None
    for l in src:
        if l.startswith("## ") or script.SCENE.match(l.strip()): at = bare(l)
        elif FEEL_LINE.match(l): before.setdefault(at, l)
    out, at, top = [], None, None in feels or None in before
    for i, l in enumerate(keep):
        head = l.startswith("## ") or bool(script.SCENE.match(l.strip()))
        if not head and top and re.match(r"^\s*(say\s*:|\w+ (say|animate|bubble)\s*:)", l, re.I): out.append(feels.get(None) or before[None]); top = False     # under the title lines, before anything is said
        if head and top: out.append(feels.get(None) or before[None]); top = False; out.append("")
        out.append(pairs.get(i, l) if bare(l) else l)
        if head:
            at = bare(l); f = feels.get(at) or before.get(at)
            if f: out.append(f)
    return "\n".join(out).strip("\n") + "\n", back


def same_words(old, new):
    """Are the two scripts the same, apart from how they are said?"""
    a, b = script.parse(old), script.parse(new)
    return a.intro == b.intro and [(s.title, s.say, s.show, s.speakers, s.images, s.maps, s.note, s.screen) for s in a.slides] == [(s.title, s.say, s.show, s.speakers, s.images, s.maps, s.note, s.screen) for s in b.slides]


def direct(text, wish="", tone=None, progress=None):
    """{"script", "story", "marked", "lines", "cost", "back"}: the script with its direction. `wish`: how the person wants it to feel, in their words."""
    script.parse(text); engine = cloudvoice.engine(config.narrator_voice())
    note = {"kokoro": "The narrator is a voice on this computer: it can't act on tones or laughs, only on pauses, [slow]/[fast] and *stress*. Still write the Feel: lines (another voice may be chosen later), but carry the story with pauses, pace and stress.",
            "elevenlabs": "The narrator is an ElevenLabs voice.", "google": "The narrator is a Google (Gemini) voice: it acts well on tones.", "groq": "The narrator is a Groq (Orpheus) voice: it acts strongly on tones, so a light touch is enough."}[engine]
    ask = (config.tone_text(tone) + "\n\n" if tone else "") + note + (f"\n\nHow the person wants it to feel: {wish.strip()[:400]}" if wish.strip() else "") + f"\n\n<script>\n{text.strip()}\n</script>"
    msgs, cost = [{"role": "user", "content": ask}], 0.0
    for _ in range(2):
        got, usage = ai.structured(SYSTEM.replace("TONE_WORDS", ", ".join(script.FEELS)), None, SCHEMA, effort="medium", max_tokens=24000, on_text=(lambda t: progress(len(t))) if progress else None, messages=msgs)
        cost += ai.cost(usage); new, back = merge(text, got["script"])
        try: fine = same_words(text, new)
        except script.ScriptError as e: fine, why = False, str(e)
        else: why = "" if fine else "some words, lines or labels were changed"
        m0, m1 = script.parse(text), script.parse(new) if fine else None
        if fine and (back <= 2) and m1.feel: break
        msgs = msgs[:1] + [{"role": "assistant", "content": got["script"]}, {"role": "user", "content": f"That can't be used: {why or f'{back} lines were not the same as the original' if back else 'the Feel: line for the whole video is missing'}. Return the complete script again with only marks and Feel: lines added."}]
    if not fine: raise ai.AIError("The direction changed some of your words, so it wasn't used. Please try again.")
    was, now = [[*x.intro_delivery.items(), *((i, k, v) for i, s in enumerate(x.slides) for k, v in s.delivery.items())] for x in (m0, m1)]
    return {"script": new, "story": got["story"].strip(), "marked": len(now), "added": len(set(now) - set(was)), "lines": m1.sentences, "slides": len(m1.slides), "cost": round(cost, 4), "back": back}
