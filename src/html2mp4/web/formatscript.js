/* ---------- text from somewhere else, into a script ----------
   When the script box holds something the Studio can't read (or would read wrongly), a bar offers to format it, word for word, or to
   write a script from it. An empty script gets a few outlines to start from. Claude is only ever used on a click. */
(function(){
  const bar = $("#wFmt"), F = {for: "", hushed: new Set(), state: "", before: null, after: null, pid: null, timer: null, seq: 0, job: null, ready: {}};
  const bare = t => t.split("\n").filter(l => l.trim() && !/^\s*((sub)?title\s*:|\/\/)/i.test(l)).join("\n");
  const OUTLINES = {
    "Explain something": ["Why it matters|the problem, in the viewer's words", "What it is|one or two plain sentences", "How it works|three steps, in order", "What it looks like in practice|one real example", "Your next step|one thing to do today"],
    "How-to": ["Before you start|what they need", "Step one|", "Step two|", "Step three|", "Common mistakes|one or two, and how to avoid them", "Your next step|where to get help"],
    "Introduce a product": ["The old way|what is slow or annoying today", "Meet the product|what it is, in one line", "What you can do with it|three things, not ten", "Who it's for|", "Try it|the one link or button"],
    "Announce a change": ["What's changing|and from when", "Why|the honest reason", "What it means for you|before and after", "What stays the same|", "What to do now|"],
  };
  function show(state, html){ F.state = state; bar.className = "fmt-bar " + state; bar.innerHTML = html; bar.hidden = false; }
  function hide(){ F.state = ""; bar.hidden = true; }
  const btn = (act, text, cls = "btn-2 sm", title = "") => `<button type="button" class="${cls}" data-f="${act}" title="${esc(title)}">${text}</button>`;
  function offer(look, asked){
    const notes = look.kind === "notes", fmt = (c) => btn("format", "Format as script", c, "Keeps every spoken word. Only sorts it into slides, narration and directions"),
      write = (c) => btn("write", "Write a script from this", c, "Claude writes new narration from your notes, in this module's tone");
    show("offer", `<div class="fb-t"><b>${asked && look.fits ? "Format this text again?" : notes ? "This looks like notes, not a script yet." : "This isn't in the Studio's format yet."}</b>
      <small>${notes ? "Write a script from it, or keep every word and just split it into slides." : "Format it and the narration stays word for word. Or have a new script written from it."}${look.free ? " Formatting this one is free." : " Either uses a little Claude, usually a few cents."}</small></div>`
      + (notes ? write("btn sm") + fmt("btn-2 sm") : fmt("btn sm") + write("btn-2 sm")) + btn("hush", "Keep as is", "link"));
  }
  async function check(){
    if(F.state === "working") return;
    const text = box.value, kept = F.ready[W.project];
    if(kept && !W.viewing){ delete F.ready[W.project]; if(kept.before === text){ put(W.project, kept.before, kept.r, kept.write); return; } }   // finished while you were in another module
    if(F.state === "done" && W.project === F.pid && text === F.after) return;                     // the result stays up until it's edited
    if(!W.project || W.viewing || $("#cardScript").hidden){ hide(); return; }
    if(!bare(text).trim()){
      F.for = text; if(F.state === "start") return;
      show("start", `<div class="fb-t"><b>Start from an outline</b><small>Or paste anything: a script from another tool, a document, rough notes.</small></div>`
        + Object.keys(OUTLINES).map(k => `<button type="button" class="chip" data-o="${esc(k)}">${esc(k)}</button>`).join("")); return;
    }
    if(F.state === "start") hide();
    if(text === F.for) return; F.for = text;
    const mine = ++F.seq; let look; try{ look = await post("/api/write/look", {script: text}); }catch{ return; }
    if(mine !== F.seq || F.state === "working" || box.value !== text) return;
    if(look.fits || F.hushed.has(W.project) || (look.words || 0) < 25 && !F.pasted) { if(F.state) hide(); return; }
    offer(look);
  }
  const soon = ms => { clearTimeout(F.timer); F.timer = setTimeout(check, ms); };
  box.addEventListener("input", () => soon(600));
  $("#wEditor") && $("#wEditor").addEventListener("paste", () => { F.pasted = true; F.hushed.delete(W.project); soon(150); }, true);
  setInterval(() => {
    const here = F.job && F.job.pid === W.project;                                                  // a run belongs to its module: other modules stay as they are
    if(F.state === "working" && !here){ box.classList.remove("ai-busy"); hide(); soon(0); return; }
    if(here && F.state !== "working"){ working(F.job.write); return; }
    if(F.state !== "working" && (box.value !== F.for || F.state === "done" && W.project !== F.pid)) soon(50); }, 250);      // text put in by a file, the assistant, another module…
  function working(write){
    show("working", `<div class="fb-t"><span class="spin"></span><b style="display:inline">${write === "direct" ? "Reading your script and directing the narration…" : write ? "Writing a script from your text…" : "Formatting your script…"}</b><small id="fmtWhere">Your text stays here until it's ready.</small></div>`);
    box.readOnly = true; box.classList.add("ai-busy");
  }
  function put(pid, before, r, write){
    if(write === "direct"){
      Object.assign(F, {before, after: r.script, pid, for: r.script, pasted: false});
      box.value = r.script; draft.set(r.script); parseNow(); box.classList.remove("flash"); void box.offsetWidth; box.classList.add("flash");
      show("done", `<div class="fb-t"><b>Narration directed: ${r.marked} of ${r.lines} sentences have something special, the rest follow their slide's feeling. Every word kept.</b>
        <small>${esc(r.story)}${r.cost ? ` (About $${r.cost.toFixed(2)} of Claude.)` : ""} Put the cursor in a slide and press <b style="display:inline">Hear this slide</b>.</small></div>` + btn("undo", "Undo") + btn("close", "Dismiss", "link"));
      return;
    }
    Object.assign(F, {before, after: r.script, pid, for: r.script, pasted: false});
    box.value = r.script; draft.set(r.script); parseNow(); box.classList.remove("flash"); void box.offsetWidth; box.classList.add("flash");
    const look = [...r.changed.map(c => `<li>Not word for word: “${esc(c)}”</li>`), ...r.missing.map(c => `<li>Left out: “${esc(c)}”</li>`), ...r.notes.map(n => `<li>${esc(n)}</li>`)];
    const off = r.changed.length + r.missing.length, same = write ? "new narration, from your text" : off ? `${off} to check` : "every spoken word kept";
    show("done", `<div class="fb-t"><b>${write ? "Script written" : "Formatted"}: ${r.slides} slide${r.slides === 1 ? "" : "s"}, ${r.lines} sentence${r.lines === 1 ? "" : "s"}, ${same}.</b>
      <small>${r.cost ? `About $${r.cost.toFixed(2)} of Claude. ` : ""}Want it to sound different? Use the <b style="display:inline">Tone</b> menu above.</small></div>`
      + btn("undo", "Undo") + btn("close", "Dismiss", "link") + (look.length ? `<details ${off ? "open" : ""}><summary>${look.length} thing${look.length === 1 ? "" : "s"} to check</summary><ul>${look.join("")}</ul></details>` : ""));
  }
  async function run(mode){
    const pid = W.project, before = box.value, write = mode === "direct" ? "direct" : mode === "write"; if(!before.trim() || W.viewing) return;
    if(F.job){ toast("Still working on your other module. Try again when it's done."); return; }
    F.job = {pid, write}; working(write);
    const end = () => { F.job = null; if(W.project === pid){ box.readOnly = !!W.viewing; box.classList.remove("ai-busy"); F.state = ""; } };
    try{
      const {id} = await post("/api/write/format", {script: before, mode, project_id: pid, wish: mode === "direct" ? F.wish || "" : ""}); let j;
      for(;;){ j = await api(`/api/write/format/${id}`); if(j.status !== "running") break;
        const w = $("#fmtWhere"); if(w && j.letters > 200) w.textContent = `${Math.round(j.letters / 6).toLocaleString()} words written so far.`;
        await new Promise(r => setTimeout(r, 600)); }
      if(j.status === "failed") throw new Error(j.error);
      end();
      if(W.project !== pid){ F.ready[pid] = {before, r: j.result, write}; toast("Your script in the other module is ready. It goes in when you open it."); return; }
      if(box.value !== before){ hide(); toast("The script changed meanwhile, so the result wasn't put in."); return; }
      put(pid, before, j.result, write);
    }catch(err){
      end(); if(W.project !== pid){ toast("Your other module couldn't be formatted: " + err.message); return; }
      F.for = before; show("failed", `<div class="fb-t"><b>That didn't work.</b><small>${esc(err.message)}</small></div>` + btn(mode, "Try again") + btn("close", "Dismiss", "link"));
    }
  }
  bar.addEventListener("click", e => {
    const o = e.target.closest("[data-o]"), b = e.target.closest("[data-f]");
    if(o){
      const title = /^\s*title\s*:/im.test(box.value) ? box.value.trim() : "Title: " + ((W.current && W.current.name) || "Your title");
      const text = title + "\n// Open with a question or a situation.\n\n" + OUTLINES[o.dataset.o].map(x => { const [h, hint] = x.split("|"); return `## ${h}\n// ${hint || "what they do, and what they see"}\n`; }).join("\n");
      box.value = text; draft.set(text); parseNow(); hide(); F.for = text;
      const at = text.indexOf("\n\n## "); box.focus(); box.setSelectionRange(at + 1, at + 1); return;
    }
    if(!b) return; const act = b.dataset.f;
    if(act === "direct"){ const w = $("#dirWish"); if(w) F.wish = w.value; run(act); }
    else if(act === "format" || act === "write") run(act);
    else if(act === "hush"){ F.hushed.add(W.project); F.pasted = false; hide(); }
    else if(act === "undo" && bar.textContent.includes("Narration directed")){ box.value = F.before; draft.set(F.before); parseNow(); F.for = F.before; hide(); toast("The direction was taken out"); }
    else if(act === "undo"){ const t = F.before; box.value = t; draft.set(t); parseNow(); F.for = ""; F.pasted = true; F.state = ""; hide(); check(); toast("Back to what you pasted"); }
    else hide();
  });
  $("#wFormat").addEventListener("click", async () => {
    if(W.viewing){ toast("Go back to the current version first."); return; }
    if(F.state === "working") return;
    if(!bare(box.value).trim()){ toast("Paste a script or your notes into the box first."); box.focus(); return; }
    const look = await post("/api/write/look", {script: box.value}); F.hushed.delete(W.project); F.for = box.value; offer(look, true);
  });
  $("#wDirect").addEventListener("click", () => {
    if(W.viewing){ toast("Go back to the current version first."); return; }
    if(F.state === "working") return; F.for = box.value;
    show("offer", `<div class="fb-t"><b>Direct the narration</b><small>Claude reads the whole script as one story and marks how to tell it: a feeling for the video and each slide, pauses, stress, a laugh where it fits. Your words don't change, and you can undo it. Usually a few cents.</small>
      <input type="text" id="dirWish" class="dir-wish" maxlength="300" placeholder="How should it feel? Optional, e.g. warm and a little playful, building to the mission" aria-label="How should it feel?" value="${esc(F.wish || "")}"></div>` + btn("direct", "Direct it", "btn sm") + btn("close", "Not now", "link"));
    $("#dirWish").focus(); $("#dirWish").addEventListener("keydown", e => { if(e.key === "Enter"){ e.preventDefault(); F.wish = e.target.value; run("direct"); } });
  });

  /* hear the slide the cursor is in, in the voices the video will use */
  const hear = $("#wHear"); let hearing = 0;
  function cursorSlide(){
    const at = window.scriptEditor ? window.scriptEditor.state.selection.main.head : box.selectionStart, n = (box.value.slice(0, at).split("\n").slice(0, -1).concat(box.value.slice(box.value.lastIndexOf("\n", at - 1) + 1).split("\n")[0]).filter(l => /^(##\s|scene\s+\d+)/i.test(l))).length;
    return n ? `s${n}` : W.outline && !W.outline.intro.length ? "s1" : "s0";
  }
  $("#wHearBtn").addEventListener("click", async () => {
    const mine = ++hearing; hear.hidden = false; hear.innerHTML = `<span class="spin"></span><span>Getting the voice ready…</span>`;
    try{
      let j = await post("/api/write/hear", {script: box.value, slide: cursorSlide()});
      const words = j.new ? `${j.new} new sentence${j.new === 1 ? "" : "s"} to voice` : "already voiced, so it's free";
      hear.innerHTML = `<span class="spin"></span><span>“${esc(j.title)}” with ${esc(j.voice)}: ${words}…</span>`;
      while(j.status === "running"){ await new Promise(r => setTimeout(r, 500)); if(mine !== hearing) return; j = await api(`/api/write/hear/${j.id}`); }
      if(j.status === "failed") throw new Error(j.error);
      hear.innerHTML = `<span>“${esc(j.title)}” · ${esc(j.voice)}</span><audio controls autoplay src="/api/write/hear/${j.id}/audio"></audio><button type="button" class="link" aria-label="Close the player">Close</button>`;
      hear.querySelector("button").onclick = () => { hearing++; hear.hidden = true; hear.innerHTML = ""; };
    }catch(err){ if(mine === hearing) hear.innerHTML = `<span class="err">${esc(err.message)}</span><button type="button" class="link" onclick="this.parentNode.hidden = true">Dismiss</button>`; }
  });
  $("#wGuideCopy").addEventListener("click", async () => {
    try{ await navigator.clipboard.writeText(await (await fetch("/api/write/ai-guide")).text()); toast("Copied. Paste it into the other AI, then tell it what the video is about."); }
    catch{ toast("Couldn't copy. Use Download instead."); }
  });
})();
