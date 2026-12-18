# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org).

## [Unreleased]

### Added
- **Try every voice on one script:** `python -m html2mp4.voicetrial script.txt -o folder --run kokoro,groq,…` voices a script in each engine, sound only (no slides, no frames), and writes a page that plays them one after another. A step never changes engine and never uses a paid backup key; it counts what it sends and stops at its limit ([docs](docs/cli.md)).
- **A note when voices are mixed:** a `Voice:` line that gives a character a voice made on this computer while the narrator is an online voice is pointed out under the script and beside the character on the Create video page, with what to choose instead.
- **The assistant can use the web.** Ask it for a picture, a logo, a short clip or a fact, and it searches, reads pages, looks at the pictures it finds and keeps the right one in your media library, with where it came from. It finds logos drawn in a page (the sharp kind) as well as pictures, and says what it kept and where from. Nothing on a private network is fetched. A web search costs a cent; a message that uses the web usually $0.20 to $0.40 in all.
- **Make a copy** of a module (Write > Your modules): its script, slides and every version, to try something without touching the original.
- **Your modules** shows the newest six, with **View more** and a search by name or title.
- **`Presenter: Spotter`** at the top of a script makes a character the host of the whole video: large in the bottom-right corner of every slide (`small`, `medium`, `large`), talking on its lines and reacting to each slide's mood, with its laugh, its thinking face or a nod. Nothing waits for a reaction.
- **A living background:** slow light and drifting specks behind every slide, so no moment looks frozen (Settings > Motion to turn it off).
- **Ready-made moving parts** the designer uses from your `Note:`: a countdown that ticks and lands on the logo, a moving strip of logos, a rising line with milestones, and a world map of dots (`Map: dots: Mountain View, California · Bangalore, India`).
- **Timing by hand:** under Slides, **Timing** shows the words of a slide with what appears at each; drag a label to another word. Free.
- **Lock a slide** you like, and nothing redesigns it until you unlock it.
- **Draw an illustration** (Media library, or ask the assistant): Claude draws it in your brand's colours, for a few cents.
- **The assistant can make a script more fun:** a hook, a light joke, and an ending that answers the opening.
- **What it costs, before you press:** updating, applying and improving now say how many slides will be redesigned and roughly what that costs.
- **The Studio watches the slides before you do.** A new design is checked the way a viewer sees it: a screen that sits still while the voice carries on, a heading left alone, a mostly empty slide, real content in the smallest type, a screenshot too small to read, and a `Note:` that wasn't followed. Claude then improves what was found, for up to two rounds. On the Welcome module the still time it measures went from 64 seconds to 0. **Check it** under the slides runs the same check on any module for free, and **Improve with Claude** fixes what it finds.
- **A camera.** `Focus: name` in a script moves in on that thing until `Focus: off`; the designer can also mark a screenshot, map or chart so the camera moves in while its sentence is said.
- **Slides change with a movement** (slide across, zoom through, or the old fade): Settings > Motion.
- **`Companion: Spotter`** at the top of a script keeps a character small in the corner of every slide it isn't already on, reacting once a slide. Nothing waits for it.
- **Captions printed into the video** (Create > Captions > Always visible), for places that play videos muted.
- **Search and folding in the media library.** Settings > Media library can be folded away, its groups (characters, photos, logos, each pack) fold on their own, and a search finds things by name, company, type or description. **Insert image** has the same search.
- **Two fallback Google keys** (Settings > Voice), from projects with billing on. They take over in order when the first key has nothing left today, with the same voice, under one monthly limit. A key on the free plan is recognised when it is saved, and Usage shows what they have cost.
- **Picture packs** ([docs](docs/packs.md)): a shared folder of pictures, such as customer logos, that the Studio adds to the media library by itself. The assistant lists them compactly, so a big pack doesn't crowd out your own pictures.
- **Drop documents and clips into the assistant:** PDF, Word, PowerPoint and text files are read, so it can write a script from them, and video clips go to the media library. A file it can't use is named, with the reason.
- **The assistant sees SVG logos**, on a light and a dark background.
- **A backup Groq key** (Settings > Voice), for a paid account. It takes over only when the first key has nothing left, with the same voice, so a video isn't interrupted. It has its own monthly limit ($5 to start with), and Usage shows what it has cost.
- **Groq's one-time voice terms are checked when a key is saved or tested.** If they still have to be accepted, the page says so and links to the right place.

### Changed
- **Online voices are used as they read the line.** Groq, ElevenLabs and Google pause at their own punctuation and lift a question by themselves, so the Studio no longer adds, stretches or trims pauses inside their lines; only a `[pause]` you write is added, and dead silence at the start and end of a clip is trimmed. The voice on this computer, which runs sentences together, still gets a short breath after `.` `!` `?`, placed between the words.
- **A character's default voice is a natural man's voice** (`Male`: Michael, on this computer, not lifted). Puppy and the other lifted voices are still there to choose.
- **Captions read as thoughts:** each is up for at least a second and no faster than 20 letters a second, timed to the words, with line breaks at punctuation; a character's caption starts with its name when it takes over.
- **Shorter waits:** a slide change is about 1.2 s (the wait for the last picture runs inside it), and the video ends 1 s after the last word instead of 1.6.
- **A `[pause]` written at the end of a line never shortens the pause the narrator takes there anyway.**
- A video asked for again after an update is made again, not handed back as already made.
- **The sound mix:** every line is brought to the same loudness before mixing, whichever voice or service said it (a character no longer sits above or below the narrator, and the voice on this computer is as loud as the online ones). The voice and the music each get one measured gain, and the whole lands at -16 LUFS without being squashed.
- **With music, the music is heard first:** the first word comes 0.9 s later, with the first slide already up.
- **The ending:** the music leaves over the last 2 seconds instead of swelling and being cut, and the picture fades to the slide's background colour.
- **In a pause, the music comes up at one even rate** and is fully down again on the next word.
- **What a character does no longer needs a redesign.** Adding, moving or removing an action (wink, spin, wave) is free and quick; only a character new to a slide is.
- **`Voice: Spotter = same, pitch +2, pace 1.1`** changes a character's own voice a little. The assistant uses it, instead of swapping the voice for another one.

### Fixed
- **A pause the Studio added could cut into a word** ("Hey you!" clipped, "much;" split in two, a pause a word late). Pauses now go only where the voice itself left a silence, or, for the voice on this computer, between two words, eased in and out.
- **A small click at the start or end of a recording no longer stops the silence there being trimmed** (a line came in 0.4 s late). Saved recordings are put right when next used, without voicing them again.
- The assistant no longer spends a second call asking itself for a `Map:` line when the note was about something else (a `Feel:` the voices can't act on).
- **Safer web fetching** (found by checking the live server): the web assistant now connects only to the address it checked, so a name that changes between the check and the connection can't reach the server's own network; and a library file opened by itself can never run a script.
- **New pictures in a large library were invisible to the slide designer.** It saw only the first 40 items, so a logo or photo added later was left out and its name drawn instead. A picture the script names is now always given to it directly, the newest pictures are always listed, and a slide missing a picture its script asks for is sent back.
- **Never two of the same character on screen at once.** The player and the video keep only the largest picture of a character, in existing modules too, and the checker sends back a slide designed with two.
- **A character always stands on the right, looking into the slide.** On the left it had its back to the content. The corner companion moves over in existing modules too, the next time a video is made.
- **The camera never freezes on a shot:** it drifts slowly while it is looked at, and is back on the whole slide after about five seconds, however long the sentence.
- **Empty slides are caught properly:** a slide that stays nearly bare for more than seven seconds is sent back even if it fills up later, and only what can really be seen counts.
- **An improvement that watches worse than the slide it replaces is thrown away.**
- Text hidden behind a card or a picture is now found by the checker.
- A character that spoke on the title slide without an action was cut off in the top-left corner.
- **The assistant could say "no redesign needed" when there was one.** The card under its reply now says which slides Apply will redesign, worked out from the script itself.
- **Several things shown or hidden in a row** now go almost together, instead of half a second apart each.
- **Something tied to words later in a sentence could appear too early.** "Over a thousand customers, and a product line…" showed the products with the number, then nothing for seconds. When a sentence already shows something as it starts, the rest now waits for its words. A sentence with a single graphic still shows it at once.
- **Some Groq sentences stuttered, as if the line was breaking up.** Groq sometimes sends a recording with up to half of its sound replaced by silence, in small pieces. Every recording is now checked and a damaged one is asked for again; damaged ones saved earlier are voiced again the next time they're needed.
- **A sentence could come back from an online voice so soft that it was lost under the music.** Sentences are now at an even loudness, keeping the small differences a feeling makes.

## [0.6.0] - 2026-12-17

### Added
- **Direct the narration.** Claude reads the whole script as one story and marks how to tell it: a feeling for the video and each slide (`Feel:`), pauses, pace, a stressed word (`*word*`) and the odd laugh where it fits. The marks go into the script, where they can be changed or undone; every line is compared with the original, so no word changes.
- **`Feel:` lines.** The feeling of the whole video, or of one slide. Every line without a tone of its own is said that way.
- **`*word*`** stresses a word, in every voice.
- **Hear this slide**, in the video's own voices, before making the video. The recordings are reused.

### Changed
- **Groq reads a slide's short sentences together** where they fit in one request, so the thought carries across them instead of starting afresh at every full stop. It also uses fewer requests.

## [0.5.0] - 2026-12-17

The highlights, in plain words, are in the Studio's **What's new** (src/html2mp4/whatsnew.json).

### Fixed
- **"Ready? [pause 2s] …" sounded cut off.** The whole line was read in one breath and the silence put in afterwards. A finished sentence before a pause is now voiced by itself (Google voices still read it as one, to save requests).
- **Spotter's movement was choppy.** His pictures now play 30 a second, each one different, and his mouth travels through neighbouring pictures instead of jumping. At rest his mouth stays shut.
- **A pause in the middle of a line was moved to its end.** `Ready? [pause 2s] Here we go.` waited after "go". The voice now waits exactly where the pause is written, in the video, the Studio voice and the browser's voice, with the mouth, captions and music waiting too. Modules already made get it without a redesign. `[pause]]`, with a bracket too many, no longer leaves a `]` in the narration.
- **A character's mouth could do the opposite of its voice.** Until a character made from a clip had been measured, the openness of its mouth in each frame was a guess; a module from another computer could also get this computer's numbers for different pictures. Each page's own pictures are now measured, once, and never guessed. In the Write player the mouth now follows the Studio voice as well.
- **A module exported with its history couldn't be opened again** when it was over 60 MB. The limit is now 1 GB.
- **Create video said "You already made this version" right after a preview.** The check that recognises a video already made also matched the 10-second preview with the same settings, so the full video couldn't be made. Only full videos count now.
- **A talking character showed two tails and a flickering outline.** Talking drew the talking loop as a second layer over the resting loop, which stayed visible underneath, so a cut-out character showed both at once. The picture now switches rows instead (one layer), in the player and in the video; pages made before are brought up to date when previewed or made into a video.
- **Spotter sounded female in the Write player.** With the browser's voice, a character's lines were the narrator's voice pitched up 40%, which sounds female. A character now gets a browser voice of its own gender (taken from its real voice: Groq, Google, ElevenLabs including clones, or the voices on this computer), different from the narrator's, lifted only slightly. The Studio voice and the video always used the character's real voice.
- **A character on the title slide wasn't shown.** The title slide is built by the Studio, not designed, and it never placed characters: Spotter's lines in the title part were heard over an empty title slide and his actions were skipped. A character that speaks or acts there now stands beside the title, with its actions. The slide check also now flags any slide where a character speaks or acts without being shown, so the designer fixes it.
- **When the chosen voice can't be used, the video now says so.** If a voice service is out of its allowance (Google's free daily limit, ElevenLabs credits) the video is made with the voice on this computer; that warning was recorded but never shown. It now appears in red above the finished video and the preview.
- **Google voices sounded flat and robotic in videos, though the Listen sample didn't.** The video sent Google one sentence at a time with nothing around it, so each started afresh in the same "first line" voice, and the pieces were joined with fixed gaps. Each slide is now voiced as one passage, so the delivery follows the thought across its sentences (as in the sample), then cut back into sentences at clear breaks asked for between them; the cuts are checked, and a slide that can't be cut cleanly is voiced sentence by sentence. It also uses several times fewer Google requests. Pauses now also take a beat before the story turns ("So…", "But…", "Here's the thing…"), in the video and the player.
- **Google voices had a burst of noise at the end of every sentence.** The newer Gemini voice models send a complete WAV file, ending in a Content Credentials (C2PA) block that labels the audio as AI-made; it was being read as sound (about 0.2 s of loud noise, plus a tiny click at the start). The file is now read properly, and clips made before the fix are voiced again.
- A character's voice could be lost by closing its window, because the Save button was at the bottom. Choosing a voice or pitch now saves it straight away, with a **Save voice** button beside **Listen** that shows ✓ Saved.
- Witty and Sassy writing sometimes wandered off the topic for a joke. Every tone now stays on the point: the humour comes from the subject, at most one joke or aside per slide.
- **A talking character no longer jolts when it starts or stops speaking.** Its talking loop is now taken from where its head stays near its resting pose and moves least (Spotter's head swung about 20 px and sat 8 px away from the idle pose; now about 4 px and 1 px), at 20 frames a second instead of 12, with a gentler change between the loops. Spotter has been remade this way, keeping his actions and voice; the example in `examples/characters` is updated. Any character made from a clip can be remade (`media.remake_character`).
- Connecting to the voice services from a Python installed from python.org (which has no trusted certificates of its own) failed with a certificate error; certifi's certificates are used.
- **A slide with an endless CSS animation could stop a video from rendering.** Looping animations are now rewound instead of finished.
- **Narration written as JSON, or laid out differently, wasn't read.** Any layout of the `scenes` list now works.

### Added
- **The assistant sees your slides.** The slide in the player goes with your message; it can look at any other slide or moment, read the exact timing and try a timing change before making it. After a change to up to three slides it compares the result with what you asked, has it corrected once if needed, and tells you what it saw.
- **The sequence of a slide, line by line:** `Show now:`, `Hide:`, `Highlight:` and a `[pause 2s]` on its own line happen exactly where they are written, in the player and the video. Moving them needs no redesign.
- **A character's gesture goes with its line:** Spotter says hi as he waves. `laugh while talking` and `wave first` say it otherwise.
- **A shared module brings its pictures**, so its slides can be changed on another computer too.
- **Spotter has five new moves:** dance, pant, excited, spin (a real turn-around) and big laugh, in `examples/characters/Spotter.h2m-character.zip`. Import it in Settings > Media library: if you already have Spotter, only the new moves are added and his voice stays yours.
- **The assistant's conversation is easier to read.** A plain background, each question grouped with its answer, formatted replies (lists, headings, quotes), script lines in the editor's colours, and long messages folded behind Show more. Click a changed slide on a card to go to it in the script. Replies are also shorter.
- **Report a problem**, in the header: one file with the conversation, the script and its versions, and recent errors, to send to whoever looks after the Studio. It can be read before saving, nothing is sent anywhere, and keys, embedded pictures and the user name are taken out. Every turn with the assistant is now kept with its time, in the module's folder on this computer, also after New chat; deleting the module deletes it.
- **A character's action can have a name of several words** ("big laugh"), and it no longer also plays the shorter one ("laugh").
- **Spotter's mouth follows his voice.** The loudness of each moment opens and shuts it, on frames that keep his head facing the viewer. Each mouth position lasts three frames, so his tail doesn't twitch. A character made from a clip has its talking frames looked at once by Claude (a cent or so), the first time it is in a video. Videos are recorded again once.
- **Open narrated HTML made outside the Studio** in Write: the slides stay as they are, the script is rebuilt from them, and the Studio's player replaces the page's own.
- **A picture on exact words:** `Image: NAME @ "words"`. The assistant takes up to 12 pictures in one message, each with its words.
- **A hint when a slide asks for a map without a `Map:` line**; the assistant writes the line itself.
- **Changing one slide is quicker and cheaper:** only that slide and its neighbours are sent, measured and reviewed. Problems already listed for the other slides stay listed.
- The slide list beside the player scrolls and follows the slide being played.
- **Format as script.** Paste a script from another tool and the Write page offers to put it into the Studio's format. The narration stays word for word, and that is checked: anything changed, repeated or left out is listed. **Write a script from this** turns notes or a document into a new script in the module's tone. Both can be undone, and nothing runs until you click. A reply from an AI that already used the format is cleaned up for free.
- **Help on an empty script.** Four outlines to start from, the likely next line in grey (Tab writes it), and whole slides when you type "slide".
- **Instructions for other AIs.** How to write it > Copy instructions: paste them into ChatGPT, Gemini or Copilot and it writes scripts that fit.
- **Choose each character's voice on the Create page.** When a module has characters (Spotter…), a **Characters** section under the narrator lists each one with their picture, how many lines they speak, their voice (every voice, grouped as in the media library), a pitch and **Listen**. A change applies to that video only (previews, "already made" and packages follow it); **Make it Spotter's voice everywhere** saves it to the media library instead.
- **Every video is a package.** Each video is saved in its own folder with its captions, the playable module, the module file, the script, `video.json` (how it was made) and every sentence's voice clip, plus a README. **Package (.zip)** sends the whole folder; **Open a package** on the Create page brings it back on any computer with its module, voice and settings, so it can be made again (or tried with another voice) without a voice service.
- **Settings > Usage**: what Groq (requests left today, as Groq reports), ElevenLabs (characters left this month and the reset date), Google (the Studio's own count against the free daily quota, and when it resets at midnight Pacific) and Claude (what the Studio spent today and this month) have left, with reset times in your own time.
- **Try another voice or music on an old video.** Opening a video from **Your videos** now brings back the module it was made from and the voice, music, level and quality it used, so **Try another voice or music** works on it. Changing only the music or its level reuses the recorded slides and remixes the sound (seconds, not minutes); a new voice re-times the slides to it. Each module keeps its last four recordings, so going back to an earlier voice reuses its picture, and asking for a video that was already made (same module and settings) shows that video at once, even after a restart. No voice is ever fetched twice.
- **Groq is now the default narrator when its key is saved.** Its Orpheus voices are expressive (they act on [excited], [warm]…) and have by far the most generous free allowance (about 100 requests a day, roughly two modules; Gemini allows 10 a day and ElevenLabs a monthly credit), so everyday building no longer spends ElevenLabs or Gemini allowances. A voice you choose in Settings still wins.
- **Changing the voice or music after making a video.** Picking another voice, music, volume or quality now brings back **Preview** and **Create video** straight away, saying what changed (before, the page stayed on the finished video until a refresh). Going back to settings you already made a video with shows **You already made this version: Show it**, with nothing voiced or rendered again; sentences already voiced with a voice are always reused, and an unchanged video's frames are reused too.
- **[The script language](docs/script-language.md)**: a full reference for writing scripts (heard, seen, characters, directions, delivery markers, maps and routes, comments, errors, a style guide and a complete example). The script assistant now also knows routes (`→`), keeps your `//` comments, and knows every pause marker.
- **The script box is a code editor** (CodeMirror 6, bundled so it works offline). Each slide **folds** under its heading (the arrow in the gutter, **Fold all slides** / **Unfold all**, or ⌘⌥[ and ⌘⌥]); line numbers; lines coloured by what they do: **heard** (`Say:`), **seen** (`Show:`, `Image:`, `Map:` in one teal family), a **character** (`Spotter say:`), [delivery] markers, and **directions** (`Note:`, `Hold:`, `Voice:`, `//` comments; never shown or spoken) in grey italic; slide headings larger. **Autocomplete** suggests line keywords, your media library's image names after `Image:`, your characters' lines, and markers after `[`. **Find** (⌘F) and replace. The script check's error is underlined on its line. Undo only takes back your own typing (never the script the assistant or a tone switch put in).
- **Animated routes on maps.** `Map: Mountain View → Bangalore → London` draws a line from one pin to the next, each leg when the narration names where it goes, with a ring popping on arrival; the same in the preview and the video. A map with dots between its places gets a route only when the narration is about moving or connecting between them.
- **Every tone written ahead, one click to switch.** The Tone menu on the Write page now lists each tone with its state (Ready, Writing…, ✓ Current). The other tones are written from your script in the background when a module opens, so clicking one swaps the narration at once (slides, on-screen text and facts unchanged; checked before it is offered), and your original stays one click away. **Rewrite** writes a tone again. This replaces "Rewrite in this tone".
- **You can see what the script assistant is doing until it's finished.** A bar over the script shows each step (Reply → Script → Slides) with a spinner and the slides' progress, and ends with a clear "✓ Done. Script and slides updated" (or what's left to press). While it writes, the script is locked so it can't change under you, the chat says "Still working… Not done yet" after its reply, and you can't send another message until the slides are updated.
- **Add a new slide from "Ask for a change".** Choose *New slide after …* (or *I'll say where* and name the place in the box), say what it's about, and Claude writes it into the script in the module's tone and designs only that slide. Nothing else in the script changes; if Claude's version would, nothing is saved.
- **A character can speak with any voice.** In the media library, a character's Voice list now has every narrator voice (ElevenLabs, including cloned voices, Google, Groq and the ones on this computer) beside the character voices, with a pitch control (natural to cartoon). Saved as, for example, `el:<voice id> +2`; a script's `Voice: Spotter = …` still wins.
- **ElevenLabs voices.** Settings > Voice: save an ElevenLabs API key (verified, stored on this computer only) and choose the default narrator from ElevenLabs' voices (Jessica by default) or the voices on this computer, and the model (Natural, Expressive, Fast). New videos and the player's Studio voice use it. Each sentence is voiced with the sentences around it for a natural flow, with exact word timings, and kept. If ElevenLabs fails (no credits, bad key, offline) the video is made with the voice on this computer instead, and says so.
- **Pauses, pace and tone in the script.** `[pause]`, `[pause 2s]`, `[beat]`, `[slow]`, `[fast]`, `[excited]`, `[curious]`, `[whispers]`… inside narration direct the delivery; they are never shown or read aloud, and editing them never redesigns. Pauses also follow the writing: a question, an exclamation or a trailing thought gets a longer beat, in the player and the video.
- **Google voices.** Settings > Voice also takes a Gemini API key (from Google AI Studio; both the AIza… and the newer AQ.… keys). Its 30 voices join the list, with a choice of model (Flash 3.8 by default: quick, and acts on tone tags such as [excited]; the 2.5 models follow a written reading style instead). The narrator defaults to ElevenLabs, then Google, then the voice on this computer, by which keys are saved. Google's free allowance is small, so a long module may wait between sentences; if it runs out, the voice on this computer takes over.
- **Writing tone.** Settings > Writing tone chooses how scripts are written: Professional, Friendly, Chill startup (the default), Witty, Sassy or Inspiring, plus optional house-style notes ("we say folks, not employees"). Each module can pick its own next to Build it with AI, and **Rewrite in this tone** has the assistant rewrite the narration in it, keeping every fact, slide, on-screen text, image, map and marker. The slide designer uses the tone only for the few words it adds itself. Every tone stays factual, kind and written for the ear, and keeps humour away from sensitive subjects.
- **Real maps.** `Map: Mountain View, California · Bangalore, India` under a slide shows those places on a real OpenStreetMap map, pinned and labelled, made when the slide is designed and kept in the media library (kind *map*); **Add a map** in the media library does the same without a script. A street address pins the exact spot; a name the map doesn't know falls back to its town and keeps its label. Editing a `Map:` line redesigns only that slide.
- **Photos shown like real snapshots.** Founders, offices, rooms and events are laid out like shared prints (white border, slight tilt, soft shadow, overlapping), never in glossy cards or under filters or text, so a video feels made by people. The script assistant suggests matching photos and maps.
- **Groq voices.** Settings > Voice also takes a Groq API key: Canopy Labs' Orpheus voices (Hannah, Autumn, Diana, Troy, Austin, Daniel), which act on tone markers such as [cheerful]. Sentences longer than Groq's 200-character limit are voiced in parts, split where a reader breathes, and joined. Default order with several keys: ElevenLabs, Google, Groq, then the voice on this computer.
- **Voices and music in groups.** On the Create video page the narrators are grouped by service (ElevenLabs, Google, this computer) and the music by style (Upbeat & lively, Calm), each list scrolling in a fixed height; the group holding your choice is marked. The page picks up newly added voices when you come back from Settings.
- **More music, generated on this computer and royalty-free:** *Happy ukulele* (strums, claps and glockenspiel), *Inspiring piano* (piano and strings building to a soft beat), *Tech pulse* (a synth arpeggio over a light pulse) and *Lo-fi study* (a swung beat with jazzy keys).
- **Upbeat music.** Two new beds, *Bright groove* (the new default) and *Upbeat drive*, with drums, a moving bass line and offbeat chords. The mix keeps the voice on top: the music ducks from a moment before each sentence, its 1–4 kHz speech band is pulled back while the voice speaks, and it lifts again in pauses and between slides.

### Fixed
- **Remove background** on a picture with a plain backdrop (for example a white studio render) could keep the backdrop and drop the subject. The subject is now found first, and a mask that covers the backdrop along the picture's edges is never kept.
- The Create video page's progress display could be replaced by the assistant's (two scripts both defined `render`), so a video's progress didn't update. Each now has its own, and a test stops any two Studio scripts sharing a name.
- Scene-format scripts with `Narration: "…"` (or `Voiceover:`) lines: the label is no longer read aloud and quoted narration is split into sentences, instead of a whole scene becoming one long sentence. Takes effect when the module is designed again.

### Added
- **A character that talks and acts.** A library character such as the Spotter mascot is used by name in a script: `Spotter say: …` (aloud, in his own voice, never printed), `Spotter bubble: …` (aloud and printed in a speech bubble) and `Spotter animate: wave` (between two sentences: wave, wink, laugh, think, tail wag from clips of him; jump, hop, nod, shake, bounce, wiggle, spin built in). Words are matched by meaning ("wiggle his tail" finds the tail wag), an action is a beat of its own in the player and the video, and he is placed on every slide where he speaks or acts. A character has its own voice (Settings > Media library, with a Listen button): a narrator voice lifted a few semitones and quickened, which sounds younger (Puppy, Pup High, Buddy, Sunny; or `Voice: Spotter = Puppy, pitch +2`). Characters are made from clips filmed on a green screen: keyed on this computer with soft edges and the green taken out, cut in one shared frame so nothing shifts between idle, talking and an action. The slide designer, the checks and the assistant all know the new words; a slide check reports a character that is missing, a spoken line that was printed, a bubble that wasn't, and an animation he can't do. See docs/characters.md.
- **Spotter is included as an example.** `examples/characters/Spotter.h2m-character.zip` (the mascot, his five action clips and his voice, about 8 MB): import it from Settings > Media library and use him in any script.
- **Share a character as one file.** Settings > Media library > a character > Export this character as a file makes a small `.zip` (the character, its action clips, the cut-out they came from, its voice); Import a character brings it into another library, never overwriting what is there. Imports are checked (file types, sizes, paths, only known fields). `GET /api/media/{id}/bundle`, `POST /api/media/import`.
- **Video clips in the media library.** Upload MP4, MOV or WebM (kept as WebM, silent, up to a minute); a clip on a slide plays from when the slide appears, in the player and frame-exact in the video. The library notes when a clip has speech, and **Make a talking character** turns a clip of a character speaking into a two-loop talking character (background removed per frame). Clips can also have their background removed (transparent WebM).
- **Bring a character to life.** For a mascot cut-out: Claude finds the tail, ears, tongue (or wings) and their joints, Segment Anything cuts each part out, and each moves on its own (wagging tail, floppy ears, panting tongue, breathing), with the mouth talking on top only while the narrator speaks, in the player and the video. One click in the media library, or ask the assistant; GIF downloads of the idle and talking loops. Cut-outs' soft edges no longer carry the old background's colour.
- **Media library.** Upload mascots, logos, icons and office photos once (Settings > Media library) and use them in any module with an `Image:` line, the new Insert image picker, or by asking the assistant. Uploads are cleaned (orientation, metadata such as GPS removed, size, safe SVG); Claude describes each one for the designer. Edits make new images: remove background (Claude finds the subject, Segment Anything cuts it out, on this computer), make a character talk (Claude finds the mouth; it moves only while the narrator speaks, in the player and the video), gentle float, crop, trim, square, rotate, flip, resize, convert, and download as PNG, JPG, WebP or GIF. The assistant can see attached images and edit them. Images are embedded in the module, so every export and version carries them.
- **Graphics come with the words that bring them.** A sentence that brings one graphic now shows it as the sentence starts, instead of waiting for a word partway through (on the Interviewing module the median wait went from 1.4 s to none). A sentence that names several things still shows each as it is said, now a quarter of a second early so it is readable as the word is heard. Applies to existing modules in the player and in new videos, with no redesign.
- **Time on each slide.** If a slide's last graphic goes by too quickly: add `Hold: 3` under its heading (extra seconds the finished slide stays up, 0 to 30) or choose Settings > Pacing (Standard, Comfortable +1.5 s, Relaxed +3 s) for every slide. Both apply to the preview player, downloads and videos; a `Hold:` wins over the setting; the assistant can set it ("give slide 4 more time at the end"). Timing-only edits no longer redesign slides or call Claude: the page is reassembled from the saved designs (this also fixes title-only edits redesigning every slide). CLI: `--hold SECONDS`.
- **Version history, finished.** Name a version; each version shows where it came from (icon); **Compare with current** shows changed, removed and added slides and a line diff of the script; **Take this slide back** restores a single slide with its saved design as a new version, with no Claude call; and every version has its own address (`#write/<id>/v2`) that the Back button and reloads respect. New: `PATCH /api/projects/{id}/versions/{n}`, `GET /api/projects/{id}/compare?a=N`, `POST /api/projects/{id}/restore-slide`. Names travel in module files.
- **Version control for the whole module, in the header.** The version chip next to the module name opens the history; choosing an earlier version shows that version's script *and* slides together (read-only, with a banner to go back or restore it as a new version), instead of changing only the preview. Share moved up beside it and exports the version you are viewing. A script draft you haven't designed yet is listed in the history and is waiting when you come back. `GET /api/projects/{id}?v=N` returns an earlier version whole.
- **Modules have names.** "Start a new module" asks for a name first (over a blurred page; Esc creates nothing), and the module exists from that moment: its own address (`#write/<id>`), a header with click-to-rename, a script that saves as you type, and an assistant that knows which module it is working on and keeps its conversation with the module on disk. The name (optionally numbered, e.g. `08 · Interviewing candidates`) labels lists, downloads, module files and videos; the video's title stays the `Title:` line in the script. Module files are now layout 2 (they carry the name; layout 1 files still open). Existing modules are named after their title. The old draft-before-a-module flow is gone.
- **Module file.** Share a whole module as one file: script, slide designs, the finished page, pronunciations and brand, as `.h2m.json`, with or without every version, or read the same data as YAML in the Studio. Open it on the Write page on any computer to continue editing; hand edits to the file are noticed, and files from a newer Studio are refused with a clear message. New `GET /api/projects/{id}/export`.
- The script assistant works on designed modules too: one message can change the words and the look, shown on a single card with an **Apply to slides** button (or automatic apply), with progress in the chat. Edits are slide-level patches, so replies are quick and untouched slides stay identical.
- Script assistant: a floating, glowing chat on the Write page to build a script by talking to Claude (type or speak), then keep tweaking the script and, once designed, the look of slides. It edits the script box with an undo, lists which slides changed, leaves untouched slides word for word the same, and offers Design / Update / Apply buttons instead of acting on its own. Pasting a structured script still works.
- ThoughtSpot is now the built-in brand: a fresh install starts with the ThoughtSpot colours, dark and light logos, design rules, pronunciations and the Geist / Geist Mono fonts (SIL OFL), so slides come out on-brand with no setup. Settings > Brand kit still replaces it and Reset returns to it; `HTML2MP4_BRAND=neutral` starts from the plain brand. Anyone with a saved brand is unchanged.
- **Motion and graphics.** Slides are no longer just cards. Claude now has a tested motion kit (entrances such as pop, slide, blur and
  wipe; icons, arrows and diagram lines that draw themselves in; count-up numbers; highlight sweeps and glows; arrows that appear
  between steps; gently floating illustrations and drifting light) and a catalogue of layouts to choose from (big statement with an
  illustration, flow, timeline, cycle, hub and spoke, this versus that, stat callout, quote, checklist, levels, spotlight). The design
  review flags plain boxes when the content suggests a diagram. **Settings > Motion**: Lively (default) or Calm.
- **A bigger, narrated player.** Play reads the script with your browser's own voice, with a speed control, a voice picker, captions, a
  clickable progress bar and full screen (F). Things appear on the words that name them. **Studio voice** plays the same voice the
  video will use. **Open large** opens the player in its own tab.
- **Download HTML** gives one file that works offline in any browser and carries its own script and slide designs.
  **Open a module file (.html)** on the Write page brings such a file back as an editable project (a file changed outside the Studio is
  flagged). Pronunciations in the file are added to your list if you don't have them yet.

### Fixed
- Adding or removing a slide in the middle of a designed module redesigned every slide after it. Slides are now matched by content, and unchanged ones keep their designs (with their ids moved). Changed slides are redesigned side by side instead of in one long call.
- **Studio voice could stop with no explanation.** Found by testing in the real Studio. After the Studio was restarted the player kept
  "playing" in silence. Now the voice's addresses survive a restart and anything already voiced is ready instantly; a lost voice is
  reported ("Reconnecting…") and retried for about 10 seconds before falling back, visibly, to your browser's voice; a browser that
  blocks sound pauses with a message; a sound that never starts is not waited for; the next sentence is fetched while the current one
  plays; and preparing shows real progress (loading, waiting for another voice job, sentence 12 of 39), can be cancelled, and switches at
  the next sentence instead of restarting the current one.
- Modules designed before this update had the old player (no full screen or voices). Every module is now served and downloaded with the
  current player, without touching its slides, and a refresh never makes a file look edited.
- The video renderer now handles looping animations: they run on absolute time, so every parallel render worker agrees on where
  they are and a 1-worker and a 4-worker render match.

## [0.4.0] - 2026-11-09

### Added
- **Write page**: paste a script and Claude designs the slides. Scripts can use `Scene N: Title` / `On screen:` / narration
  paragraphs, or `Title:` / `## Slide` / `Show:` / `Say:`. See `docs/scripts.md`.
- **Layout checker**: every narration step of every slide is rendered and measured for text that doesn't fit its box,
  overlaps, content outside the margins, font sizes outside a fixed type scale, low contrast, banned terms and script
  errors. Problems are fixed automatically, with screenshots, in up to two rounds, followed by a design review.
- **Cue-timed reveals**: `data-cue="word"` makes an element appear when the narrator says it, using the voice's word timings.
- **Revisions and versions**: ask for changes in plain language for the module, one slide, or a moment in the video
  ("at 2:51"); editing the script redesigns only the changed slides; every result is a version that can be restored.
- **Script suggestions** for typos, unclear lines, risky wording and pronunciation, accepted one by one.
- **Brand kit import** (guidelines PDF, logos, font files, an existing module), a **glossary** with pronunciations and
  banned terms, and a **Settings** page for the Anthropic API key.
- `html2mp4-script` command, a project store under `~/Downloads/Narrated Videos/Modules`, and a pytest suite.

- **Live view of a design in progress**: the stage (Plan, Write, Check, Fix, Review), Claude's thinking summary as it streams,
  and a timestamped feed of what's happening, including each slide's layout plan and every problem the checker finds.
  Time left is shown only once it can be estimated.
- **Design quality** setting: Balanced (the default) or Thorough.

### Changed
- **Google voices use far fewer requests.** Google now reads several slides in one request (about a minute and a half of narration, 1,500 letters) instead of one request per slide, and the recording is cut into sentences by lining it up with the voice on this computer reading the same words, which also gives exact word times. A good reading is no longer thrown away when one sentence is unclear: only the unclear ones are asked for again. A preview makes the first reading, which the video then reuses.
- **Listen no longer asks a voice service again.** An online voice's sample is kept for good, whatever the pace or pitch, so only the very first listen to a voice uses a request (and says so for Google voices).
- **When a voice service runs out, Groq takes over, not the robotic local voice.** If Google, ElevenLabs or another online voice can't voice (out of allowance, a bad key, offline), that voice, the narrator's or a character's, is replaced by a Groq voice of the same gender (Hannah or Troy), keeping a character's pitch and pace; only if Groq is out too does the voice on this computer take over. The video says which voice was used.
- **Previews are made in 1080p**, whatever quality is chosen for the video, so they're ready sooner. The video itself keeps its quality (1440p by default).
- **Designs are about 3× faster and cheaper** (a six-slide module: 8.4 min and $1.13 down to 2.6 min and $0.68): the first two
  slides are designed first to set the look, the rest side by side to match it; slides with problems are fixed side by side;
  a worked example in the prompt reduces first-pass mistakes; brand and reference are cached for an hour; mechanical fixes use
  a lower thinking effort; and Balanced design uses medium effort, which matched high effort in quality.
- Capitalisation, punctuation and label conventions are shared by every slide; a review problem about the whole module is fixed
  on every slide.
- The Studio opens on the Write page. The front end is split into separate files.
- Pronunciations change what the voice says without changing captions or slides.

### Fixed
- The layout checker no longer treats gradient-filled headings as boxes their own text must fit inside. That false alarm sent every
  slide through an extra fix round.

## [0.3.0] - 2026-10-13

### Added
- **Preview 10 s** in the Studio, and `--preview SECONDS` on the command line, to audition voice, pace and music
  before rendering a whole module.
- Music volume levels (`subtle`, `balanced`, `present`), replacing the fixed level.
- Output quality choice: 1440p (new default) or 1080p.
- Cancelling queued or running jobs from the Studio. Cancellation takes effect at the next sentence or frame.
- The Studio reconnects to work in progress after a page reload, and a waiting job names what it's waiting for.

### Changed
- Previews and full videos run in separate lanes. A full video pauses its frame workers while a preview is made, and
  runs at lower OS priority.
- The music is high-passed at 140 Hz under narration, so it stays audible on laptop speakers.
- Encoding uses a Lanczos 4:2:0 conversion with x264 CRF 17 and `tune animation`, measured within about 0.5 dB of
  lossless at about 3 MB per minute.
- Visual cues start exactly with their sentence, as in a module's own player. Previously they started 0.15 s early.
- The picture now holds on the final slide instead of fading to black. Only the sound fades.
- The render cache is keyed by file content, so re-uploading a module reuses earlier work.
- Encoder threads are shared fairly between render workers, and the voice engine uses at most four threads.

### Fixed
- Videos were rendered at 1280×720 instead of the requested resolution. Frames are now captured at the full device
  scale, and a render stops if a frame has the wrong size.

## [0.2.0] - 2026-10-13

### Added
- The Studio: a local web app to upload a module, preview voices and music, follow progress, and play and download results.
- `setup.sh`, which installs Python, dependencies, Chromium and the voice model with no admin rights or Homebrew.
- **Install.command** and **Open Studio.command** for double-click use on macOS.
- A bundled FFmpeg build through imageio-ffmpeg. A system FFmpeg is used if present.
- A getting-started guide for non-technical users.

## [0.1.0] - 2026-10-13

### Added
- `html2mp4` command: converts a narrated HTML module to MP4 with Kokoro narration, frame-exact animation through
  paused and seeked CSS transitions, parallel rendering, EBU R128 loudness normalisation, a ducked music bed, and
  embedded and sidecar captions.
- Three synthesised, royalty-free music beds.
- Example module.

[Unreleased]: https://github.com/akash-adhikary/narrated-slides-to-video/compare/v0.4.0...HEAD
[0.4.0]: https://github.com/akash-adhikary/narrated-slides-to-video/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/akash-adhikary/narrated-slides-to-video/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/akash-adhikary/narrated-slides-to-video/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/akash-adhikary/narrated-slides-to-video/releases/tag/v0.1.0
