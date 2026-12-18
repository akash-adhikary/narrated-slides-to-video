# From script to slides

The **Write** page turns a script into a finished slide module (the HTML that the video is made from). You write what
the narrator says and what should be on screen. Claude designs the slides in your brand, a checker renders every step
to catch problems, and you refine the result until it's right.

This page covers the script format, how the slides are designed and checked, and how to ask for changes. For making the
video afterwards, see [Getting started](getting-started.md).

## Modules and their names

Everything on the Write page happens inside a **module**, and every module has a **name**. Press **Start a new module**, type a
name, and the page opens it: the script box (starting with `Title:` filled in), the assistant, and the slides all belong to that
module. Esc or Cancel creates nothing.

- The **name** is your own label: it shows in your module list, in the page address (`#write/<id>`, so a reload, the back button
  and a bookmark all return to the same module), in file names (the downloaded HTML and module file, and the video) and at the top
  of the assistant. Numbering is up to you: **Use next number** prefixes `08 · ` after your highest number. Names are unique,
  ignoring case.
- The **video title** is the `Title:` line in the script, what viewers see on the title slide. Changing it never renames the module,
  and renaming the module never changes the script.
- Click the name in the header to **rename** it. Its address and folder stay the same, so links and history don't break.
- What you type is **saved as you go** with the module, and so is your conversation with the assistant, so closing the tab loses
  nothing and the chat is there from any browser on this Studio.

## Images: mascots, logos, photos

**Settings > Media library** holds images any module can use: your mascot, logos, product icons, office photos. Upload PNG, JPG,
WebP, GIF or SVG (or drop them on the card). Each image is cleaned on the way in: turned the right way up, hidden metadata such as a
photo's GPS location removed, very large images scaled down, and SVGs checked for scripts. Claude writes a short description of each
one (the slide designer reads it), which you can edit, along with its name and kind (mascot, logo, icon, photo, background).

**Video clips.** Upload MP4, MOV or WebM clips (up to a minute) the same way. A clip plays silently on its slide from the moment the
slide appears, in the player and in the video (the narration is the soundtrack). If the clip has someone speaking, the library
notes when; **Make a talking character** turns a clip of a character speaking into a talking character: the quiet part becomes its
idle loop, the speaking part its talking loop, with the background removed on this computer. Set **Speaks as** so it talks on its
speaker's lines (see [A second speaker](#a-second-speaker-a-mascot-that-talks)). A clip made with an AI video tool (for example a
mascot animated from its picture) is a good source.

**Real photos feel real.** Photos of your founders, offices, rooms and events (kind *photo*) are shown like snapshots a colleague
shared: large, with a white print border, a slight tilt and a soft shadow, two or three overlapping like prints on a desk, with a
short caption only when the script names who or where. No filters, glossy cards or text over them. This, more than anything, makes a
video feel made by people rather than generated.

**Maps.** A `Map:` line under a slide's heading shows real places on a real map, pinned and labelled:

```
## Where we work
Map: Mountain View, California · Bangalore, India · London, United Kingdom
Say: Our headquarters is in Mountain View, California.
```

The places are found on OpenStreetMap and the map is drawn from its map tiles (credited in its corner, as OpenStreetMap asks) when
the slide is designed; it lands in the media library as a *map*, so other slides and modules can use it too. A street address pins
the exact spot; a name the map doesn't know ("ThoughtSpot, Mountain View, California") is pinned at the town and keeps your label.
If a slide's `Note:` (or `On screen:`) asks for a map but there is no `Map:` line, the Write page says so under the script, because
without it the designer sketches a map of its own. The script assistant raises it too, and writes the `Map:` line itself instead of
asking for a map in a note. **Add a map** in the media library makes one without a script. The place names are sent to OpenStreetMap to find them.

**Routes.** Put arrows between the places and a line draws itself from one to the next, each leg as the narration reaches the place
it goes to, and a ring pops on the pin when it arrives:

```
## How we grew
Map: Mountain View, California → Bangalore, India → London, United Kingdom
Say: It all started in Mountain View, California.
Say: Then we crossed the world to Bangalore, India.        <- the first line draws here
Say: And next stop, London.                                 <- the second here
```

`→`, `->` or `=>` all work. With dots (`·`) instead, the map is drawn plainly, and the designer adds the route only when the
narration is about movement or a connection (a journey, expanding from one place to the next); a map that just says where things
are stays as it is.

**Remove background** no longer needs a box when the picture has a plain backdrop: the subject is found by itself, and the backdrop
is never mistaken for the subject.

**Using an image on a slide.** Add an `Image:` line under the slide's heading, with the image's name:

```
## Meet your AI analyst
Image: Spotter dog (talking)
Say: Hi! I'm Spotter.
```

**Showing an image on exact words.** Add `@ "words"` after the image's name and it appears as the narrator says those words:

```
Image: Bangalore office @ "our Bangalore office" · Mountain View office @ "Mountain View"
```

The words must be copied exactly from that slide's narration (the Studio tells you if they aren't).

**Several pictures at once.** In the assistant, attach as many pictures as you like (the paperclip, or paste or drop them in), type the
words each one belongs to in the box beside it, and send once. The assistant adds every picture to its slide in one go, and the slides
are redesigned once, not after each picture.

**Insert image** above the script adds that line to the slide you're writing. The designer places the image (beside the content,
never stretched, never over text) and may use one where it clearly fits, such as the mascot on the opening slide. The image is put
into the module itself, so the playable HTML, the module file and every version carry the exact image they were made with.

**Editing an image.** Open it in the library. Every edit makes a new image and keeps the original:

- **Remove background**: Claude finds the subject and a segmentation model on this computer cuts it out. The model (Segment
  Anything, about 375 MB) downloads the first time it's used. Nothing is sent anywhere except the small preview Claude looks at.
- **Bring to life** (for a character such as a mascot, on a cut-out): Claude finds the parts that can move (tail, each ear, a tongue,
  wings) and where each joins the body; the segmentation model cuts each part out; then each one moves on its own (a wagging tail,
  floppy ears, a panting tongue) and the character breathes. Its mouth also talks while the narrator speaks. The image's soft edges
  are cleaned so it sits well on light or dark slides. Download it as a GIF, or a GIF of it talking.
- **Make it talk**: Claude finds the mouth and the jaw opens and closes. On a slide the mouth moves only while the narrator is
  speaking, and rests in the pauses (in the player and in the video). Works best on a cut-out.
- **Gentle float**, **Crop** (drag a box), **Trim edges**, **Make square**, **Rotate**, **Flip**, **Shrink**, **To PNG / JPG**.
- **Download** as PNG, JPG, WebP or GIF (an animation as an animated GIF or WebP).

**With the assistant.** Attach an image (the paperclip, or paste or drop it into the chat) and say what you want: "cut the dog out
and make him talk", "crop to the logo", "put Spotter on the first and last slides". The assistant can see what you attach, makes the
edits, and shows the new images in the chat. It can't draw new pictures or change what is in one, beyond removing the background.

## Building the script with AI

You don't have to write the script yourself. Press the glowing **Build with AI** button at the bottom right of the Write page (or
**Build it with AI** above the script box) and talk it through with Claude:

- **Start from an idea.** Say what the video is about and who it's for. If the brief is thin, Claude asks a few short questions;
  if you say "just write it", it drafts straight away and tells you what it assumed. You can type or press the microphone to speak.
- **Keep tweaking.** Ask in plain words: "make it shorter", "make the opening more engaging", "add a recap slide", "slide 4 should be a
  comparison". Claude edits the script in the box and lists what changed. Slides you didn't ask about stay word for word the same, so
  they aren't redesigned. Anything you type into the box by hand is picked up on the next message.
- **Undo any change** from the card in the chat. Nothing is designed until you press **Design slides** (or **Update slides**).
- **Change the slides in the same conversation.** Once the slides are designed, the same chat changes them: words ("add a slide about
  follow-up questions") and looks ("make the second to last slide a timeline"), in one message. Claude lists what changes on a card with
  one **Apply to slides** button; the progress shows in the chat. Turn on **Apply changes to the slides automatically** to skip the
  button. Before the slides exist, Claude puts visual ideas in the script as `Note:` lines instead.
- **It only redoes what changed.** Claude edits just the slides it touches (so a reply takes seconds, not a rewrite of the whole script),
  and only those slides are redesigned, side by side. Adding or removing a slide in the middle doesn't redesign the ones after it: they
  keep their designs. A change to two slides typically takes 1 to 2 minutes and about $0.50.
- **Mix it with pasting.** Paste a structured script, open a file, or start from the example, and use the chat to improve it. The
  conversation is remembered per module in your browser (**New chat** clears it).

The chat uses your Anthropic API key. A reply costs a few cents; the panel shows the running total. The conversation and your
script are sent to Anthropic, as when designing slides.

The assistant **sees your slides**: the one in the player goes with your message, so "this is too small" is enough, and it can look at any other slide or moment, read
the exact timing, and try a timing change before making it. After a change to how up to three slides look, it compares them with what you asked. If it isn't right
the designer gets one more go, and you're told what was seen. When something can't be done it says so and offers the closest thing.

**Drop things into the chat.** Pictures, SVG logos and short clips (MP4, MOV) go to your media library and the assistant sees them. A PDF, Word, PowerPoint (.docx, .pptx) or text
file is read, up to about 20 pages: say "write a script from this". A scanned PDF has no words to read, so drop pictures of its pages instead. What you drop is sent to Claude with your message.

## Writing a script

The full reference, with every line type, marker and a cheat sheet, is [The script language](script-language.md).

Two formats are accepted. The Studio detects which one you used.

### Scenes

The format most people write naturally. The first line is the title; each `Scene` is one slide.

```text
One micro-learning: How to Interview Candidates
About 6 minutes. Narration with on-screen text.

Scene 1: The opening (0:00 to 0:30)
On screen: “Every hire shapes the team.”
Think back to the best colleague you've ever worked with. What was it about them
that made you believe they were the best? Our job is to find people like that.

Scene 2: What we're looking for (0:30 to 1:30)
On screen: four labels appear in turn: Curious. Owns the work. Persevering.
Our leaders told us that strong candidates share several traits. They're curious…
```

- **The narration** is every line under a scene that isn't `On screen:` or `Note:`. It's split into sentences, and each
  sentence is one step that things can appear on.
- **`On screen:`** says what should be shown. Text in quotes is used word for word. Anything else is a description
  that Claude turns into short labels.
- **`Note:`** is an optional design hint, such as `Note: three cards, left to right`.
- **`Hold:`** is optional timing, such as `Hold: 3`: see [Time on each slide](#time-on-each-slide).
- The time in brackets is your intended timing. It isn't enforced; it only helps when you refer to a moment in feedback.

### Time on each slide

After a slide's last sentence the finished slide stays up briefly, then the next one appears. If the last graphic goes by too
quickly, give it more time in either of two ways:

- **For one slide**, add a `Hold:` line under its heading: `Hold: 3` keeps the finished slide up 3 seconds longer (0 to 30;
  `Hold: 0` means no extra time). It applies to the preview player and to the video. Because it is only timing, changing it
  never redesigns anything and doesn't use Claude. You can ask the assistant: "give slide 4 more time at the end".
- **For every slide**, choose **Settings > Pacing**: Standard, Comfortable (about 1.5 seconds more) or Relaxed (about 3 seconds
  more). It applies to the preview player, downloads and new videos, with no redesign. A slide's own `Hold:` wins over it.

If the graphic would simply be better appearing earlier in the sentence, that is a change to how the slide looks: ask for it in the
chat or in "Ask for a change".

### Writing tone

**Settings > Writing tone** sets how the assistant writes: **Professional**, **Friendly**, **Chill startup** (relaxed and
conversational, informal but crisp: the default), **Witty**, **Sassy** or **Inspiring**. Add **house style** notes for the words
your team uses or avoids.

Each module has a **Tone** menu next to **Build it with AI**. When a module with slides opens, the other tones are written ahead
from your script in the background (about half a minute, a few cents of Claude), so switching is one click: the script changes to
that tone and **Update slides** puts it in the video. Only the narration changes; every slide, title, on-screen text, image, map and
fact stays, with the same number of lines per slide (a version that changes any of these is not used). Your own version is kept as
the tone it was written in, so you can always switch back. **Rewrite** writes one tone again from scratch. Editing the script by
hand starts afresh: the tones are written again from your edited script.

Every tone stays on the topic: the fun comes from the subject itself, with at most one joke or aside per slide, so Witty and Sassy
are engaging without wandering off. The slide designer uses the tone only for the few words it adds itself (an eyebrow label or a
short heading).

### Pauses, pace and tone

The narrator reads like a person: a question, an exclamation or a trailing thought (“…”, a colon) gets a longer beat after it than
a plain statement, so “Where do we go next?” lands before the answer. To direct the delivery yourself, write a marker in square
brackets inside the narration. Markers are never shown on the slides or read aloud, and changing them never redesigns anything.

| Marker | What it does |
| --- | --- |
| `[pause]`, `[pause 2s]` | A moment of silence exactly where you write it: before a line, after it, or inside it (`Ready? [pause 2s] Here we go.`). Also `[beat]` (short) and `[long pause]`. |
| `[slow]`, `[slower]`, `[fast]` | Say this sentence more slowly or quickly. |
| `[excited]`, `[curious]`, `[warm]`, `[serious]`, `[whispers]`, `[laughs]`… | The tone of this sentence. ElevenLabs voices act on it (fully with the Expressive model); the voice on this computer ignores it. |

    And where are we going? [pause 1.5s]
    [excited] We're building the future of how businesses make decisions.

Square brackets that aren't a marker, like `[sic]`, stay in the text as written.

### Voices

**Settings > Voice** chooses the default narrator. With an ElevenLabs API key saved there, an ElevenLabs voice (Jessica: bright,
warm and upbeat) narrates by default, with natural inflection; each sentence is sent with the sentences around it, so the delivery
flows like one read-through. The model can be **Natural** (most lifelike), **Expressive** (most emotional range, acts on tone
markers) or **Fast** (half the credits). A Gemini API key (Google AI Studio) adds Google's 30 voices; with Flash 3.8 they act on
tone markers too. A Groq key adds Canopy Labs' Orpheus voices (six expressive English voices; accept their terms once in Groq's playground).
With several keys saved, the default narrator is Groq (its expressive Orpheus voices have the most generous free allowance: about 100 requests a day, roughly two modules, against Gemini's 10), then ElevenLabs, then Google, then the voice on this computer. Choose any voice in Settings to make it the default instead. Without a key, or if ElevenLabs can't be reached or the month's credits run out, the voice
on this computer (Kokoro) is used, so a video is never stuck. (With a Groq key, a voice that runs out is replaced by a Groq voice of the same gender first, for the narrator and the characters alike.) Each sentence is voiced once and kept, so replaying, re-rendering or
changing the music costs nothing; editing a sentence voices only that sentence again.

Each engine takes its direction differently, and the Studio speaks to each in its own way. ElevenLabs gets every sentence with the
ones before and after it. Google reads several slides as one passage (your tone markers stay on their sentences), which is what
makes it sound like its Listen sample rather than a list of separate lines; the passage is then cut back into sentences so the slide
still reveals on cue. Groq takes short pieces with bracketed directions, and the voice on this computer acts on pace only.

### A character that talks and acts (Spotter)

A character from the media library, such as the Spotter mascot, can speak and act alongside the narrator. You don't set anything up in
the script: use the character's name and it appears, on every slide where it speaks or acts. Three kinds of line, each on its own line
where narration could go:

```
Spotter say: Hi, I'm Spotter! I'll be with you the whole way.      <- he says it aloud, in his own voice. Nothing is printed.
Spotter bubble: Ask me anything.                                    <- he says it aloud AND it is printed in a speech bubble.
Spotter animate: wave                                               <- he does something between two sentences.
```

- **`say`** (also `speak`, or just `Spotter: …`) is the normal way. His words are heard, never shown.
- **`bubble`** (also `caption`, `print`, `write`) is for when you want the words on screen as well.
- **`animate`** (also `act`, `perform`) takes plain words: `wave`, `wink`, `laugh`, `jump`, `nod`, `shake his head`, `wag his tail`, `think`.
  Two together work too: `wink then jump`. The words are matched by meaning, so `wiggle his tail` finds the tail wag. An animation
  Spotter can't do is skipped and listed in the slide check, which also tells you what he can do.
- With the colon after the name (`Spotter: animate wave`) or without it (`Spotter animate wave`), either works.

An action is a beat of its own: the narration pauses while it plays (a wave takes about two seconds), then carries on. An action
at the start of a slide opens the slide with Spotter. The preview player and the video follow exactly the same timing.

**For one video,** the **Characters** section of the Create video page (under the narrator) lists everyone who speaks besides the
narrator, with their voice in this module: pick another voice or pitch there, and **Listen**. It applies to that video only;
**Make it Spotter's voice everywhere** saves it as the character's voice instead.

**Voices.** A character speaks with the voice set for it in **Settings > Media library > its picture > Voice** (Male by default: a natural
man's voice on this computer, as recorded; Puppy, Pup High, Buddy and Sunny are lifted, playful ones; **Listen** plays a sample). Any
narrator voice can be chosen there too (ElevenLabs, Google, Groq or the ones on this computer, for the keys you've saved, including a
voice you cloned in ElevenLabs), with a pitch beside it: natural, a little higher, playful, cartoon or a little lower. To use a
different one in one script, add `Voice: Spotter = Buddy`, or adjust it: `Voice: Spotter = Puppy, pitch +2, pace 1.1`. Lifting the pitch
also makes the voice sound smaller and younger, like a cartoon; leave it at natural for a grown-up voice. The narrator's voice is still chosen on the Create page.

**What he can do** is shown in the same place: clips of him (wave, wink…), plus built-in motions of his picture that need no video:
`jump`, `hop`, `nod`, `shake`, `bounce`, `wiggle` and `spin`. See [Characters](characters.md) to make your own.

### Say / Show

A more explicit format, useful when you want control over each sentence and each on-screen point.

```text
Title: Giving Feedback That Lands
Subtitle: Manager Essentials · Module 2
Say: Welcome to module two.                   ← narration for the title slide

## Why feedback matters
Show: Builds trust · Speeds up growth · Prevents surprises
Say: Feedback is how good teams get better.
Say: Done well, it builds trust, speeds up growth, and prevents surprises.
```

`Show:` lists exact on-screen points, separated by `·`, or use lines starting with `- `. A line that doesn't start with a
marker continues the line above it. Lines starting with `//` are comments.

### Your narration is never rewritten

The narrator reads your sentences exactly as written. Claude only designs the visuals. If something in the script is
wrong, fix it in the script and the slides follow. Use **Check my script** to get suggestions (see below) rather than
asking for wording changes in the feedback box.

## Checking your script

**Check my script** asks Claude to look for real problems only: typos, lines a new employee wouldn't understand,
wording that could read as a promise or commitment, and words a text-to-speech voice may say wrongly. Nothing changes
unless you accept it:

- **Typos, clearer wording and careful wording** show the original and the replacement. *Accept* edits your script.
- **Pronunciation** suggestions, such as "R&D" → "R and D", go to your pronunciation list. The voice says the spoken
  form; the slides and captions keep the written form.

## Designing the slides

**Design slides** sends your script, your brand kit and the design rules to Claude. A six-slide module typically takes
2 to 4 minutes and about $0.60 of Claude usage. You can leave the page while it works.

Claude designs each slide as HTML and CSS using a small kit of building blocks, and decides what appears with which
sentence. For sentences that name several things in turn, each item appears on the word that names it
("curious… ownership… perseverance"). This uses the voice's real word timings in the video.

### What you see while it works

The progress card shows the stage (Plan, Write, Check, Fix, Review) and three live views of what Claude is doing:

- **Claude is thinking** shows a running summary of its reasoning, such as how it's sizing the cards or how it plans to
  handle a quote. It is a summary written by Claude, not a transcript.
- **What's happening** lists each step with a time: which slide Claude has started and how it plans to lay it out, what the
  checker found (the actual problems, in plain words), which slides are being fixed, and what the design review said.
- **Time left** is only shown once it can be estimated. While Claude is planning the layouts (usually 1 to 3 minutes) nothing
  can be measured, so the card says so rather than guessing.

**Design quality** in Settings chooses how much care Claude takes. *Balanced* (the default) takes 2 to 4 minutes for six slides
and costs about $0.60. *Thorough* takes 4 to 5 minutes and about $0.90, and tends to add more illustration and detail.

### Motion and layouts

Slides are designed to move like a video, not a slide deck. Claude draws on a fixed motion kit, so what you see in the review
player is what the video shows:

- **Entrances**: things rise, pop, slide in from a side, zoom, blur in or wipe across, on the word that names them.
- **Drawing**: icons, outlines, underlines, diagram lines and arrows trace themselves in. Numbers can count up.
- **Emphasis and flow**: a highlight sweeps under a key phrase, a card glows as it appears, and arrows appear between steps.
- **Ambient motion**: illustrations float gently, a ring or badge breathes, dashes travel along a path to show direction, and a soft
  light drifts behind every slide.

Claude also chooses from a catalogue of layouts (big statement with an illustration, flow, timeline, cycle, hub and spoke, this
versus that, stat callout, quote, checklist, levels, spotlight, cards) and varies them across the module. If you'd like a plainer
look, set **Settings > Motion** to *Calm*: entrances and slide changes only, nothing that loops. You can still ask for more or less
in the feedback box, for example "make slide 3 a flow instead of cards".

### The checker

Before you see anything, every narration step of every slide is rendered in a browser and measured. Anything that fails
goes back to Claude with a screenshot, for up to two rounds of fixes:

| Check | What it catches |
|---|---|
| Fit | Text that spills out of its box or is cut off |
| Overlap | Text or boxes that cover each other at any step |
| Bounds | Content outside the slide margins or over the footer |
| Type scale | Any font size outside the fixed scale (96, 64, 44, 28, 22, 16 px), so every slide looks uniform |
| Contrast | Text that is hard to read against its background (4.5:1, or 3:1 for large text) |
| Rules | Scripts, outside links, images, animation, or banned terms in a design |
| Narration | Slides that don't show anything with their first sentence, or cues that aren't in the sentence |
| Wording | On-screen words that don't appear in your script. This is a note, not an error, because labels are often shortened |

A design review then looks at screenshots of the finished slides for hierarchy, spacing, alignment and brand-rule
violations, and fixes the clear defects. What remains after that is shown as notes under the preview.

### Quick layout

If you don't have an API key, or want a fast draft, **Quick layout** builds a simple, consistent module without AI:
a title, then your on-screen points as cards. It's checked the same way. You can upgrade it later with
**Design with Claude**.

## Reviewing and refining

The preview plays the module exactly as the video will show it. Use ‹ › or the slide list to step through, and click a
slide to see it fully revealed.

**Ask for a change** in plain language, for the whole module or one slide:

- "Make the cards on this slide larger."
- "Replace the checklist with four numbered cards."
- "At 2:51 the boxes overlap." Times refer to the finished video; the Studio matches them to a slide.

Only the slides you name are redesigned. Each change is checked the same way and saved as a new **version**.

**Add a new slide** from the same box: under *Add a new slide*, choose where it goes (after the title, after a slide, or
*I'll say where* and write the place in the box: "After slide 4, a slide on…"), then say what it should be about. Claude writes
the slide into the script in the module's writing tone, flowing from the slide before it, and designs only the new slide; no other
slide is touched. The new lines appear in the script above, where you can edit them like any other.

### Versions

A version is the whole module at one moment: its script, its slides and the checker's results together. The version chip in the
module header (for example **Version 4 · current**) opens the history. Pick an earlier version and the page shows it whole: that
version's script in the script box, its slides in the preview, and a banner saying which version you are looking at. It is
read-only: the script box, Design, the assistant and "make the video" are switched off until you go back.

- **Back to current** returns you to where you were. Nothing is lost, and a script draft you hadn't designed yet is waiting
  (history lists it as **Draft**).
- **Restore this version** makes that version current again by saving it as a new version, so the history only ever grows.
- **Share** (also in the header) exports the version you are viewing; "with history" always includes all of them.
- **Name a version** ("Sent to legal") with the box at the bottom of the history; the name shows in bold, the note stays under it, and it
  travels in the module file. A small icon on each row says where it came from: designed with Claude, quick layout, script
  edited, the assistant, restored or imported.
- **Compare with current** (in the banner) shows, side by side, which slides are changed, removed or added since that version and the
  script line by line (lines only in the older version in red, only in the current one in green).
- **Take this slide back** (in Compare) brings one slide, its words and its saved design, back from the older version as a new
  version. Nothing else changes and Claude isn't used, so it's instant and free. It needs a designed module (not a quick layout) and
  no script changes waiting to be designed; a slide that was deleted returns where it used to be.
- Every version has an address: `#write/<id>/v2`. The Back button undoes a version switch, and a link or reload opens that exact version.

**Editing the script** and clicking **Update slides** redesigns only the slides whose text changed. The others stay
exactly as they were.

When you're happy, **Use these slides to make the video** moves the module to the Create video page.

## The player

The review player is part of the module file itself, so it behaves the same in the Studio and in a file you share.

- **Play** narrates with your browser's own text-to-speech voice, one sentence at a time. Choose the voice and speed (0.75× to 1.5×).
  Things appear on the words that name them. This is a *preview*: the video uses the studio voice, so timing differs slightly.
- **Studio voice** (in the Studio only) plays the video's own voices once they have been made (a video was created and the sentences
  haven't changed). Until then it uses a voice on this computer, of the same gender, in place of a paid one (ElevenLabs, Google, Groq),
  so listening while you write never uses up your allowance. It turns on by itself for a page with characters. The first time takes a little while to prepare, with progress shown; after that it's instant, even after the Studio is restarted. If it's interrupted,
  the player says so, reconnects and carries on from the same sentence.
- **Full screen** (⤢, or press F; Esc to leave) hides the controls when you stop moving the mouse. **Open large** opens the player in
  its own browser tab. **CC** shows captions. Space plays and pauses, the arrow keys step, and you can click the progress bar to jump.

## Video packages

Every video is saved in its own folder in **Narrated Videos**, with everything needed to watch it, share it and make it again:

```text
Where We Work/
  Where We Work.mp4           the video
  Where We Work.srt / .vtt    captions
  Where We Work.html          the playable module (any browser; images included)
  Where We Work.h2m.json      the module file: script, slides and every version (videos made from the Write page)
  script.txt                  the script, in the script language
  video.json                  how it was made: voice, music and level, quality, pacing, Studio version, date
  narration/                  each sentence's voice clip and word timings
  music/                      your own music track, if you used one
  README.txt                  what each file is
```

**Package (.zip)** under a finished video downloads the whole folder as one file to send. **Open a package folder** (or **Open a
.zip**) on the Create video page brings it back on any computer: the module joins your modules on the Write page, its voice clips go
back into the Studio's voice cache, and the voice, music and quality it was made with are selected. Making it again uses no voice
service at all, and you can try another voice or music on it from there.

## Usage

**Settings > Usage** shows what each AI service has left and when it resets, in your own time:

- **Groq**: requests left today (Groq reports this with every answer; they come back one by one through the day).
- **ElevenLabs**: characters left this month, the reset date and about how many minutes of narration that is (asked live).
- **Google (Gemini)**: Google doesn't report what's left, so the Studio counts its own requests per day (one reads about a minute and a half of narration) and
  shows when the free quota resets, at midnight Pacific time; if Google says the day's allowance is used up, it shows that.
- **Claude (Anthropic)**: what this Studio has spent today and this month, added up from each call. Anthropic doesn't show a key's
  balance to apps: your credit balance is at console.anthropic.com.

## Sharing a module

**Download HTML** saves the current version as one file that works offline in any browser: the fonts are embedded (the one network
request is to fetch Google Fonts the first time, if your style uses them). Send it to a colleague to review. They press Play and
hear the narration.

Two ways to use a file that comes back:

- **Open a module file (.html)** on the Write page brings it back as an editable project, with its script and slide designs, so you
  can keep refining it with Claude. If the file was changed by hand outside the Studio, you're told: later redesigns start from the
  Studio's own version of the slides, not your hand edits.
- **A narrated HTML module made elsewhere** (for example one Claude wrote in a chat, with a `scenes` narration list and a `stage`)
  also opens with **Open a module file**. Its slides are kept exactly as they are, and the script (title, each slide's heading, the
  narration sentences) is rebuilt from the page, so you can read it, change it and make a video. The page's own controls are replaced
  by the Studio's player (Studio voice, captions, step buttons and the slides list); the slides and their animations are untouched,
  and a page without a player of that kind is kept exactly as it is. Changing the script later replaces
  those slides with a new design (the original stays in History). The file's own look is only kept while you leave the script alone.
- **Create video** converts any module file exactly as it is, hand edits included.

### The module file

**Share > Module file** saves the whole module as one text file, `Title.h2m.json`: the script, every slide's design, the finished
page, the pronunciations it uses and the brand colours and fonts it was made with. Send it to a colleague and they open it with
**Open a module file** on the Write page; they get the same script and slides, editable, without needing your computer.
**Module file with history** includes every version, so they open it with the full history and the same version current.

**View as YAML** shows the same data as text you can read, copy or download (`.h2m.yaml`). Either form opens in the Studio, so a
YAML file can be edited by hand. The file carries a checksum: if it doesn't match when opened (you edited it), you're told, and the
file is still opened, with the script in the file as the one that counts. An undesigned script exports and opens too.

Files from a newer Studio are refused with a message to update. The brand in a file is a record of how it was made; opening a file
never changes your own brand or overwrites your pronunciations (only words you don't have yet are added).

## Your brand

Open **Settings** to set the look of every module. A fresh install starts with the bundled ThoughtSpot brand (colours, logos,
rules and the Geist fonts), so slides are on-brand straight away; importing your own kit replaces it, and Reset brings it back.

- **Brand kit.** Drop in a brand folder or `.zip`, a guidelines PDF, logos, font files, or a module you've made before.
  Claude reads the guidelines and proposes the colours, dark and light slide styles, typefaces, logos and design rules,
  which you review before anything is applied. Font files are embedded in each module, so the slides use your exact
  typefaces even offline. The module you import is kept as a style reference, so new slides match its look.
- **Words and pronunciation.** Pronunciations apply to every video. Banned terms are checked in every design.
- **Anthropic API key.** Needed to design slides, check scripts and read guidelines. It is stored only on your computer.

## What is sent to Anthropic

Designing, checking a script and reading brand guidelines send their text to Anthropic's API: the script, the brand
rules and, for style reference, a trimmed copy of one module with its images and fonts removed. Screenshots of slides
are sent for fixes and the design review. Nothing is sent when you make a video, and nothing is kept by this tool outside
your computer.

## Where things are saved

Modules are saved in `~/Downloads/Narrated Videos/Modules/<name>/`: the current `module.html`, your `script.txt`, and a
`versions/` folder with every saved version. You can open `module.html` in any browser, or convert it with
`html2mp4 module.html`.
