"""Parse the structured script format into a module outline.

    Title: Giving Feedback That Lands
    Subtitle: Manager Essentials · Module 2
    Say: Welcome to module two.            <- optional: narration for the title slide

    ## Why feedback matters                <- a slide
    Show: Builds trust · Speeds growth     <- optional on-screen points (or "- point" lines)
    Note: use three icons                  <- optional design hint for the slide designer
    Hold: 3                                <- optional: seconds the finished slide stays up after its last sentence
    Image: Spotter dog (talking)           <- optional: an image from the media library to show on this slide
    Map: Mountain View, California · Bangalore, India   <- optional: a real map with these places pinned
    Say: Feedback is how teams get better. <- one narration step; elements can appear with it
    Say: Done well, it builds trust.
    Voice: Spotter = Puck                  <- optional: a second speaker (a mascot or character) and the voice it speaks with
    Spotter: Hi, I'm Spotter!              <- a sentence that speaker says (anywhere a Say: could go)

Narration is kept exactly as written. Lines starting with // are comments. A line that doesn't start with a
marker continues the previous Say:, Show: or Note:.

A second, more natural format is also accepted (detected by its "Scene N:" lines):

    One micro-learning: How to Interview Candidates      <- the first line is the title
    Scene 1: The opening (0:00 to 0:30)
    On screen: "Every hire shapes the team."             <- what should be shown (a description, not exact text)
    Think back to the best colleague you've worked with. What made them the best?   <- narration paragraph

Each narration paragraph is split into sentences, one narration step each.
"""
import dataclasses, re


class ScriptError(ValueError):
    """The script can't be used; the message names the line and the fix."""


@dataclasses.dataclass
class Slide:
    title: str
    say: list = dataclasses.field(default_factory=list)
    show: list = dataclasses.field(default_factory=list)   # exact on-screen points (Show: / bullets)
    note: str = ""                                          # a design hint
    screen: str = ""                                        # the author's description of what appears ("On screen:")
    timing: str = ""                                        # the author's intended window, e.g. "0:30 to 1:30"
    hold: float | None = None                               # extra seconds the finished slide stays up (None: the Studio's pacing setting)
    images: list = dataclasses.field(default_factory=list)  # names of media-library images this slide should show ("Image:")
    image_cues: dict = dataclasses.field(default_factory=dict)  # image name -> the exact words of the narration it appears on ("Image: Name @ \"words\"")
    maps: list = dataclasses.field(default_factory=list)    # places to show on a real map ("Map: Mountain View, California · Bangalore, India"), one map per line
    speakers: list = dataclasses.field(default_factory=list)  # who says each sentence of `say` ("" = the narrator)
    acts: list = dataclasses.field(default_factory=list)      # what a character does between sentences: {"at": sentence index it comes before, "who": name, "do": text}
    feel: str = ""                                          # the feeling this slide is told with ("Feel: proud, building to a reveal")
    shown: list = dataclasses.field(default_factory=list)     # indices of sentences a character says that are also printed on the slide (a speech bubble)
    delivery: dict = dataclasses.field(default_factory=dict)  # how a sentence is delivered, by index: "pause=1.2;before=0.6;pace=0.85;tone=excited" (see delivery())

    def speaker(self, i): return self.speakers[i] if i < len(self.speakers) else ""

    def cast(self):
        """The characters that speak or act on this slide, in order of first appearance."""
        names = [w for w in self.speakers if w] + [a["who"] for a in self.acts if a["who"]]
        return list(dict.fromkeys(names))


@dataclasses.dataclass
class Module:
    title: str
    subtitle: str = ""
    intro: list = dataclasses.field(default_factory=list)     # narration for the title slide
    slides: list = dataclasses.field(default_factory=list)
    voices: dict = dataclasses.field(default_factory=dict)   # character name -> voice spec (None: the character's own voice from the media library)
    intro_speakers: list = dataclasses.field(default_factory=list)
    intro_acts: list = dataclasses.field(default_factory=list)
    intro_shown: list = dataclasses.field(default_factory=list)
    intro_delivery: dict = dataclasses.field(default_factory=dict)
    feel: str = ""                                            # the feeling of the whole video, for every slide without its own
    presenter: str = ""                                       # "Spotter, left, large": a character that stays on screen, large, for the whole video
    companion: str = ""                                       # a character that keeps the viewer company: small, in the corner of every slide it isn't already on

    @property
    def sentences(self): return len(self.intro) + sum(len(s.say) for s in self.slides)

    @property
    def words(self): return sum(len(t.split()) for t in self.intro + [x for s in self.slides for x in s.say])

    def to_dict(self): return dataclasses.asdict(self)


MARKER = re.compile(r"^(title|subtitle|say|show|note|hold|image|map|feel|companion|presenter)\s*:\s*(.*)$", re.I)
# The sequence of a slide, written between its Say: lines: "Show now: old chart", "Hide: old chart", "Highlight: new chart" happen exactly there,
# and a [pause 2s] on a line of its own is a silence there. They are kept with what characters do between sentences (`acts`), with no "who".
BEAT = re.compile(r"^(show now|hide|highlight|focus)\s*:\s*(.*)$", re.I)
FOCUS_OFF = ("off", "none", "everything", "all", "whole-slide", "the-whole-slide")       # "Focus: off": the camera goes back to the whole slide
BEAT_SECONDS = {"show": 0.5, "hide": 0.5, "highlight": 0.3, "focus": 0.7}
BEAT_TOGETHER = 0.12                    # several things shown (or hidden) one after another, with nothing in between, go almost together


def beat_key(name):
    """What ties a name in the script to the thing on the slide (data-beat): "Old chart" -> "old-chart"."""
    return re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")[:60]


def beat_parts(do):
    """('show' | 'hide' | 'highlight' | 'wait', name or seconds) of a beat kept in `acts`."""
    op, _, what = do.partition(": ")
    return op, float(what) if op == "wait" else what


PRESENTER_SIZES = {"small": 190, "medium": 250, "large": 320}      # how wide the character stands, whole. "close-up" shows head and shoulders, larger


def presenter_of(module):
    """(name, side, width in px, close-up?) of the character that presents the whole video, or None: "Spotter", "Spotter, large", "Spotter, close-up".
    Always on the right: our characters look to the left, so on the left they would have their back to the slide."""
    parts = [x.strip() for x in (getattr(module, "presenter", "") or "").split(",") if x.strip()]
    if not parts: return None
    rest = [x.lower() for x in parts[1:]]; close = any(x.replace(" ", "-") in ("close-up", "closeup") for x in rest)
    return parts[0], "right", round(next((w for k, w in PRESENTER_SIZES.items() if k in rest), 250) * (1.25 if close else 1)), close


def presenter_zone(lead):
    """How much of the slide's width is the presenter's own: the slides' body area ends before it, so nothing can be under them."""
    return lead[2] - (70 if lead[3] else 36) if lead else 0


def beat_names(slide):
    """{key: name} of everything on a slide that the script times (what needs a data-beat)."""
    return {beat_key(x): x for _, op, x in beats(slide) if not (op == "focus" and x == "off")}


def beats(slide, waits=False):
    """The beats of a slide in order: [(sentence index it comes before, op, name)]."""
    return [(a["at"], *beat_parts(a["do"])) for a in slide.acts if not a["who"] and (waits or not a["do"].startswith("wait"))]


def _beat_line(line, m, slide, n):
    """True when a line is a beat (recorded on the slide, or on the title slide for a pause)."""
    b = BEAT.match(line)
    if b:
        op, names = b.group(1).lower().split()[0], [x.strip().strip('"“”') for x in SPLIT_SHOW.split(b.group(2))]
        names = [x for x in names if beat_key(x)]
        if slide is None: raise ScriptError(f"Line {n}: '{b.group(1)}:' belongs under a '## Slide title'.")
        if not names: raise ScriptError(f"Line {n}: '{b.group(1)}:' needs what to {op}, like “{b.group(1)}: old chart”.")
        if op == "focus": names = ["off" if beat_key(names[0]) in FOCUS_OFF else names[0]]
        for x in names: slide.acts.append({"at": len(slide.say), "who": "", "do": f"{op}: {x}"})
        return True
    tags = TAG.findall(line)
    if tags and not TAG.sub("", line).strip():
        kinds = [_marker(t) for t in tags]
        if all(k and k[0] == "pause" for k in kinds):
            (slide.acts if slide else m.intro_acts).append({"at": len(slide.say if slide else m.intro), "who": "", "do": f"wait: {min(MAX_PAUSE, sum(k[1] for k in kinds)):g}"})
            return True
    return False


def design_key(s):
    """What a slide's design depends on. Moving a beat, or changing how long a silence lasts, only changes when things happen."""
    return (s.title, tuple(s.say), tuple(s.show), s.screen, s.note, tuple(s.images), tuple(sorted(s.image_cues.items())), tuple(s.maps), tuple(s.speakers),
            tuple(sorted(s.cast())), tuple(sorted({(op, beat_key(x)) for _, op, x in beats(s)})), tuple(s.shown))


def timing_key(s): return (s.hold, s.feel, tuple(sorted(s.delivery.items())), tuple((a["at"], a["who"], a["do"]) for a in s.acts))
MAX_HOLD = 30.0


def parse_hold(value, n):
    """'Hold: 3', '3s' or '2.5 seconds' -> seconds."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:s|sec|secs|second|seconds)?", value.strip(), re.I)
    if not m: raise ScriptError(f"Line {n}: 'Hold:' needs a number of seconds, like 'Hold: 3'.")
    seconds = float(m.group(1))
    if seconds > MAX_HOLD: raise ScriptError(f"Line {n}: 'Hold:' can be at most {MAX_HOLD:g} seconds.")
    return seconds
# A character is declared with "Voice: Spotter = Puppy" (a voice, optionally "Puppy, pitch +2, pace 1.1"), or simply by using it:
# a line "Spotter say: …" / "Spotter animate: …" introduces it (it then speaks with the voice set in the media library).
VOICE_LINE = re.compile(r"^voice\s*:\s*([^=:]{1,30}?)\s*=\s*(.+?)\s*$", re.I)
DEFAULT_CHARACTER_VOICE = "male"           # a plain man's voice: a lifted one (Puppy) only when it is chosen
NAME = r"[A-Z][A-Za-z0-9'’-]{1,19}"
NOT_NAMES = {"narrator", "narration", "scene", "note", "show", "say", "title", "subtitle", "hold", "image", "visual", "voice", "on", "the", "we", "you", "it", "he", "she", "they", "this", "that", "here"}
# "Spotter say hello" / "Spotter animate wink" work without a colon; the other forms (and the third-person "says") need one,
# so a narration sentence that happens to begin with the name is never taken for an instruction.
_PLAIN, _COLON = "say|speak|bubble|caption|animate|act", "says|speaks|bubbles|captions|animates|acts|print|prints|write|writes|type|types|perform|performs"
KIND_OF = {"say": "say", "says": "say", "speak": "say", "speaks": "say", "bubble": "bubble", "bubbles": "bubble", "caption": "bubble", "captions": "bubble",
           "print": "bubble", "prints": "bubble", "write": "bubble", "writes": "bubble", "type": "bubble", "types": "bubble",
           "animate": "act", "animates": "act", "act": "act", "acts": "act", "perform": "act", "performs": "act"}
AUTO_ACTOR = re.compile(rf"^({NAME})\s+(?:{_PLAIN}|{_COLON})\s*:|^({NAME})\s*:\s*(?:animate|animates|act|acts)\b", re.I)


OWN_VOICE = "own"                               # a character's own voice from the media library (see compose._voice_of)


def voice_id(value, n=0):
    """A voice spec from what a script says: 'Puppy', 'Puck', 'am_puck', or with changes, 'Puck, pitch +4, pace 1.1' (or 'Puck +4').
    The spec is 'base voice' alone, or 'base|semitones|pace'. A narrator voice or a character voice can be named."""
    from html2mp4 import cli
    text = (value or "").strip().strip('"“”')
    if not text: return cli.voice_spec(DEFAULT_CHARACTER_VOICE)
    pitch = pace = None
    m = re.search(r"(?:,|\s)\s*(?:pitch\s*)?([+-]\d+(?:\.\d+)?)(?:\s*(?:semitones?|st))?\s*(?=,|$)", text, re.I)
    if m: pitch = float(m.group(1)); text = (text[:m.start()] + text[m.end():]).strip(" ,")
    m = re.search(r"(?:,|\s)\s*(?:pace|speed|rate)\s*[:x ]?\s*(\d+(?:\.\d+)?)x?\s*(?=,|$)", text, re.I)
    if m: pace = float(m.group(1)); text = (text[:m.start()] + text[m.end():]).strip(" ,")
    own = re.fullmatch(r"(?:the\s+)?(?:same|own|his own|her own|their own|its own)(?:\s+voice)?", text.strip(" ,"), re.I) or not text.strip(" ,")
    spec = OWN_VOICE if own else cli.voice_spec(text.strip(" ,"))          # "same, pitch +2": the voice the character already has, only lifted or quicker
    if spec is None:
        names = [v[0] for v in cli.VOICES.values()] + [v[0] for v in cli.CHARACTER_VOICES.values()]
        raise ScriptError(f"Line {n}: there's no voice called “{value}”. Choose one of: {', '.join(names)}.")
    base, p0, k0 = cli.split_voice(spec)
    if pitch is not None: p0 = pitch
    if pace is not None:
        if not 0.5 <= pace <= 1.6: raise ScriptError(f"Line {n}: pace is a speed from 0.5 to 1.6, like 'pace 1.1'.")
        k0 = pace
    return cli.join_voice(base, p0, k0)


def _declared(text):
    """The characters a script names, as {name: voice spec or None}, from "Voice:" lines and from lines that address a character."""
    out, seen = {}, {}
    def add(name, spec=None):
        key = name.lower()
        if key in seen:
            if spec is not None: out[seen[key]] = spec
            return
        seen[key] = name; out[name] = spec
    for n, raw in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
        line = raw.strip()
        m = VOICE_LINE.match(line)
        if m:
            name = " ".join(m.group(1).split())
            if name.lower() in ("narrator", "narration", "over"): raise ScriptError(f"Line {n}: the narrator's voice is chosen in Settings; 'Voice:' names a second speaker, like 'Voice: Spotter = Puppy'.")
            if not re.fullmatch(NAME.replace("{1,19}", "{0,28}"), name): raise ScriptError(f"Line {n}: a character's name is one word starting with a capital letter, like 'Spotter'.")
            add(name, voice_id(m.group(2), n)); continue
        m = AUTO_ACTOR.match(line)
        if m:
            name = m.group(1) or m.group(2)
            if name.lower() not in NOT_NAMES: add(name)
    return out


def voices_in(text): return _declared(text)


def actor_line(line, voices):
    """(name, 'say' | 'bubble' | 'act', text) for a line addressed to a declared character, or None.
    'Spotter say: Hi' / 'Spotter say Hi' / 'Spotter: Hi' speak; 'Spotter bubble: Hi' speaks and prints it; 'Spotter animate: wink' acts."""
    for name in voices:
        n = re.escape(name)
        m = re.match(rf"^{n}\s+(?:({_PLAIN})\b\s*:?|({_COLON})\s*:)\s*(.*)$", line, re.I)
        if m: return name, KIND_OF[(m.group(1) or m.group(2)).lower()], m.group(3).strip()
        m = re.match(rf"^{n}\s*:\s*(animate|animates|act|acts|perform|performs)\b\s*:?\s*(.*)$", line, re.I)
        if m: return name, "act", m.group(2).strip()
        m = re.match(rf"^{n}\s*:\s*(.*)$", line, re.I)
        if m: return name, "say", m.group(1).strip()
    return None


def _speaker_add(m, slide, who, kind, value, n, split=False):
    """Record a line a character says or does on `slide` (None: before the first slide). `value` may still hold the quotes."""
    text = _unquote(value)
    if not text: raise ScriptError(f"Line {n}: “{who} {'animate' if kind == 'act' else 'say'}:” has nothing after it" +
                                    (": say what the animation should be, like “wave” or “wag his tail”." if kind == "act" else "."))
    say, speakers, acts, shown = (slide.say, slide.speakers, slide.acts, slide.shown) if slide else (m.intro, m.intro_speakers, m.intro_acts, m.intro_shown)
    if kind == "act":
        if not re.search(r"[A-Za-z]", text): raise ScriptError(f"Line {n}: say what {who} should do, like “{who} animate: wave”.")
        acts.append({"at": len(say), "who": who, "do": " ".join(text.split())}); return 0
    pieces = split_sentences(text) if split else [text]
    speakers += [""] * (len(say) - len(speakers))
    for t in pieces:
        speakers.append(who); say.append(t)
        if kind == "bubble": shown.append(len(say) - 1)
    return len(pieces)
SCENE = re.compile(r"^scene\s+(\d+)\s*[:.\-–—]\s*(.*?)\s*(?:\(([^)]*\d:\d\d[^)]*)\))?\s*$", re.I)
NARRATION = re.compile(r"^(?:narration|narrator|voice[- ]?over|vo|script|says?)\s*:\s*(.*)$", re.I)
QUOTES = ('"', '“', '”')


def _unquote(text):
    """A narration written in quotes ("Quick challenge. …") is the words without them, so it splits into sentences."""
    t = text.strip()
    if len(t) > 1 and t[0] in QUOTES and t[-1] in QUOTES and sum(t.count(q) for q in QUOTES) == 2: return t[1:-1].strip()
    if t[:1] in QUOTES and sum(t.count(q) for q in QUOTES) == 1: return t[1:].strip()          # an opening quote, closed on a later line
    if t[-1:] in QUOTES and sum(t.count(q) for q in QUOTES) == 1: return t[:-1].strip()
    return t


ON_SCREEN = re.compile(r"^(?:on[- ]screen(?: text)?|screen|visual)\s*:\s*(.*)$", re.I)
ABBREVIATIONS = ("e.g.", "i.e.", "vs.", "etc.", "mr.", "mrs.", "ms.", "dr.", "inc.", "approx.", "no.", "st.")


def split_sentences(text):
    """Split a paragraph into sentences without breaking inside quotes or after abbreviations."""
    text = " ".join(text.split())
    pieces = re.split(r"(?<=[.!?])(?<![0-9]\.)([\"”’')]?)\s+(?=[A-Z“\"‘(\[])", text)
    # re.split with one group alternates text, captured closing mark, text, ...
    parts, i = [], 0
    while i < len(pieces):
        piece = pieces[i] + (pieces[i + 1] if i + 1 < len(pieces) else "")
        i += 2
        parts.append(piece)
    out = []
    for part in parts:
        if out:
            prev = out[-1]
            open_quote = prev.count("“") > prev.count("”") or prev.count('"') % 2 == 1
            last_word = prev.split()[-1].lower() if prev.split() else ""
            if open_quote or last_word in ABBREVIATIONS:
                out[-1] = f"{prev} {part}"; continue
        out.append(part)
    return [x.strip() for x in out if x.strip()]


def _quoted(text):
    """Quoted phrases in a description, e.g. “Every hire shapes the team.” (curly or straight quotes)."""
    return [q.strip() for q in re.findall(r"[“\"]([^”\"]{2,120})[”\"]", text)]
SPLIT_SHOW = re.compile(r"\s*[·•|;]\s*")
IMAGE_AT = re.compile(r"^(.*?)\s+@\s*[\"“”']?(.+?)[\"“”']?\s*$")


def add_images(slide, value):
    """`Image: Office photo @ "our Bangalore office" · Logo` -> the names go to `images`, the words an image appears on to `image_cues`."""
    for part in (p for p in SPLIT_SHOW.split(value) if p):
        m = IMAGE_AT.match(part)
        name, cue = (m.group(1).strip(), m.group(2).strip()) if m and m.group(1).strip() else (part, "")
        slide.images.append(name)
        if cue: slide.image_cues[name] = cue


def _norm(text): return " ".join(re.findall(r"[a-z0-9']+", str(text).lower().replace("’", "'")))


def check_image_cues(m):
    """The words an image is tied to must be in that slide's narration, so the picture can appear as they are said."""
    for s in m.slides:
        said = _norm(" ".join(s.say))
        for name, cue in s.image_cues.items():
            if _norm(cue) not in said:
                raise ScriptError(f"Slide “{s.title}”: the image “{name}” is set to appear at “{cue}”, but those words aren't in the narration. "
                                  "Copy them exactly from a Say: line.")


def parse(text, title=None, subtitle=None):
    """Parse a script. `title`/`subtitle` (e.g. from a CSV column) override the script's own."""
    if any(SCENE.match(l.strip()) for l in text.splitlines()):
        return _parse_scenes(text, title, subtitle)
    m = Module(title="", subtitle="", voices=voices_in(text))
    slide, last = None, None            # last = (kind, target) for continuation lines
    for n, raw in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
        line = raw.strip()
        if not line or line.startswith("//"):
            last = None if not line else last
            continue
        if VOICE_LINE.match(line): last = None; continue
        sp = actor_line(line, m.voices)
        if sp:
            who, kind, value = sp
            _speaker_add(m, slide, who, kind, value, n)
            last = ("say", slide) if kind != "act" else None; continue
        if not (last and last[0] == "say" and TAG.match(line)) and _beat_line(line, m, slide, n): last = None; continue      # (a [pause] right under a Say: line is that line's own)
        if line.startswith("## "):
            slide = Slide(title=line[3:].strip()); m.slides.append(slide); last = None
            if not slide.title: raise ScriptError(f"Line {n}: a slide heading needs a title after '##'.")
            continue
        if line.startswith("# ") and not m.slides and not m.title:
            m.title = line[2:].strip(); last = None; continue
        if line.startswith(("- ", "* ")):
            if slide is None: raise ScriptError(f"Line {n}: on-screen points belong under a '## Slide title'.")
            slide.show.append(line[2:].strip()); last = ("show", slide); continue
        mk = MARKER.match(line)
        if mk:
            kind, value = mk.group(1).lower(), mk.group(2).strip()
            if kind == "presenter":
                if slide is not None: raise ScriptError(f"Line {n}: 'Presenter:' goes at the top, before the first slide.")
                if not value: raise ScriptError(f"Line {n}: 'Presenter:' needs a character from the media library, like “Presenter: Spotter”.")
                m.presenter = value[:60]; last = None; continue
            if kind == "companion":
                if slide is not None: raise ScriptError(f"Line {n}: 'Companion:' goes at the top, before the first slide.")
                m.companion = value[:40]; last = None; continue
            if kind == "feel": setattr(slide or m, "feel", value[:160]); last = None; continue
            if kind in ("title", "subtitle"):
                if slide is not None: raise ScriptError(f"Line {n}: '{kind.title()}:' goes at the top, before the first slide.")
                setattr(m, kind, value); last = None; continue
            if kind == "say":
                if not value: raise ScriptError(f"Line {n}: 'Say:' has no text.")
                (slide.say if slide else m.intro).append(value); last = ("say", slide); continue
            if slide is None: raise ScriptError(f"Line {n}: '{kind.title()}:' belongs under a '## Slide title'.")
            if kind == "hold":
                slide.hold = parse_hold(value, n); last = None
            elif kind == "image":
                if not value: raise ScriptError(f"Line {n}: 'Image:' needs the name of an image from the media library.")
                add_images(slide, value); last = None
            elif kind == "map":
                if not value.strip(" ."): raise ScriptError(f"Line {n}: 'Map:' needs a place, like “Map: Mountain View, California”.")
                slide.maps.append(value.strip()); last = None
            elif kind == "show":
                slide.show += [p for p in SPLIT_SHOW.split(value) if p]; last = ("show", slide)
            else:
                slide.note = (slide.note + " " + value).strip(); last = ("note", slide)
            continue
        # continuation of the previous field
        if last is None:
            raise ScriptError(f"Line {n}: not sure what this is: “{line[:60]}”. Start it with 'Say:', 'Show:', 'Note:' or '## '.")
        kind, target = last
        if kind == "say":
            lst = target.say if target else m.intro
            lst[-1] = f"{lst[-1]} {line}"
        elif kind == "show":
            target.show[-1] = f"{target.show[-1]} {line}"
        else:
            target.note = f"{target.note} {line}"

    _even(m)
    if title: m.title = title.strip()
    if subtitle: m.subtitle = subtitle.strip()
    if not m.title: raise ScriptError("The script needs a title: add 'Title: …' as the first line.")
    if not m.slides: raise ScriptError("The script has no slides: start each slide with '## Slide title'.")
    for s in m.slides:
        if not s.say: raise ScriptError(f"Slide “{s.title}” has no narration: add at least one 'Say:' line.")
    check_image_cues(m)
    return m


def _even(m):
    """Every sentence has a speaker entry ("" = the narrator), and a module with nobody else speaking has none at all.
    Delivery markers ([pause], [slow], [excited] ...) are taken out of every sentence and kept beside it."""
    for s in m.slides: s.say, s.delivery = _deliveries(s.say)
    m.intro, m.intro_delivery = _deliveries(m.intro)
    for s in m.slides:
        s.speakers = (s.speakers + [""] * len(s.say))[:len(s.say)] if any(s.speakers) else []
        for a in s.acts: a["at"] = min(a["at"], len(s.say))
    m.intro_speakers = (m.intro_speakers + [""] * len(m.intro))[:len(m.intro)] if any(m.intro_speakers) else []


# ---------------------------------------------------------------- delivery: pauses, pace and tone written into a sentence

PAUSES = {"pause": 1.0, "beat": 0.6, "short pause": 0.6, "long pause": 1.8, "breath": 0.4}
PACES = {"slow": 0.86, "slowly": 0.86, "slower": 0.78, "fast": 1.1, "quick": 1.1, "quickly": 1.1, "faster": 1.18}
TONES = ("excited", "curious", "warm", "cheerful", "happy", "playful", "serious", "calm", "confident", "thoughtful", "surprised",
         "whispers", "whispering", "laughs", "laughing", "chuckles", "sighs", "sarcastic", "mischievously", "enthusiastic", "energetic",
         "friendly", "dramatic", "emphatic", "reassuring", "amazed", "impressed", "proud", "sincere", "gentle", "upbeat", "smiling")
TAG = re.compile(r"\[+\s*([^\[\]]{1,40}?)\s*\]+")                         # (a bracket typed twice, "[pause]]", is still that marker)
PAUSE_TAG = re.compile(r"^(pause|beat|short pause|long pause|breath)(?:\s+(\d+(?:\.\d+)?)\s*(?:s|sec|secs|seconds?)?)?$", re.I)
MAX_PAUSE = 10.0


def _marker(word):
    """('pause', seconds) | ('pace', factor) | ('tone', word) for a known delivery marker, else None (the brackets are kept as text)."""
    w = " ".join(word.lower().split())
    m = PAUSE_TAG.match(w)
    if m: return "pause", min(MAX_PAUSE, float(m.group(2)) if m.group(2) else PAUSES[m.group(1)])
    if w in PACES: return "pace", PACES[w]
    if w in TONES: return "tone", w
    return None


STRESS = re.compile(r"(?<![\w*])\*([^\s*](?:[^*\n]{0,60}[^\s*])?)\*(?![\w*])")        # *facts*: the word that should land


# What a feeling written in words comes to for the voices, which act on short directions (and read a long one out loud).
FEELS = {"excited": "excited exciting thrilled energy energising energetic buzzing celebratory celebrate triumphant joyful joy", "curious": "curious curiosity wondering intrigued intriguing question mystery",
         "warm": "warm warmth welcoming welcome kind caring grateful gratitude heartfelt intimate human", "confident": "confident confidence assured certain bold strong clear authoritative decisive",
         "proud": "proud pride honoured achievement", "serious": "serious sober grave important urgent tense frustrated frustration concerned worry problem", "calm": "calm steady quiet peaceful soothing relaxed",
         "thoughtful": "thoughtful reflective reflecting considered pensive honest", "playful": "playful fun funny light cheeky witty mischievous teasing", "reassuring": "reassuring supportive comforting safe patient",
         "dramatic": "dramatic suspense suspenseful reveal building epic cinematic", "upbeat": "upbeat bright lively positive optimistic hopeful hope inspiring inspired", "sincere": "sincere earnest genuine honestly", "cheerful": "cheerful happy smiling",
         "surprised": "surprised surprise astonished", "amazed": "amazed awe wonder", "gentle": "gentle soft tender", "friendly": "friendly conversational casual chatty"}


def feel_tone(feel):
    """The direction a feeling gives the voices: the first word in it that they act on ("proud, building to a reveal" -> ["proud"]), or []."""
    for w in re.findall(r"[a-z]+", (feel or "").lower()):
        if w in TONES: return [w]
        hit = next((t for t, words in FEELS.items() if w in words.split()), None)
        if hit: return [hit]
    return []


def delivery(text):
    """(the sentence without its delivery markers, its delivery as a string or "").
    [pause] / [pause 2s] / [beat] / [long pause] wait exactly where they are written: before the line, after it, or inside it ("Ready?
    [pause 2s] Here we go." -> "at=1:2": two seconds after its first word); [slow] / [fast] change
    its pace; a tone such as [excited] or [whispers] tells the voice how to say it (voices that can act on it do). Other bracketed text
    is left as it is."""
    before = after = 0.0; pace = 1.0; tones = []; inside = {}
    known = lambda m: " " if _marker(m.group(1)) else m.group(0)
    starred, text = text, STRESS.sub(r"\1", text); stress = []
    for s in STRESS.finditer(starred):                              # which words of the line are stressed, by their place in it
        k = len(STRESS.sub(r"\1", TAG.sub(known, starred[:s.start()])).split()); stress += range(k, k + len(s.group(1).split()))
    tidy = lambda t: re.sub(r"\s+([,.!?;:…])", r"\1", " ".join(TAG.sub(known, t).split()))
    out = tidy(text); words = len(out.split())

    def take(m):
        nonlocal before, after, pace
        kind = _marker(m.group(1))
        if kind is None: return m.group(0)
        if kind[0] == "pause":
            k = len(tidy(text[:m.start()]).split())                  # how many words are said before it
            if not k: before += kind[1]
            elif k >= words: after += kind[1]
            else: inside[k] = min(MAX_PAUSE, inside.get(k, 0) + kind[1])
        elif kind[0] == "pace": pace *= kind[1]
        else: tones.append(kind[1])
        return " "
    TAG.sub(take, text)
    parts = ([f"before={before:g}"] if before else []) + ([f"pause={after:g}"] if after else []) + \
            ([f"at={','.join(f'{k}:{s:g}' for k, s in sorted(inside.items()))}"] if inside else []) + \
            ([f"stress={','.join(map(str, stress))}"] if stress else []) + \
            ([f"pace={pace:g}"] if abs(pace - 1) > 1e-9 else []) + ([f"tone={','.join(dict.fromkeys(tones))}"] if tones else [])
    return out, ";".join(parts)


def parse_delivery(spec):
    """A delivery string -> {"before": s, "pause": s, "at": [(words said before it, s)], "pace": x, "tone": [words]} (only what it sets)."""
    out = {}
    for part in (spec or "").split(";"):
        k, _, v = part.partition("=")
        k = k.strip()
        try:
            if k in ("before", "pause"): out[k] = max(0.0, min(MAX_PAUSE, float(v)))
            elif k == "at": out[k] = [(int(w), max(0.0, min(MAX_PAUSE, float(s)))) for w, _, s in (x.partition(":") for x in v.split(","))]
            elif k == "stress": out[k] = [int(x) for x in v.split(",") if x.isdigit()]
            elif k == "pace": out[k] = max(0.6, min(1.5, float(v)))
            elif k == "tone": out[k] = [t for t in v.split(",") if t in TONES]
        except ValueError: pass
    return out


def _deliveries(say):
    clean, spec = [], {}
    for i, t in enumerate(say):
        c, d = delivery(t)
        clean.append(c or t)
        if d: spec[i] = d
    return clean, spec


def _parse_scenes(text, title, subtitle):
    m = Module(title="", subtitle="", voices=voices_in(text))
    slide, head, in_screen, quoted = None, [], False, None      # quoted: who is speaking inside a quote that opened on an earlier line
    for n, raw in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
        line = raw.strip()
        if not line or line.startswith("//"):
            in_screen = False if not line else in_screen
            continue
        if VOICE_LINE.match(line): continue
        sc = SCENE.match(line)
        if sc:
            slide = Slide(title=sc.group(2).strip() or f"Scene {sc.group(1)}", timing=(sc.group(3) or "").replace("–", "to").strip())
            m.slides.append(slide); in_screen = False
            continue
        if slide is None:
            if re.match(r"^feel\s*:", line, re.I): m.feel = line.split(":", 1)[1].strip()[:160]; continue
            head.append(line); continue
        os_ = ON_SCREEN.match(line)
        if os_:
            slide.screen = os_.group(1).strip(); in_screen = True; continue
        if not quoted and _beat_line(line, m, slide, n): in_screen = False; continue
        mk = MARKER.match(line)
        if mk and mk.group(1).lower() == "note":
            slide.note = (slide.note + " " + mk.group(2)).strip(); in_screen = False; continue
        if mk and mk.group(1).lower() == "feel": slide.feel = mk.group(2)[:160]; in_screen = False; continue
        if mk and mk.group(1).lower() == "hold":
            slide.hold = parse_hold(mk.group(2), n); in_screen = False; continue
        if mk and mk.group(1).lower() == "image":
            add_images(slide, mk.group(2)); in_screen = False; continue
        if mk and mk.group(1).lower() == "map":
            if not mk.group(2).strip(" ."): raise ScriptError(f"Line {n}: 'Map:' needs a place, like “Map: Mountain View, California”.")
            slide.maps.append(mk.group(2).strip()); in_screen = False; continue
        if in_screen and not slide.say and line.endswith((":",)) is False and len(line) < 200 and not re.search(r"[.!?]\s+[A-Z\[]", line) and not TAG.match(line):
            slide.screen = f"{slide.screen} {line}".strip(); continue      # a wrapped On screen: description
        in_screen = False
        who, kind = quoted or ("", "say")                               # inside a quote that opened on an earlier line, it is still that character
        nar = NARRATION.match(line)
        sp = None if quoted else actor_line(line, m.voices)
        if nar: line, who, kind = nar.group(1), "", "say"               # "Narration: …" labels what is said; it isn't said itself
        elif sp:
            who, kind, line = sp
            if kind == "act": _speaker_add(m, slide, who, "act", line, n); continue
        opens = line[:1] in QUOTES and sum(line.count(q) for q in QUOTES) == 1
        closes = line[-1:] in QUOTES and sum(line.count(q) for q in QUOTES) == 1
        quoted = (who, kind) if (opens and who) else (None if closes else quoted)
        if who:
            _speaker_add(m, slide, who, kind, line, n, split=True)
        else:
            line = _unquote(line)
            if line:
                said = split_sentences(line)
                slide.speakers += [""] * (len(slide.say) - len(slide.speakers)) + [""] * len(said)
                slide.say += said
    if head:
        first = head[0]
        m.title = re.sub(r"^(?:one\s+)?micro-?learning\s*[:\-–—]\s*", "", first, flags=re.I).strip()
        if len(head) > 1: m.subtitle = " ".join(head[1:])[:120]
    _even(m)
    for s in m.slides:
        s.show = _quoted(s.screen) if s.screen and len(_quoted(s.screen)) >= 1 and len(s.screen) < 160 else []
    if title: m.title = title.strip()
    if subtitle: m.subtitle = subtitle.strip()
    if not m.title: raise ScriptError("The script needs a title: put it on the first line, before 'Scene 1:'.")
    for s in m.slides:
        if not s.say: raise ScriptError(f"Scene “{s.title}” has no narration: write what the narrator says under it.")
    check_image_cues(m)
    return m


MAP_WORD = re.compile(r"\b((?:mind|site|process|journey|story|value|customer|concept|impact|org)\s+)?maps?\b", re.I)


def mixed_voices(module, narrator=None):
    """Advice when a character speaks with a voice made on this computer while the narrator is an online voice: the two don't sound like one recording,
    and the character can't act on tones. It says what put that voice there (a "Voice:" line, or nothing set) and what to choose instead.
    `narrator`: the voice the video will use (the one in Settings when not given)."""
    from html2mp4 import cli, cloudvoice, compose, config, package
    narrator = narrator or config.narrator_voice(); out = []
    if not cloudvoice.online(narrator): return out
    service = cloudvoice.NAMES[cloudvoice.engine(narrator)]; speakers = set(module.intro_speakers) | {w for s in module.slides for w in s.speakers}
    for name, spec in (module.voices or {}).items():
        if name not in speakers or cloudvoice.online(compose._voice_of(name, spec)): continue
        written = bool(spec) and cli.split_voice(spec)[0] != OWN_VOICE; own = compose._voice_of(name, None)
        what = f"“Voice: {name} = …” gives {name} a voice made on this computer" if written else f"{name} speaks with a voice made on this computer"
        fix = (f"Delete the line and {name} speaks with {package.voice_label(own)}, set in the media library." if written and cloudvoice.online(own) else
               f"Choose a {service} voice for {name} under Characters on the Create video page, or in the media library.")
        out.append({"slide": "s0", "kind": "voice", "message": f"{what}, next to a {service} narrator. They won't sound like one recording, and {name} can't act on tones such as [excited]. {fix}"})
    return out


def hints(module):
    """Gentle advice about a script that parses fine but is likely to come out other than the author meant. [{slide, kind, message}]."""
    out = []
    for where, f in [("the video", module.feel), *((f"slide “{s.title}”", s.feel) for s in module.slides)]:
        if f and not feel_tone(f): out.append({"slide": "s0", "kind": "feel", "message": f"The voices can't act on “Feel: {f}” ({where}). Start it with a word such as {', '.join(list(FEELS)[:8])}."})
    out += mixed_voices(module)
    for i, s in enumerate(module.slides):
        asks = any(m for m in MAP_WORD.finditer(f"{s.note} {s.screen}") if not m.group(1))
        if asks and not s.maps:                       # a map is only drawn from a real place list; otherwise the designer sketches its own
            out.append({"slide": f"s{i + 1}", "kind": "map", "message": f"Slide “{s.title}” asks for a map, but has no Map: line, so the designer will draw its own sketch. "
                                                         "For a real map, add one under the heading, such as “Map: Mountain View, California · London, United Kingdom”."})
    return out


EXAMPLE = """Title: Giving Feedback That Lands
Subtitle: Manager Essentials · Module 2
Say: Welcome to module two of Manager Essentials.

## Why feedback matters
Show: Builds trust · Speeds up growth · Prevents surprises
Say: Feedback is how good teams get better.
Say: Done well, it builds trust, speeds up growth, and prevents surprises at review time.

## The SBI model
Show: Situation · Behavior · Impact
Note: three steps, left to right
Say: A simple structure helps: situation, behavior, and impact.
Say: Describe when it happened, what the person did, and the effect it had.

## Your next step
Show: Pick one piece of feedback you've been holding back
Say: Before your next one-to-one, pick one piece of feedback you've been holding back.
Say: Write it down using situation, behavior, and impact, and share it this week.
"""
