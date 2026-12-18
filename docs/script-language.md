# The script language

A narrated video is written as a plain-text script. It reads like notes for a presenter, but every line has a job, the way a line
of code does: some lines are **heard**, some are **seen**, some are **characters**, and some are **directions** for the slide
designer that never reach the viewer. The Studio's script box colours each line by its job, numbers the lines, and checks the
script as you type.

**In the editor:** fold a slide with the arrow beside its heading (or **Fold all slides**, ⌘⌥[ / ⌘⌥]); press ⌘F to find and replace;
start typing a keyword (`Sh…`, `Im…`) for suggestions, type after `Image:` to pick from your media library, and type `[` for delivery
markers. An error from the script check is underlined on its line.

**Writing it with another AI?** Give it [these instructions](../src/html2mp4/ai-guide.md) (Write page > How to write it > Copy
instructions). Already have a script in another layout? Paste it and press **Format as script**.

This page is the full reference. For the Studio around it (designing, versions, voices, music), see
[From script to slides](scripts.md).

- [The shape of a script](#the-shape-of-a-script)
- [Cheat sheet](#cheat-sheet)
- [The title slide](#the-title-slide)
- [Slides](#slides)
- [Heard: narration](#heard-narration)
- [Delivery: pauses, pace and tone](#delivery-pauses-pace-and-tone)
- [Seen: on-screen text](#seen-on-screen-text)
- [Seen: images](#seen-images)
- [Seen: maps and routes](#seen-maps-and-routes)
- [Characters](#characters)
- [Directions: notes, timing and voices](#directions-notes-timing-and-voices)
- [Comments](#comments)
- [How the lines become a video](#how-the-lines-become-a-video)
- [The other format: scenes](#the-other-format-scenes)
- [Errors and how to fix them](#errors-and-how-to-fix-them)
- [Style guide](#style-guide)
- [A complete example](#a-complete-example)

## The shape of a script

```
Title: Where We Work                         ← the title slide
Subtitle: A quick tour
Say: Ready for a quick tour?

## Our offices                               ← a slide: everything below it, until the next ##
Map: Mountain View, California · Bangalore, India
Say: Our headquarters is in Mountain View.
Say: Our biggest engineering hub is in Bangalore.

## How we hang out                           ← the next slide
Show: Friday demos · Way too many snacks
Say: Fridays mean demos. [pause] And snacks.
```

The rules are few:

1. **One instruction per line.** A line starts with a keyword and a colon (`Say:`, `Show:`, `Map:` …), a character's name, `##`,
   or `//`.
2. **`##` starts a slide.** Everything under it, until the next `##`, belongs to that slide. The words after `##` are the slide's
   heading.
3. **Order matters for what is heard**, not for what is seen. `Say:` lines are spoken top to bottom; `Show:`, `Image:`, `Map:` and
   `Note:` can sit anywhere in their slide (by convention, at the top).
4. **A line without a keyword continues the line above it.** Long narration can wrap onto the next line without a new `Say:`.
5. **Blank lines don't matter.** Use them to breathe.
6. Keywords are not case-sensitive (`say:` = `Say:`).

## Cheat sheet

| You write | Kind | What it does |
| --- | --- | --- |
| `Title: …` | title slide | The video's title, on the first slide. Required, once, at the top. |
| `Subtitle: …` | title slide | A smaller line under the title. Optional. |
| `## Heading` | slide | Starts a slide; the heading is shown on it. |
| `Say: …` | heard | Narration, read aloud word for word. Each sentence is one step. |
| `Feel: proud` | direction | The feeling the video, or a slide, is told with. |
| `*word*` | heard | A word the voice leans on. The stars aren't shown or read. |
| `[pause]` `[slow]` `[excited]` … | heard | How a sentence is said. Never shown, never read aloud. |
| `Show: A · B · C` | seen | Exact on-screen text, word for word. `·` separates points. |
| `- point` | seen | A bullet: one on-screen point (same as a `Show:` item). |
| `Image: name` | seen | A picture from the media library, by name. |
| `Map: place · place` | seen | A real map with the places pinned. |
| `Map: place → place` | seen | The same, with a route that draws itself between them. |
| `Map: dots: place · place` | seen | The world as glowing dots with a pin on each place, instead of a street map. |
| `Spotter say: …` | character | The character says it, in its own voice. Not printed. |
| `Spotter bubble: …` | character | Said aloud and printed in a speech bubble. |
| `Show now: name` | sequence | It appears exactly here, between the lines above and below. |
| `Hide: name` | sequence | It leaves exactly here. |
| `Highlight: name` | sequence | It comes forward, until the next `Highlight:`. |
| `Focus: name` | sequence | The camera moves in on it, until `Focus: off` or the next `Focus:`. |
| `[pause 2s]` on its own line | sequence | A silence exactly here. |
| `Spotter animate: wave` | character | The character does something between two sentences. |
| `Note: …` | direction | A hint for the slide designer. Never shown or spoken. |
| `Hold: 3` | direction | The finished slide stays up 3 seconds longer. |
| `Voice: Spotter = Puck` | direction | The voice a character uses in this script. |
| `Presenter: Spotter` | direction | At the top: the character hosts the whole video from the bottom-right corner. `small`/`medium`/`large`, `close-up`. |
| `Companion: Spotter` | direction | At the top: the character sits small in the corner of every slide it isn't on. |
| `// …` | comment | For you only. Ignored completely. |

## The title slide

```
Title: Giving Feedback That Lands
Subtitle: Manager Essentials · Module 2
Say: Welcome to module two. Let's make feedback easy.
```

- `Title:` is required and comes first. It is the first slide's big heading, the video's name, and the default module name.
- `Subtitle:` is optional, shown small above or below the title.
- `Say:` lines before the first `##` are narrated over the title slide. Without them, the title slide shows briefly in silence.

## Slides

```
## Why feedback matters
```

- `##` followed by a space, then the heading. The heading is shown on the slide, word for word, and appears as the slide's first step.
- Keep headings short (two to six words). They are also how you, the assistant and the slide list refer to the slide.
- A slide needs at least one `Say:` (or a character line) so it has something to be on screen for.
- The slide list counts the title slide as slide 1, so the first `##` is slide 2. The assistant uses the same numbering.

## Heard: narration

```
Say: Feedback is how good teams get better.
Say: Done well, it builds trust, speeds up growth, and prevents surprises.
```

- **Your words are never changed.** The narrator reads exactly what you wrote. (Only the assistant or a tone switch rewrites
  narration, and only when you ask.)
- **Each sentence is a step.** Things on the slide appear on the sentence (and the very word) that names them, so a sentence like
  "Done well, it builds trust, speeds up growth, and prevents surprises." can reveal three points one by one, on "builds trust",
  "speeds up growth" and "prevents surprises". Several sentences can sit on one `Say:` line; they are still separate steps.
- **Write for the ear**: short sentences, contractions, no "e.g.", no symbols the voice can't read. Write numbers the way they
  should sound ("twenty twenty-six", "3 in 5 people") if it matters.
- **Pronunciations** for names and acronyms are set once in the brand kit (Settings), not in the script.

## Delivery: pauses, pace and tone

Markers in square brackets direct *how* a sentence is said. They are never shown on a slide or read aloud, and changing them never
redesigns a slide.

| Marker | Effect |
| --- | --- |
| (nothing) | After `!` `?` `.` `:` `;` `—` inside a line, the Studio adds a short breath by itself (about half a second after `!` and `?`, a third after `:`), topping up what the voice leaves there. Write `[pause 0s]` there to stop it. |
| `[pause]` | One second of silence, exactly where it is written: before a line, after it, or inside it (`Ready? [pause] Here we go.`). |
| `[pause 2s]`, `[pause 0.5s]` | A silence of that length (up to 10 seconds). |
| `[beat]`, `[short pause]` | About 0.6 seconds. |
| `[long pause]` | About 1.8 seconds. |
| `[breath]` | About 0.4 seconds. |
| `[slow]` / `[slowly]`, `[slower]` | Say the sentence a little / clearly slower. |
| `[fast]` / `[quick]`, `[faster]` | Say it a little / clearly quicker. |
| `[excited]`, `[curious]`, `[warm]`, `[cheerful]`, `[playful]`, `[serious]`, `[calm]`, `[confident]`, `[thoughtful]`, `[surprised]`, `[whispers]`, `[laughs]`, `[chuckles]`, `[sighs]`, `[sarcastic]`, `[enthusiastic]`, `[energetic]`, `[friendly]`, `[dramatic]`, `[reassuring]`, `[proud]`, `[sincere]`, `[gentle]`, `[upbeat]`, `[smiling]` … | The tone of the sentence. |

**Where a pause goes.** At the start of a sentence, a pause waits *before* it; anywhere else, *after* it:

```
Say: And where are we going? [pause 1.5s]
Say: [excited] We're building the future of how businesses decide.
Say: [pause] Here's the thing.
```

**Pauses you don't write.** The narrator already pauses like a person: longer after a question (“Where next?”), a trailing
thought (“…”, a colon, a dash) or an exclamation, and takes a beat before a sentence that turns the story (“So…”, “But…”, “Now…”,
“Here's the thing…”). Write a marker only when you want something different.

**Who acts on what.** Groq, Google (Flash 3.x) and ElevenLabs' Expressive model (v3) are sent the tone as a tag in front of the line
(`[proud] …`) and a stressed word in capitals. ElevenLabs' other models get no tag: a lively tone (excited, proud, playful…) only
loosens the voice, and other tones change nothing. The voice on this computer ignores tones and `Feel:`; a stressed word is made a
little louder. Pace: the voice on this computer and ElevenLabs follow it exactly; Groq and Google are told `[slowly]` or `[quickly]`
when it differs by more than 5%. Unknown words in brackets, like `[sic]`, stay in the text as written.

## Seen: on-screen text

```
Show: Builds trust · Speeds up growth · Prevents surprises
```

or, one point per line:

```
- Builds trust
- Speeds up growth
- Prevents surprises
```

- `Show:` text appears **word for word**: the designer never rewords it. Separate points with `·` (also `•`, `|` or `;`).
- Each point appears when the narration names it, so say the same words you show (“builds trust” in the narration, “Builds trust”
  on screen). The checker warns about a point the narration never mentions.
- Without `Show:`, the designer picks the few words worth showing from your narration (and may add a short label of its own, in the
  module's tone).
- Keep points short: two to five words. A slide reads best with one to four.

## Feeling: telling it as one story

`Feel:` says how something is told: under the title lines for the whole video, under a heading for that slide. Every line that has no tone of its own is said that way.

```
Title: Welcome to ThoughtSpot
Feel: warm, a story told to one person
Say: Hi, and welcome.

## Origin
Feel: thoughtful, then proud
Say: It started with frustration.
Say: [slow] What if *everyone* who needs data could just use it?
```

- Start it with a word the voices act on: excited, curious, warm, confident, proud, serious, calm, thoughtful, playful, reassuring, dramatic, upbeat, sincere, cheerful, surprised, amazed, gentle or friendly. What follows is for people reading the script.
- `*word*` stresses a word: the voice leans on it. One a line is plenty.
- **Direct the narration**, under the script, has Claude do all this: it reads the whole script as one story, gives the video and each slide a feeling, and marks pauses, pace, stress and the odd laugh where they help. It can't change a word, and you can undo it.
- **Hear this slide** voices the slide your cursor is in with the video's own voices. The video reuses those recordings, so nothing is paid twice.
- Voices differ. Groq, Google and ElevenLabs v3 act on feelings; the voices on this computer only follow pauses, pace and stress.
- Changing how a line is said means voicing that line again. Nothing needs a redesign.

## Sequence: what shows when

Things normally appear as they are talked about. When the order matters, say it line by line:

```
## The old way and the new way
Say: This is how it used to work.
Show now: old chart
Say: It took days.

[pause 1s]
Hide: old chart
Show now: new chart
Say: And this is how it works now.
Highlight: new chart
Say: That's the whole idea.
Note: two simple charts that take turns in the same place
```

- The name is an item from `Show:`, an image from the media library, or a few words for something to draw (explain it in `Note:`). Use the same name each time.
- Moving these lines, or changing a pause, needs no redesign. A new name does, for that slide.
- For something in the middle of a sentence, split the sentence into two `Say:` lines.
- A pause straight under a `Say:` line belongs to that line; after an empty line it stands on its own.

## Seen: images

```
Image: Spotter wave
Image: Founders at the first office
```

- The name is the image's name in the media library (**Settings > Media library**). **Insert image** above the script box adds
  the line for you.
- Several `Image:` lines on one slide are fine; photos of real people and places are shown like real snapshots (white border, a
  slight tilt), never as glossy cards.
- The image is copied into the module, so the video, the module file and every version keep the exact picture they were made with.

## Seen: maps and routes

```
Map: Mountain View, California · Bangalore, India · London, United Kingdom
```

- Real places, found on OpenStreetMap and drawn as a real map with a labelled pin each. Separate places with `·`.
- Be specific: “London, United Kingdom”, a street address, or “ThoughtSpot, Mountain View, California” (a name the map doesn't know
  is pinned at the town and keeps your label).
- The map is made when the slide is designed and kept in the media library as a *map*, so it can be reused.

**Routes.** Arrows instead of dots draw a line from each place to the next:

```
## How we grew
Map: Mountain View, California → Bangalore, India → London, United Kingdom
Say: It all started in Mountain View, California.
Say: Then we crossed the world to Bangalore, India.     ← the first leg draws here
Say: And next stop, London.                              ← the second leg here
```

- `→`, `->` and `=>` all work. Each leg draws itself when the narration names the place it goes to, and a ring pops on arrival, so
  name each place in the narration, in the same order.
- With dots, the designer adds a route only when the narration is about movement or a connection (a journey, an expansion); a map
  that just says where things are stays plain.

## Characters

A character from the media library (such as the Spotter mascot) joins a slide simply by being named. No set-up line is needed.

```
Spotter say: Hi, I'm Spotter! Ask me anything.      ← heard, in his voice; nothing printed
Spotter bubble: Try "top 5 products by revenue".     ← heard AND printed in a speech bubble
Spotter animate: wave                               ← an action, between two sentences
```

| Form | Also written as | Effect |
| --- | --- | --- |
| `Name say: …` | `Name speak: …`, `Name: …`, `Name says: …` | Spoken in the character's voice. |
| `Name bubble: …` | `caption`, `print`, `write`, `type` | Spoken and printed in a speech bubble. |
| `Name animate: …` | `act`, `perform`, `Name animate wave` (no colon) | An action: `wave`, `wink`, `laugh`, `jump`, `nod`, `shake his head`, `wag his tail`, `think`; two together: `wink then jump`. |

- An action is a beat of its own: the narration waits while it plays (a wave takes about two seconds).
- Words are matched by meaning (`wiggle his tail` finds the tail wag). An action the character can't do is skipped and listed in
  the slide check, with the actions it can do.
- Character lines count as steps, like `Say:` lines, and can carry delivery markers: `Spotter say: [excited] We did it!`
- The character appears on every slide where it speaks or acts.

## Directions: notes, timing and voices

These shape the video but are never shown or spoken.

```
Note: three cards left to right, the middle one highlighted
Hold: 3
Voice: Spotter = Puck, pitch +2
```

- **`Note:`** is a hint for the slide designer: a layout, a comparison, a mood (“a before/after split”, “a big number”). Notes
  are suggestions; on-screen text comes from `Show:`, never from a note.
- **`Hold:`** keeps the finished slide up longer after its last sentence, in seconds (0 to 30). Only timing: it never redesigns.
  For every slide at once, use **Settings > Pacing**.
- **`Voice: Name = voice`** sets the voice a character uses in this script: a character voice (`Male`, the default, a natural man's voice; or the lifted `Puppy`, `Pup High`, `Buddy`,
  `Sunny`), or any narrator voice, with optional `pitch +N` (semitones) and `pace N` (0.5 to 1.6): `Voice: Spotter = Puppy, pitch +2,
  pace 1.1`. Without it, the voice set for the character in the media library is used. The narrator's own voice is chosen when you
  make the video.

## Comments

```
// TODO: check the Bangalore headcount with HR
```

A line starting with `//` is ignored completely: not shown, not spoken, not sent to the designer. Use comments for reminders and
for switching a line off while you experiment.

## How the lines become a video

1. **Parse.** The script is read into slides; each `Say:` sentence (and character line) becomes a step.
2. **Design.** Claude designs each slide from its heading, `Show:`, `Image:`, `Map:`, `Note:` and narration, so that each thing
   appears on the step (and word) that names it.
3. **Check.** Every slide is rendered and checked for overlaps, cut-off text, contrast and words that aren't in your script.
4. **Voice.** Every step is voiced, with its delivery markers; pauses come from the writing and your markers.
5. **Assemble.** Slides, voice, captions and music are recorded into the MP4. The preview player follows the same timeline.

Because each part has its own job, changes cost only what they touch: editing a sentence re-voices that sentence; changing
`Hold:` or a marker never redesigns; changing a slide's `Show:` or `Note:` redesigns only that slide.

## The other format: scenes

The Studio also reads scripts written the way many people draft them, with scenes:

```text
How to Interview Candidates
About 6 minutes. Narration with on-screen text.

Scene 1: The opening (0:00 to 0:30)
On screen: “Every hire shapes the team.”
Think back to the best colleague you've ever worked with.
```

- The first line is the title; each `Scene N: heading` is a slide.
- Every line that isn't `On screen:` or `Note:` is narration.
- `On screen:` in quotes is used word for word; without quotes it's a description the designer turns into labels.
- The time in brackets is for your reference only.

Everything else (`Image:`, `Map:`, characters, markers, `Hold:`) works the same. The assistant converts a scenes script to the `##`
format when it edits one.

## Errors and how to fix them

The status line under the box says what's wrong and where (“Line 12: …”). The common ones:

| Message | Fix |
| --- | --- |
| The script needs a title | Start with `Title: …`. |
| `Hold:` needs a number of seconds | `Hold: 3`, not `Hold: a bit`. |
| `Hold:` can be at most 30 seconds | Use a smaller number, or **Settings > Pacing**. |
| There's no voice called … | Use a listed voice name in `Voice:`. |
| Pace is a speed from 0.5 to 1.6 | `pace 1.1`, not `pace 2`. |
| Couldn't find “…” on the map | Add the city or country: “Mountain View, California”. |

**Check my script** reviews the writing itself (clarity, flow, slides that say too much) and suggests fixes you can apply in one click.

## Style guide

- **One idea per slide**, three to five sentences. Split a slide that needs more.
- **Say what you show.** The words on screen should be words the narrator says, so they appear in sync.
- **Short sentences** are easier to hear and give the slide more steps to reveal things on.
- **Open with a hook, close with a takeaway.** A question works well (“Where do we go next?”), with a `[pause]` after it if you want
  it to land.
- **Use markers sparingly.** One `[excited]` in a slide lands; five cancel each other out.
- **Directions are free.** `Note:`, `Hold:` and comments cost nothing to add or change.

## A complete example

```
Title: How We Grew
Subtitle: Our story in three cities
Say: [warm] Every company starts somewhere. Here's our story.

## Where it began
Map: Mountain View, California
Image: Founders at the first office
Say: It all started in Mountain View, California, with four people and one whiteboard.
// photo from the 2012 offsite
Hold: 2

## Going global
Map: Mountain View, California → Bangalore, India → London, United Kingdom
Say: Then we crossed the world to Bangalore, India, now our biggest engineering hub.
Say: [excited] And next stop, London, to look after customers across Europe.

## What we value
Show: Curious · Owns the work · Keeps it simple
Note: three cards, the middle one highlighted
Say: Wherever we are, we look for the same things.
Say: People who are curious, who own the work, and who keep it simple.

## Meet your guide
Spotter animate: wave
Spotter say: Hi, I'm Spotter! I'll be with you from here.
Spotter bubble: Ask me anything.
Say: [pause] So, where do we go next? [pause 1.5s]
Say: Let's find out together.
```
