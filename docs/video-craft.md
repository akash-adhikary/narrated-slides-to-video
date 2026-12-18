# Making it feel like a video

A narrated module can look like slides with a voice, or like a video someone directed. This page lists what the Studio does to get the second, what
it does by itself, and what you control. Script lines are explained in full in [the script language](script-language.md).

## At a glance

| You want | Do this | Cost |
|---|---|---|
| A host on screen all video | `Presenter: Spotter` at the top of the script | free |
| A character in the corner, small | `Companion: Spotter` at the top | free |
| The camera to move in on something | nothing (the designer does it), or `Focus: name` | free once designed |
| A real countdown, a moving logo strip, a rising line | say so in the slide's `Note:` | a redesign of that slide |
| A stylish world map | `Map: dots: Mountain View, California · Bangalore, India` | a redesign of that slide |
| Something a little earlier or later | **Timing…** under Slides | free |
| A slide never to change again | **Lock** under Slides | free |
| An icon or illustration nobody has | **Draw an illustration** in the Media library, or ask the assistant | a few cents |
| A funnier, stickier script | ask the assistant: "make it more fun" | a few cents |
| To know how it watches | **Check it** under the slides | free |
| The Studio to fix what it found | **Improve with Claude** | shown on the button |

## The presenter

```
Title: Welcome to ThoughtSpot
Presenter: Spotter, large
```

The character stands in the bottom-right corner of every slide for the whole video. It talks on its own lines (`Spotter say: …`), and between them it reacts
to each slide's `Feel:` by itself: a laugh on a playful slide, a thinking face on a curious one, a nod on a long one. Nothing waits for a reaction.

- Size: `small`, `medium`, `large`. It always stands on the right: the character looks to the left, so it looks into the slide. The designer follows the same
  rule when it puts a character on a slide, and the review sends back one that stands on the left.
- `close-up` shows head and shoulders, larger. Use it for a character drawn as a bust; a full-body picture looks cut off.
- The slides are designed narrower, so nothing can end up under the presenter. Slides designed before you added the line may need **Update slides**.
- `Companion: Spotter` is the quiet version: small, in the corner, one reaction a slide.

The character has to be in the media library with **Speaks as** set ([characters](characters.md)).

## The camera

When a sentence is about a screenshot, a map or a chart, the designer marks it and the camera moves in while that sentence is said, then back out.
Everything else fades back so the thing stands out. To decide it yourself:

```
Say: In 2026 we were named a Leader.
Focus: Gartner banner
Say: You can read it right there.
Focus: off
```

`Focus:` uses the same names as `Show now:` and `Hide:`.

## Ready-made moving parts

The designer has four tested parts it uses when your `Note:` (or a `Map:` line) asks for them. They are drawn by the Studio, so they are always
right and the same in the preview and the video.

| Part | Ask for it like this | What it does |
|---|---|---|
| Countdown | `Note: a ten-second countdown that lands on the logo` | Ticks one number a second in a ring that empties, then lands on your logo or a tick. It carries on under the next sentences. |
| Logo strip | `Note: the customer logos in a moving strip` | Logos travel across the slide, all the same visual weight. Needs six or more `Image:` logos. |
| Rising line | `Note: a rising line with a milestone for each year` | A curve draws itself; each milestone appears on it as it is said. |
| Dot map | `Map: dots: Mountain View, California · Bangalore, India` | The world as dots; each pin lights up on its own words. Use a plain `Map:` for a street map of an address. |

## Slide changes and the background

**Settings > Motion** has both. Slides can slide across, zoom through, or fade. The living background is slow light drifting behind every slide, so no
moment of the video is frozen; choose the still one for a plainer look. Both apply the next time a module's slides are updated.

## The Studio watches before you do

After every design, the Studio plays the slides through as a viewer would and measures:

- a screen where nothing new appears for four seconds while the voice carries on
- a heading left alone on screen
- a slide that is mostly empty
- real content in the smallest type
- a screenshot too small to read
- anything the presenter would cover, and text hidden behind a card or a picture
- a `Note:` that wasn't followed (a reviewer compares the slides with what you asked for)

Claude then improves what was found, for up to two rounds, and an improvement that fails the checks is thrown away. That is why a first design costs
more than it used to: roughly $0.25 to $0.30 a slide, more for a single slide on its own.

**Check it**, under the slides, runs the measuring again at any time, free. **Improve with Claude** fixes what it lists and says what that costs first.

## Control: timing and locks

Both are under **Slides** in the review, for the slide that is showing.

- **Timing…** shows the slide's sentences word by word, with a label on the word where each thing appears. Drag a label to another word (or click
  the label, then the word) and press **Save timing**. Nothing is redesigned, it costs nothing, and it is saved as a new version you can go back from.
  Things timed by `Show now:` or `Hide:` are shown dashed: move those lines in the script.
- **Lock** keeps a slide exactly as it is. A script edit, a request or an improvement that would redesign a locked slide is refused and says which
  slide, so nothing is half done. Unlock it to change it.

## Pictures from the web

Ask the assistant: "find the official logo of Acme and put it on the customers slide", "a photo of downtown Mountain View", "the chart from this page:
https://…". It searches the web, reads the pages, looks at the pictures it finds, keeps the best one in your media library and adds it to the script.

- Every picture it keeps records where it came from (in its description), so you can credit it or check you may use it. Logos and photos belong to someone.
- It finds logos drawn inside a web page as well as picture files: those stay sharp at any size.
- Clips: only a direct MP4 or WebM file. YouTube and similar can't be downloaded; it says so.
- It never fetches anything on a private network, so it can't be used to reach this computer or the server's own systems.
- Cost: a search is a cent, and a message that uses the web is usually $0.20 to $0.40 in all.

## Illustrations

**Settings > Media library > Draw an illustration**: say what to draw ("a shield with a tick, for trust") and Claude draws it in your brand's colours,
as a picture in the library. Use it with `Image: Shield with a tick`. The assistant can do the same when a slide needs art nobody has.

## A script people remember

Ask the assistant to "make it more fun". It adds a small challenge or joke at the start, one or two light lines between the narrator and the
character, and an ending that answers the opening. Facts, names and numbers stay as they are, and it says which slides the change redesigns.

## Captions

Every video has a captions button in its player and comes with `.srt` and `.vtt` files. **Create > Captions > Always visible** prints them into the
picture, for places that play videos muted with no button. It is off unless you choose it.

## What it costs, before you press

The Studio says how many slides a step will redesign and roughly what that costs: under the script before **Update slides**, on the assistant's
card before **Apply to slides**, and on **Improve with Claude**. "Free" means no slide is redesigned.
