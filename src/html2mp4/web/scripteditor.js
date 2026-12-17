/* ---------- the script editor (CodeMirror 6, bundled in vendor/codemirror.js as window.CM) ----------
   The textarea #wScript stays the one source of truth that the rest of the Studio reads and writes (box.value, its "input" event,
   readOnly, its classes). The editor shows it: coloured by what each line does (heard / seen / character / directions), with line
   numbers, folding by slide, search, autocomplete and the script check's errors on their lines. Typing in the editor updates the
   textarea (and fires its input event); setting the textarea's value updates the editor. If the editor can't load, the plain
   textarea is shown instead, and everything still works. */
(function(){
  if(!window.CM || typeof box === "undefined") return;                 // no editor: the plain text box stays
  const C = window.CM, ta = box;
  const proto = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value");
  const roProto = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "readOnly");

  /* what each line is */
  const NAME = "[A-Z][A-Za-z0-9'’-]{1,19}";
  const NOT_NAMES = new Set(["narrator", "narration", "scene", "note", "show", "say", "title", "subtitle", "hold", "feel", "image", "hide", "highlight", "focus", "companion", "presenter", "visual", "voice", "on", "the", "we", "you", "it", "he", "she", "they", "this", "that", "here", "map", "screen"]);
  const ACT = new RegExp(`^(${NAME})(\\s+(?:say|speak|bubble|caption|animate|act|says|speaks|bubbles|captions|animates|acts|print|prints|write|writes|type|types|perform|performs)\\s*:|\\s*:\\s*(?:animate|animates|act|acts)\\b|\\s+(?:say|speak|bubble|caption|animate|act)\\b)`, "i");
  const RULES = [
    [/^\s*(title|subtitle)\s*:/i, "title"],
    [/^\s*(say|narration|narrator|voice[- ]?over|vo|script|says?)\s*:/i, "heard"],
    [/^\s*(show|on[- ]screen(?: text)?|screen|bullets?)\s*:/i, "seen"],
    [/^\s*(image|map)\s*:/i, "seen media"],
    [/^\s*(show now|hide|highlight|focus)\s*:/i, "seen beat"],
    [/^\s*(\[\s*(pause|beat|short pause|long pause|breath)[^\[\]]*\]\s*)+$/i, "beat"],
    [/^\s*(note|visual|design)\s*:/i, "direction"],
    [/^\s*(hold|voice|feel|companion|presenter)\s*:/i, "direction"],
    [/^\s*\/\//, "direction comment"],
  ];
  const HEAD = /^(##\s|scene\s+\d+)/i;
  function kindOf(text){                                               // [line kind, length of its keyword]
    if(!text.trim()) return ["", 0];
    if(HEAD.test(text)) return ["slide", 0];
    const a = text.match(ACT);
    if(a && !NOT_NAMES.has(a[1].toLowerCase())) return ["char", a[0].length];
    for(const [re, k] of RULES){ const m = text.match(re); if(m) return [k, m[0].length]; }
    if(/^\s*[-•*]\s/.test(text)) return ["seen", 0];
    return ["heard", 0];
  }
  const STRESS = /(?<![\w*])\*[^\s*](?:[^*]{0,60}[^\s*])?\*(?![\w*])/g, FEELS = ["excited", "curious", "warm", "confident", "proud", "serious", "calm", "thoughtful", "playful", "reassuring", "dramatic", "upbeat", "sincere", "cheerful", "surprised", "amazed", "gentle", "friendly"];
  const TAG = /\[\s*[^\[\]]{1,40}?\s*\]/g;
  function decorate(view){
    const b = new C.RangeSetBuilder();
    for(const {from, to} of view.visibleRanges){
      for(let pos = from; pos <= to;){
        const line = view.state.doc.lineAt(pos), [k, key] = kindOf(line.text);
        if(k) b.add(line.from, line.from, C.Decoration.line({class: "sl sl-" + k.split(" ").join(" sl-")}));
        const marks = [];
        if(key) marks.push([line.from, line.from + key, "sk"]);
        if(k !== "direction" && !k.startsWith("direction")) { for(const m of line.text.matchAll(TAG)) marks.push([line.from + m.index, line.from + m.index + m[0].length, "st"]);
          if(k === "heard" || k === "char") for(const m of line.text.matchAll(STRESS)) marks.push([line.from + m.index, line.from + m.index + m[0].length, "ss"]); }
        marks.sort((x, y) => x[0] - y[0]).forEach(([a, z, c]) => { if(z > a) b.add(a, z, C.Decoration.mark({class: c})); });
        pos = line.to + 1;
      }
    }
    return b.finish();
  }
  const colours = C.ViewPlugin.fromClass(class {
    constructor(v){ this.decorations = decorate(v); }
    update(u){ if(u.docChanged || u.viewportChanged) this.decorations = decorate(u.view); }
  }, {decorations: v => v.decorations});

  /* folding: a slide folds under its heading (the title part under its Title: line) */
  const folds = C.foldService.of((state, from) => {
    const line = state.doc.lineAt(from);
    const top = /^\s*title\s*:/i.test(line.text) && line.number === firstText(state);
    if(!HEAD.test(line.text) && !top) return null;
    let last = line.number, n = line.number + 1;
    for(; n <= state.doc.lines; n++){ if(HEAD.test(state.doc.line(n).text)) break; if(state.doc.line(n).text.trim()) last = n; }
    return last > line.number ? {from: line.to, to: state.doc.line(last).to} : null;
  });
  function firstText(state){ for(let n = 1; n <= state.doc.lines; n++) if(state.doc.line(n).text.trim()) return n; return 0; }
  const foldMark = (open) => {                                          // a chevron: pointing down when the slide is open, right when folded
    const s = document.createElement("span"); s.className = "fold-mark" + (open ? " open" : "");
    s.title = open ? "Fold this slide" : "Show this slide";
    s.innerHTML = '<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M6 4l4 4-4 4" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    return s; };

  /* autocomplete: line keywords, the library's images and characters, and delivery markers */
  let library = null;
  async function lib(){ if(!library){ try{ const r = await api("/api/media"); const items = Array.isArray(r) ? r : (r.items || []);
    library = {images: items.filter(i => !i.action_of).map(i => i.name), chars: [...new Set(items.filter(i => i.speaker).map(i => i.speaker))]}; }catch(e){ library = {images: [], chars: []}; } }
    setTimeout(() => library = null, 60000); return library; }
  const KEYS = [["Say: ", "narration, read aloud"], ["Show: ", "exact on-screen text, · between points"], ["Show now: ", "make something appear right here"], ["Focus: ", "move the camera in on something; Focus: off goes back"], ["Presenter: ", "a character that hosts the whole video, e.g. Spotter, left, large"], ["Companion: ", "keep a character in the corner of every slide"], ["Hide: ", "make it leave right here"], ["Highlight: ", "bring it forward right here"],
    ["[pause 2s]", "a silence right here"], ["Image: ", "a picture from the media library; add @ \"words\" to show it as they are said"],
    ["Map: ", "places on a real map (→ for a route)"], ["Note: ", "a hint for the designer"], ["Feel: ", "the feeling this slide is told with, e.g. proud"], ["Hold: ", "seconds the slide stays up"], ["## ", "a new slide"],
    ["// ", "a comment"], ["Voice: ", "a character's voice: Name = voice"]];
  const MARKS = ["pause", "pause 2s", "beat", "long pause", "breath", "slow", "slower", "fast", "excited", "curious", "warm", "cheerful", "playful", "serious",
    "calm", "confident", "thoughtful", "surprised", "whispers", "laughs", "sighs", "enthusiastic", "dramatic", "reassuring", "proud", "sincere", "gentle", "upbeat"];
  async function complete(cx){
    const line = cx.state.doc.lineAt(cx.pos), before = line.text.slice(0, cx.pos - line.from);
    const tag = before.match(/\[([a-z ]*)$/i);
    if(tag) return {from: cx.pos - tag[1].length, options: MARKS.map(m => ({label: m, apply: m + "]", type: "keyword", detail: "delivery"}))};
    const img = before.match(/^\s*image\s*:\s*(.*)$/i);
    if(img){ const l = await lib(); return {from: cx.pos - img[1].length, options: l.images.map(n => ({label: n, type: "variable", detail: "media library"}))}; }
    const feel = before.match(/^\s*feel\s*:\s*([a-z]*)$/i);
    if(feel) return {from: cx.pos - feel[1].length, options: FEELS.map(f => ({label: f, type: "keyword", detail: "the voices act on this"}))};
    const beat = before.match(/^\s*(?:show now|hide|highlight|focus)\s*:\s*(.*)$/i);
    if(beat){                                                           // what this slide already names, then the library's pictures
      const names = new Set(); let a = line.number, z = line.number;
      while(a > 1 && !HEAD.test(cx.state.doc.line(a).text)) a--; while(z < cx.state.doc.lines && !HEAD.test(cx.state.doc.line(z + 1).text)) z++;
      for(let n = a; n <= z; n++){ const m = n !== line.number && cx.state.doc.line(n).text.match(/^\s*(?:show|show now|hide|highlight|image)\s*:\s*(.*)$/i); if(m) m[1].split(/\s*[·•|;]\s*/).forEach(x => names.add(x.replace(/\s+@.*$/, "").trim())); }
      names.delete(""); const l = await lib();
      return {from: cx.pos - beat[1].length, options: [...[...names].map(n => ({label: n, type: "variable", detail: "on this slide", boost: 2})), ...l.images.filter(n => !names.has(n)).map(n => ({label: n, type: "variable", detail: "media library"}))]}; }
    const word = before.match(/^\s*([\w#/ ]*)$/);
    if(!word || (!cx.explicit && !word[1])) return null;
    const l = await lib();
    const chars = l.chars.flatMap(c => [[`${c} say: `, "spoken in their voice"], [`${c} bubble: `, "spoken and printed"], [`${c} animate: `, "an action, e.g. wave"]]);
    return {from: line.from + before.length - word[1].length, options: [...[...KEYS, ...chars].map(([k, d]) => ({label: k.trim(), apply: k, type: "keyword", detail: d})), ...slideOptions]};
  }

  /* whole slides to start from: type "slide" on an empty line */
  const SLIDES = [
    ["Slide: a few points", "## Heading\nShow: First · Second · Third\nNote: three cards that appear one by one\nSay: "],
    ["Slide: steps", "## How it works\nShow: Step one · Step two · Step three\nNote: a flow of three steps with arrows\nSay: "],
    ["Slide: this versus that", "## Before and after\nShow: Before · After\nNote: two sides compared, the right one highlighted\nSay: "],
    ["Slide: one big number", "## The number that matters\nNote: one big number counting up\nSay: "],
    ["Slide: a map route", "## How we grew\nMap: First city, Country → Second city, Country\nSay: "],
    ["Slide: next step", "## Your next step\nNote: one big sentence in the middle\nSay: "],
  ];
  const slideOptions = SLIDES.map(([label, text]) => ({label, type: "text", detail: "a whole slide", apply: (v, c, from, to) =>
    v.dispatch({changes: {from, to, insert: text}, selection: {anchor: from + text.length}, scrollIntoView: true, userEvent: "input.complete"})}));

  /* the likely next line, in grey on an empty line: Tab writes it, typing anything else ignores it */
  function nextLine(state){
    const sel = state.selection.main, line = state.doc.lineAt(sel.head);
    if(!sel.empty || line.text.trim() || state.readOnly) return "";
    let n = line.number - 1, blank = 0, prev = "";
    for(; n >= 1; n--){ prev = state.doc.line(n).text; if(/^\s*\/\//.test(prev)) continue; if(prev.trim()) break; blank++; prev = ""; }
    if(!prev) return "Title: ";
    let says = 0, has = "", inSlide = false;                           // what this slide already has
    for(let k = n; k >= 1; k--){ const t = state.doc.line(k).text; if(HEAD.test(t)){ inSlide = true; break; } if(/^\s*say\s*:/i.test(t)) says++; has += t.toLowerCase() + "\n"; }
    if(/^scene\s/i.test(prev) || /^scene\s+\d/im.test(state.doc.toString())) return "";
    if(!inSlide) return says || blank ? "## " : "Say: ";
    if(HEAD.test(prev)) return "Show: ";
    if(/^\s*(show\s*:|[-•*]\s)/i.test(prev) && !/^\s*note\s*:/m.test(has)) return "Note: ";
    return blank && says || says >= 4 ? "## " : "Say: ";
  }
  const HINT = {"Title: ": "what the video is called", "## ": "a new slide", "Show: ": "words on the slide · separated like this", "Note: ": "how it could look", "Say: ": "what the narrator says"};
  class Ghost extends C.WidgetType {
    constructor(t){ super(); this.t = t; } eq(o){ return o.t === this.t; } ignoreEvent(){ return false; }
    toDOM(){ const s = document.createElement("span"); s.className = "ghost-line"; s.setAttribute("aria-hidden", "true");
      s.innerHTML = `${esc(this.t)}<i>${esc(HINT[this.t])}</i><kbd>Tab</kbd>`; return s; }
  }
  const ghost = C.ViewPlugin.fromClass(class {
    constructor(v){ this.decorations = this.make(v); }
    update(u){ if(u.docChanged || u.selectionSet || u.focusChanged || u.viewportChanged) this.decorations = this.make(u.view); }
    make(v){ const t = v.hasFocus && v.state.doc.length ? nextLine(v.state) : ""; return t ? C.Decoration.set([C.Decoration.widget({widget: new Ghost(t), side: 1}).range(v.state.selection.main.head)]) : C.Decoration.none; }
  }, {decorations: v => v.decorations});
  const acceptGhost = v => { const t = nextLine(v.state); if(!t || !v.state.doc.length) return false;
    const l = v.state.doc.lineAt(v.state.selection.main.head); v.dispatch({changes: {from: l.from, to: l.to, insert: t}, selection: {anchor: l.from + t.length}, userEvent: "input"}); return true; };

  /* the script check's error, on its line */
  function errorLint(view){
    const st = $("#wStatus"), m = st && st.classList.contains("err") && st.textContent.match(/^Line (\d+):\s*(.*)$/);
    if(!m || +m[1] > view.state.doc.lines) return [];
    const ln = view.state.doc.line(+m[1]);
    return [{from: ln.from, to: Math.max(ln.from, ln.to), severity: "error", message: m[2]}];
  }

  /* the editor, in place of the textarea */
  const editable = new C.Compartment();
  const host = document.createElement("div"); host.id = "wEditor"; host.className = "script-editor";
  ta.parentNode.insertBefore(host, ta); ta.classList.add("script-source");
  let outside = false;                                                 // a change coming from the textarea, not from typing
  const exts = () => [
      C.lineNumbers(), C.foldGutter({markerDOM: foldMark}), C.codeFolding({placeholderDOM: (v, onclick, prepared) => {
        const s = document.createElement("span"); s.className = "fold-more"; s.title = "Show this slide"; s.onclick = onclick;
        s.textContent = (prepared || "") ; return s; }, preparePlaceholder: (state, range) => {
          const a = state.doc.lineAt(range.from).number, z = state.doc.lineAt(range.to).number; return `${z - a} line${z - a === 1 ? "" : "s"}`; }}),
      folds, C.history(), C.drawSelection(), C.highlightActiveLine(), C.highlightActiveLineGutter(), C.highlightSelectionMatches(),
      C.EditorView.lineWrapping, C.search({top: true}), C.autocompletion({override: [complete], activateOnTyping: true, icons: false}),
      C.linter(errorLint, {delay: 300}), colours, ghost,
      C.placeholder(ta.getAttribute("placeholder") || ""),
      C.keymap.of([{key: "Tab", run: acceptGhost}, ...C.completionKeymap, ...C.foldKeymap, ...C.searchKeymap, ...C.historyKeymap, ...C.defaultKeymap]),
      editable.of([C.EditorState.readOnly.of(roProto.get.call(ta)), C.EditorView.editable.of(!roProto.get.call(ta))]),
      C.EditorView.contentAttributes.of({"aria-label": "Script", spellcheck: "true", autocorrect: "on"}),
      C.EditorView.updateListener.of(u => {
        if(!u.docChanged || outside) return;
        proto.set.call(ta, u.state.doc.toString());
        ta.dispatchEvent(new Event("input", {bubbles: true}));
      }),
  ];
  const view = new C.EditorView({parent: host, state: C.EditorState.create({doc: proto.get.call(ta), extensions: exts()})});

  function show(text){                                                 // the textarea's text, into the editor
    if(text === view.state.doc.toString()) return;
    outside = true;
    // a fresh start: a new module, the assistant's version, a tone switch. Undo then only ever takes back your own typing on this text
    try{ view.setState(C.EditorState.create({doc: text, selection: {anchor: Math.min(view.state.selection.main.head, text.length)}, extensions: exts()})); }
    finally{ outside = false; }
  }
  Object.defineProperty(ta, "value", {configurable: true, get(){ return proto.get.call(ta); }, set(v){ proto.set.call(ta, v); show(String(v)); }});
  ta.addEventListener("input", () => show(proto.get.call(ta)));        // typed into the textarea itself (automation, accessibility tools)
  Object.defineProperty(ta, "readOnly", {configurable: true, get(){ return roProto.get.call(ta); }, set(v){
    roProto.set.call(ta, v); view.dispatch({effects: editable.reconfigure([C.EditorState.readOnly.of(!!v), C.EditorView.editable.of(!v)])}); }});
  Object.defineProperty(ta, "selectionStart", {configurable: true, get(){ return view.state.selection.main.head; }});
  ta.setSelectionRange = (a, z) => view.dispatch({selection: {anchor: a, head: z}, scrollIntoView: true});
  ta.focus = () => view.focus();
  new MutationObserver(() => ["flash", "ai-busy"].forEach(c => host.classList.toggle(c, ta.classList.contains(c)))).observe(ta, {attributes: true, attributeFilter: ["class"]});
  new MutationObserver(() => view.dispatch({})).observe($("#wStatus"), {childList: true, characterData: true, subtree: true, attributes: true});   // re-check lint

  /* fold controls */
  const I = d => `<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="${d}" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  const bar = document.createElement("div"); bar.className = "editor-head";
  bar.innerHTML = `<span class="eh-title">Script</span>`
    + `<button type="button" class="eh-btn" data-ed="fold" title="Fold every slide to its heading (⌘⌥[ folds the one at the cursor)">${I("M6 4l4 4-4 4")}Fold all</button>`
    + `<button type="button" class="eh-btn" data-ed="unfold" title="Show every slide (⌘⌥])">${I("M4 6l4 4 4-4")}Unfold all</button>`
    + `<button type="button" class="eh-btn" data-ed="find" title="Find and replace (⌘F)">${I("M7 12A5 5 0 1 0 7 2a5 5 0 0 0 0 10zM14 14l-3.5-3.5")}Find</button>`;
  host.prepend(bar);
  bar.addEventListener("click", e => {
    const b = e.target.closest("[data-ed]"); if(!b) return;
    if(b.dataset.ed === "fold") C.foldAll(view); else if(b.dataset.ed === "unfold") C.unfoldAll(view); else C.openSearchPanel(view);
    view.focus();
  });
  window.scriptEditor = view;
})();
