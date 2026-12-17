// The script assistant: a floating chat that builds the script with you and keeps tweaking it (and the slides) as you talk.
// It edits the script box on the Write page (with an undo); designing slides stays an explicit step.
const C = {open: false, busy: false, items: [], cost: 0, rec: null, listening: false, auto: (() => { try{ return localStorage.getItem("h2m-chat-auto") === "1"; }catch{ return false; } })()};
const aiEl = {panel: $("#aiPanel"), orb: $("#aiOrb"), log: $("#aiLog"), chips: $("#aiChips"), input: $("#aiInput"), send: $("#aiSend"), state: $("#aiState")};
// The conversation belongs to the module and is kept with it (on disk, not in the browser), so it is there on any device and after a reload.
const store = {
  async load(pid){
    try{
      const items = (await api(`/api/projects/${pid}/chat`)).items;
      if(items.length) return items;
      const old = JSON.parse(localStorage.getItem("h2m-chat:" + pid) || "[]");           // a conversation this browser kept before chats lived with the module
      if(old.length){ post(`/api/projects/${pid}/chat`, {items: old}, "PUT").catch(() => {}); return old; }
    }catch{}
    return [];
  },
  save(pid){
    pid = pid || chatFor; if(!pid) return;
    const items = C.items.filter(i => i.text || i.kind).slice(-60).map(({before, running, state, ...rest}) => rest);
    post(`/api/projects/${pid}/chat`, {items}, "PUT").catch(() => {});
  },
};
const STARTERS_NEW = ["Help me plan a module from scratch", "Write a 5 minute script on a topic", "I'll paste my notes"];
const STARTERS_HAVE = ["Make it shorter", "Make it more fun: a hook, a light joke and an ending that answers it", "Add a closing recap slide"];

/* a small, safe renderer for what the assistant writes: paragraphs, headings, lists (numbered, and one inside another), quotes, **bold**,
   *italic*, `code`, and lines of a script in the editor's colours. Everything is escaped first; nothing else becomes markup. */
const SCRIPT_LINE = /^\s*(say|show(?: now)?|hide|highlight|focus|image|map|subtitle|on[- ]screen)\s*:/i, SCRIPT_MORE = /^\s*(title|note|hold|voice|feel|companion|presenter)\s*:|^\s*\/\/|^##\s/i;
function scriptLine(raw){
  const t = raw.trim(), m = t.match(/^(?:([A-Z][\w'’-]{1,19}) (?:say|bubble|animate)|[A-Za-z][A-Za-z -]{1,12}?)\s*:/);
  const tags = h => h.replace(/\[[^\[\]]{1,40}\]/g, x => `<span class="t">${x}</span>`);
  if(/^##\s/.test(t)) return `<div class="slide">${esc(t)}</div>`;
  if(/^\/\//.test(t) || !m) return `<div class="${/^\/\//.test(t) ? "dir" : ""}">${tags(esc(t)) || "&nbsp;"}</div>`;
  const k = m[1] ? "char" : /^(show|hide|highlight|focus|on)/i.test(t) ? "seen" : /^(image|map)/i.test(t) ? "seen media" : /^(note|hold|voice|feel|companion|presenter)/i.test(t) ? "dir" : /^(title|subtitle)/i.test(t) ? "title" : "heard";
  return `<div class="${k}"><b>${esc(m[0])}</b>${tags(esc(t.slice(m[0].length)))}</div>`;
}
const scriptBlock = lines => `<div class="ai-script">${lines.map(scriptLine).join("")}</div>`;
function md(text){
  const inline = s => esc(s).split(/(`[^`]+`)/).map(p => /^`[^`]+`$/.test(p) ? `<code>${p.slice(1, -1)}</code>`
    : p.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/(^|[\s(])\*([^\s*][^*]*?)\*(?=[\s).,;:!?]|$)/g, "$1<em>$2</em>")).join("");
  const lines = String(text).split("\n"), out = []; let n = 0;
  const item = l => l.match(/^(\s*)(?:[-*•]|(\d{1,2})[.)])\s+(.*)/);
  function list(depth){                                                    // consecutive items; deeper ones belong to the item above them
    const first = item(lines[n]), num = !!first[2], rows = [];
    while(n < lines.length){
      const m = item(lines[n]);
      if(!m){ if(!lines[n].trim() && lines[n + 1] && item(lines[n + 1])){ n++; continue; } break; }
      if(m[1].length < depth || (m[1].length <= depth + 1 && !!m[2] !== num)) break;
      if(m[1].length > depth + 1 && rows.length){ rows[rows.length - 1] += list(m[1].length); continue; }
      rows.push(inline(m[3])); n++;
    }
    return `<${num ? `ol start="${+first[2]}"` : "ul"}>${rows.map(r => `<li>${r}</li>`).join("")}</${num ? "ol" : "ul"}>`;
  }
  while(n < lines.length){
    const l = lines[n], h = l.match(/^\s*#{1,4}\s+(.*)/);
    if(/^\s*```/.test(l)){                                                  // (a block still being written runs to the end)
      const body = []; n++; while(n < lines.length && !/^\s*```/.test(lines[n])) body.push(lines[n++]); n++;
      while(body.length && !body[body.length - 1].trim()) body.pop();
      out.push(body.some(x => SCRIPT_LINE.test(x) || /^##\s/.test(x)) ? scriptBlock(body) : `<pre>${esc(body.join("\n"))}</pre>`); continue;
    }
    if(SCRIPT_LINE.test(l)){ const body = []; while(n < lines.length && (SCRIPT_LINE.test(lines[n]) || SCRIPT_MORE.test(lines[n]))) body.push(lines[n++]); out.push(scriptBlock(body)); continue; }
    if(item(l)){ out.push(list(item(l)[1].length)); continue; }
    if(/^\s*>/.test(l)){ const body = []; while(n < lines.length && /^\s*>/.test(lines[n])) body.push(lines[n++].replace(/^\s*>\s?/, ""));
      out.push(body.some(x => SCRIPT_LINE.test(x)) ? scriptBlock(body) : `<blockquote>${body.filter(x => x.trim()).map(inline).join("<br>")}</blockquote>`); continue; }
    if(l.trim()) out.push(h ? `<h6>${inline(h[1])}</h6>` : `<p>${inline(l)}</p>`);
    n++;
  }
  return out.join("");
}
const isLong = t => t.length > 420 || t.split("\n").length > 7;

/* ---------- open and close ---------- */
function setOpen(on){
  C.open = on; aiEl.panel.hidden = !on; aiEl.orb.setAttribute("aria-expanded", on);
  aiEl.orb.setAttribute("aria-label", on ? "Close the script assistant" : "Open the script assistant"); aiEl.orb.classList.remove("hello");
  if(on){ render(); setTimeout(() => aiEl.input.focus(), 60); }
}
aiEl.orb.addEventListener("click", () => setOpen(!C.open));
$("#aiClose").addEventListener("click", () => { setOpen(false); aiEl.orb.focus(); });
$("#aiWide").addEventListener("click", () => aiEl.panel.classList.toggle("wide"));
$("#wAsk").addEventListener("click", () => setOpen(true));
addEventListener("keydown", e => { if(e.key === "Escape" && C.open && aiEl.panel.contains(document.activeElement)){ setOpen(false); aiEl.orb.focus(); } });
$("#aiNew").addEventListener("click", () => {
  if(C.busy) return;
  C.items = []; C.cost = 0; store.save(); try{ localStorage.removeItem("h2m-chat:" + chatFor); }catch{} render(); aiEl.input.focus();
});
setTimeout(() => { if(!C.open && document.body.dataset.page === "write"){ aiEl.orb.classList.add("hello"); setTimeout(() => aiEl.orb.classList.remove("hello"), 7000); } }, 1200);
// Opening another module brings its own conversation (and leaving for the module list closes the assistant). Not while a reply is on its way.
let chatFor = null;
async function switchChat(){
  if(chatFor === W.project || C.busy || C.items.some(i => i.running)) return;
  const pid = chatFor = W.project; C.cost = 0; C.items = []; C.stage = "";
  if(!pid){ if(C.open) setOpen(false); return; }
  const items = await store.load(pid);
  if(chatFor !== pid || W.project !== pid){ chatFor = null; return; }                // moved on while it loaded: try again for the new one
  C.items = [...items, ...C.items]; render();                                          // anything said while it loaded stays
}
setInterval(switchChat, 300);                                                          // (and straight away when a module opens: see showModule)

/* ---------- drawing the conversation ---------- */
const slideTitle = id => id === "s0" ? "Title slide" : ((W.outline && W.outline.slides.find(x => x.id === id)) || {}).title || id;
const SPARK = `<svg viewBox="0 0 16 16"><path d="M8 1.5l1.4 3.9L13.5 7 9.4 8.4 8 12.5 6.6 8.4 2.5 7l4.1-1.6z"/></svg>`;
const designed = () => !!(W.project && W.current && W.current.versions && W.current.versions.length);
function card(i, idx){
  if(i.kind !== "update") return "";
  const goTo = (id, title, text) => `<button type="button" class="ai-goto" data-goto="${esc(id)}" data-title="${esc(title)}" title="Show it in the script">${text}</button>`;
  const scriptRows = (i.changes || []).map(c => { const t = `${c.slide === "s0" ? "Title slide · " : ""}${esc(c.title)}`;
      return `<li><span class="tag ${c.kind}">${c.kind}</span>${c.kind === "removed" || i.undone ? `<span>${t}</span>` : goTo(c.slide, c.title, t)}</li>`; }).join("")
    || (i.summary || []).map(s => `<li><span>${esc(s)}</span></li>`).join("");
  const lookRows = (i.requests || []).map(r => `<li><span class="tag look">${r.slides.length ? r.slides.map(slideTitle).join(", ") : "all slides"}</span><span>${esc(r.request)}</span></li>`).join("");
  const title = scriptRows && lookRows ? "Script and look" : lookRows ? "Change to how it looks" : "Script updated";
  const busy = i.running, finished = i.done || i.failed;
  const status = i.undone ? "Undone. Your script is back as it was." : busy ? `<span class="spin"></span>${esc(i.state || "Starting…")}` : i.done ? `✓ ${esc(i.done)}` : i.failed ? esc(i.failed) : "";
  const go = designed() ? "Apply to slides" : "Design slides";
  const n = i.redesigns, cost = !designed() || n === undefined || i.undone || busy || finished ? "" : n === null ? `Applying this redesigns all the slides. About ${costOf(((W.outline || {}).slides || []).length || 6)}.`
    : n.length ? `Applying this redesigns ${n.length === 1 ? "1 slide" : n.length + " slides"}: ${n.map(slideTitle).join(", ")}. About ${costOf(n.length)}.` : "Applying this is free: no slide is redesigned.";
  const acts = i.undone || busy || i.done ? "" : `<div class="acts"><button type="button" class="go" data-act="apply">${i.failed ? "Try again" : go}</button>${i.before != null && !i.failed ? `<button type="button" data-act="undo">Undo</button>` : ""}</div>`;
  return `<div class="ai-card" data-i="${idx}"><h5>${SPARK.replace("<svg", '<svg stroke="none" fill="currentColor"')}${title}</h5><ul>${scriptRows}${lookRows}</ul>
    ${status ? `<div class="quiet${i.failed ? " bad" : ""}">${status}</div>` : ""}${cost ? `<div class="quiet">${esc(cost)}</div>` : ""}${acts}</div>`;
}
function render(){
  const log = aiEl.log, atEnd = log.scrollHeight - log.scrollTop - log.clientHeight < 80 || !log.children.length;
  if(!C.items.length){
    const have = /^##\s/m.test(box.value);                                  // a script with slides in it (a new module is only its title)
    log.innerHTML = `<div class="ai-hello"><div class="big">${have ? "Let's improve your script." : "What's the video about?"}</div>
      <p>${have ? "Ask for changes in plain words: tone, length, a new slide, a stronger opening, or how a slide should look." : "Tell me the topic and who it's for, and I'll write a first draft. Then we'll tweak it together."}</p></div>`;
    renderChips(have ? STARTERS_HAVE : STARTERS_NEW);
  }else{
    // only things that have not been on screen yet fade in, so a streaming reply doesn't flicker as it grows
    const fresh = i => { const n = !i.shown; return n ? " new" : ""; };
    let open = false, spoke = false;                                        // a turn: what you asked, the answer, and what came of it
    const html = C.items.map((i, k) => {
      const h = i.kind === "media" ? (typeof mediaCard === "function" ? mediaCard(i).replace('class="ai-card media"', `class="ai-card media${fresh(i)}"`) : "")
        : i.kind ? card(i, k).replace('class="ai-card"', `class="ai-card${fresh(i)}"`)
        : i.role === "user" ? `<div class="ai-msg user${fresh(i)}${isLong(i.text) ? (i.open ? " long" : " long cut") : ""}">${(i.images || []).map(m => `<img class="ai-msg-img" src="${m.preview}" alt="${esc(m.name)}">`).join("")}${(i.docs || []).map(d => `<span class="ai-doc">${esc(d.name)}</span>`).join("")}<div class="ai-said">${esc(i.text).replace(/\n/g, "<br>")}</div>${isLong(i.text) ? `<button type="button" class="ai-more" data-more="${k}" aria-expanded="${!!i.open}">${i.open ? "Show less" : "Show more"}</button>` : ""}</div>`
        : i.error ? `<div class="ai-msg err${fresh(i)}">${esc(i.text)}</div>` : i.text ? `<div class="ai-msg bot${fresh(i)}">${md(i.text)}</div>` : "";
      if(h) i.shown = true;
      if(!h) return "";
      const mine = i.role === "user", turn = mine || !open ? `${open ? "</section>" : ""}<section class="ai-turn">` : "";
      if(turn){ open = true; spoke = false; }
      const who = !mine && !spoke ? `<div class="ai-who">${SPARK}Assistant</div>` : ""; if(!mine) spoke = true;
      return turn + who + h;
    }).join("");
    const replied = C.items.at(-1) && C.items.at(-1).streaming && C.items.at(-1).text;
    log.innerHTML = html + (C.busy && !spoke && open ? `<div class="ai-who">${SPARK}Assistant</div>` : "")
      + (C.busy && !replied ? `<div class="ai-typing" aria-label="Thinking"><i></i><i></i><i></i></div>` : "")
      + (C.busy && replied ? `<div class="ai-working"><span class="spin"></span>${esc(C.stage && C.stage !== "Replying…" ? C.stage : "Still working…")} Not done yet.</div>` : "") + (open ? "</section>" : "");
    const lastBot = [...C.items].reverse().find(i => i.role === "assistant" && !i.kind && !i.error);
    renderChips(!C.busy && lastBot && lastBot === C.items.filter(i => !i.kind).at(-1) && lastBot.suggestions ? lastBot.suggestions : []);
  }
  $("#aiAutoRow").hidden = !designed() || !!W.viewing;
  aiEl.input.disabled = !!W.viewing; aiEl.input.placeholder = W.viewing ? "Go back to the current version to talk to me" : (C.attach && C.attach.length) ? "Say what to do with it…" : "Tell me what to write or change…";
  aiEl.panel.classList.toggle("busy", C.busy || !!C.applying);
  aiEl.send.disabled = C.busy || !!C.applying || !!W.viewing;
  if(C.applying && !W.viewing) aiEl.input.placeholder = "Wait for the slides to finish updating…";
  $("#aiModule").textContent = W.current ? W.current.name : "";
  aiEl.state.textContent = C.busy || C.applying ? (C.stage || "Thinking…") : C.cost ? `Ready · about $${C.cost.toFixed(2)} this chat` : "Ready when you are";
  if(atEnd) log.scrollTop = log.scrollHeight;
}
function renderChips(list){
  const key = list.join("|"); if(aiEl.chips.dataset.key === key) return;
  aiEl.chips.dataset.key = key; aiEl.chips.classList.add("new"); aiEl.chips.innerHTML = list.map(t => `<button type="button">${esc(t)}</button>`).join("");
}
$("#aiAuto").checked = C.auto;
$("#aiAuto").addEventListener("change", e => { C.auto = e.target.checked; try{ localStorage.setItem("h2m-chat-auto", C.auto ? "1" : "0"); }catch{} });
aiEl.chips.addEventListener("click", e => {
  const b = e.target.closest("button"); if(!b || C.busy) return;
  if(b.textContent === "I'll paste my notes"){ aiEl.input.value = "Here are my notes:\n\n"; aiEl.input.focus(); autosize(); return; }
  sendMessage(b.textContent);
});

/* ---------- talking to Claude ---------- */
function autosize(){
  if(!aiEl.input.value){ aiEl.input.style.height = ""; return; }          // empty: one row, whatever the panel is doing
  aiEl.input.style.height = "auto"; aiEl.input.style.height = Math.min(140, aiEl.input.scrollHeight) + "px";
}
aiEl.input.addEventListener("input", autosize);
aiEl.input.addEventListener("keydown", e => { if(e.key === "Enter" && !e.shiftKey && !e.isComposing){ e.preventDefault(); $("#aiForm").requestSubmit(); } });
$("#aiForm").addEventListener("submit", e => { e.preventDefault(); const t = aiEl.input.value.trim() || ((C.attach || []).length ? "Here is an image." : ""); if(t && !C.busy) sendMessage(t); });

const VIEWING = "You're viewing an earlier version. Go back to the current one to make changes.";
async function sendMessage(text){
  if(W.viewing){ toast(VIEWING); return; }
  if(C.listening) stopListening();
  const pid = W.project;                                       // this reply belongs to the module it was asked in, even if you move on
  aiEl.input.value = ""; autosize();
  const all = (C.attach || []).splice(0), att = all.filter(a => !a.doc), docs = all.filter(a => a.doc).map(({id, name, words}) => ({id, name, words})); $("#aiDropNote").hidden = true; if(typeof renderAttach === "function") renderAttach();
  const papers = docs.length ? `\n\n(Document${docs.length > 1 ? "s" : ""} dropped: ${docs.map(d => `“${d.name}”`).join(", ")})` : "";
  const said = att.length || docs.length ? `${text}\n\n(Attached: ${att.map(a => `“${a.name}”` + ((a.at || "").trim() ? ` → show it at the words “${a.at.trim()}”` : "")).join("; ")})`.replace("\n\n(Attached: )", "") + papers : text;
  C.items.push({role: "user", text, images: att.map(a => ({id: a.id, name: a.name, preview: a.preview})), docs, said}); C.busy = true; C.stage = "Thinking…";
  const bot = {role: "assistant", text: "", streaming: true}; C.items.push(bot); render();
  aiProgress("reply", "The assistant is working on it. Wait for it to finish before editing your script.");
  const history = C.items.filter(i => !i.kind && !i.error && i !== bot && i.text).map(i => ({role: i.role, content: i.said || i.text}));
  try{
    const {id} = await post("/api/write/chat", {messages: history, script: box.value, project_id: W.project, attachments: att.map(a => a.id), documents: C.items.flatMap(i => (i.docs || []).map(d => d.id)), viewing: W.seen || null});
    let j;
    for(;;){
      await new Promise(r => setTimeout(r, 350));
      j = await api(`/api/write/chat/${id}`);
      if(j.stage && j.status === "running" && C.stage !== j.stage){ C.stage = j.stage; render(); }
      if(j.reply && j.reply !== bot.text){ bot.text = j.reply; C.stage = j.status === "running" ? (j.stage || "Replying…") : C.stage; render(); }
      else if(j.status === "running" && bot.text && !j.writing && C.stage !== "Finishing up…"){ C.stage = "Finishing up…"; render(); }
      if(j.writing && j.status === "running" && !C.writing){ C.writing = true; aiProgress("script", "Writing the changes into your script… your script updates here when it's done."); }
      if(j.status !== "running") break;
    }
    if(j.status === "failed") throw new Error(j.error);
    const r = j.result; bot.text = r.reply; bot.streaming = false; bot.suggestions = r.suggestions; C.cost += r.cost || 0;
    let before = null;
    const here = W.project === pid;
    if(r.script && here){
      before = box.value; box.value = r.script; draft.set(r.script); parseNow();
      box.classList.remove("flash"); void box.offsetWidth; box.classList.add("flash");
    }
    if(r.media && r.media.length){ C.items.push({kind: "media", media: r.media}); if(typeof loadMedia === "function") loadMedia(); }
    const auto = C.auto && designed() && here;
    if((r.script && here) || r.visual_requests.length){
      const c = {kind: "update", changes: r.changes, summary: r.summary, requests: r.visual_requests, redesigns: r.redesigns, before};
      C.items.push(c);
      if(auto) setTimeout(() => applyCard(c), 0);
    }
    if(!here) aiProgress(null);
    else if(auto && ((r.script) || r.visual_requests.length)) aiProgress("slides", "Script updated. Now updating the slides…");
    else if(r.script) aiProgress("done", designed() ? "Script updated by the assistant. Press “Apply to slides” in the chat, or “Update slides”, to see it in the slides." : "Script updated by the assistant.", {noSlides: true, hideAfter: designed() ? 0 : 8000});
    else if(r.visual_requests.length) aiProgress("info", "The assistant suggested a change to how the slides look. Press “Apply to slides” in the chat to make it.");
    else aiProgress("info", "Nothing in your script changed. See the assistant's reply.", {hideAfter: 6000});
  }catch(err){
    C.items = C.items.filter(i => i !== bot); C.items.push({role: "assistant", error: true, text: err.message});
    aiProgress("failed", "The assistant couldn't finish: " + err.message + " Your script wasn't changed.");
  }finally{
    C.busy = false; C.stage = ""; C.writing = false; bot.streaming = false; store.save(pid); render(); if(C.open) aiEl.input.focus();
  }
}

/* ---------- what the assistant is doing, shown over the script until everything is finished ---------- */
const AI_STEPS = ["reply", "script", "slides"];
function aiProgress(step, text, opts = {}){
  const b = $("#wAiBanner"); clearTimeout(aiProgress.t);
  if(!step){ b.hidden = true; box.classList.remove("ai-busy"); box.readOnly = !!W.viewing; return; }
  const working = !["done", "info", "failed"].includes(step);
  b.hidden = false; b.className = `ai-banner ${working ? "working" : step}`;
  b.querySelector(".ab-text").innerHTML = (working ? `<span class="spin"></span>` : step === "done" ? "✓ " : "") + esc(text);
  const at = AI_STEPS.indexOf(step), skip = opts.noSlides;
  b.querySelector(".ab-steps").hidden = !working && step !== "done";
  b.querySelectorAll(".ab-steps li").forEach((li, k) => {
    const n = AI_STEPS.indexOf(li.dataset.step);
    li.className = step === "done" ? (skip && li.dataset.step === "slides" ? "skip" : "ok") : n < at ? "ok" : n === at ? "on" : (skip && li.dataset.step === "slides" ? "skip" : "");
  });
  box.classList.toggle("ai-busy", working && step !== "slides"); box.readOnly = !!W.viewing || (working && step !== "slides");   // while it writes, the script can't change under you
  if(opts.hideAfter) aiProgress.t = setTimeout(() => aiProgress(null), opts.hideAfter);
}
$("#wAiBanner .ab-x").addEventListener("click", () => aiProgress(null));

/* ---------- the buttons on a card ---------- */
async function applyCard(i){
  if(i.running) return;
  if(W.viewing){ toast(VIEWING); return; }
  if(!designed()){                                            // nothing designed yet: the page's own Design button does it
    if($("#wDesign").disabled){ toast(W.busy ? "Claude is still designing. Try again when it finishes." : !W.keySet ? "Add your Anthropic API key in Settings first." : "The slides already match your script."); return; }
    $("#wDesign").click(); setOpen(false); return;
  }
  if(W.busy){ toast("Claude is still designing. Try again when it finishes."); return; }
  i.running = true; i.failed = ""; i.state = "Starting…"; C.applying = true; render();
  aiProgress("slides", "Updating the slides… you can read the new script meanwhile.");
  try{
    const r = await post(`/api/projects/${W.project}/apply`, {script: box.value, requests: i.requests || []});
    if(!r.job){ i.running = false; i.done = "The slides already match."; C.applying = false; aiProgress("done", "Done. The slides already match your script.", {hideAfter: 6000}); store.save(); render(); return; }
    trackJob(r.job, W.project, true);                          // the page shows the same progress; this keeps the chat in step
    for(;;){
      await new Promise(res => setTimeout(res, 1200));
      const j = await api(`/api/write/jobs/${r.job.id}`);
      i.state = `${Math.round(j.progress * 100)}% · ${j.status === "queued" ? "Waiting for the previous design" : j.label}`; C.stage = `Updating slides · ${Math.round(j.progress * 100)}%`; render();
      aiProgress("slides", `Updating the slides · ${Math.round(j.progress * 100)}% · ${j.status === "queued" ? "waiting for the previous design" : j.label}`);
      if(j.status === "done"){ i.running = false; i.done = r.changed && r.changed.length ? `Done. Script and slides updated (${r.changed.length} redesigned).` : "Done. Script and slides updated."; delete i.before;
        if(j.checked) i.done = j.checked.done ? `Done and checked: ${j.checked.seen}` : `Updated, but not quite there: ${j.checked.seen} Tell me what to change, or use Report a problem.`;
        aiProgress("done", i.done, {hideAfter: 10000}); break; }
      if(j.status === "failed") throw new Error(j.error || "The design failed");
    }
  }catch(err){ i.running = false; i.failed = err.message; aiProgress("failed", "Updating the slides failed: " + err.message); }
  C.applying = false; C.stage = ""; store.save(); render();
}

// a slide named on a card: show it in the script (found by its heading, since numbers move as slides come and go)
function showSlide(id, title){
  const heads = [], lines = box.value.split("\n"); let at = 0;
  for(const l of lines){ if(/^(##\s|scene\s+\d+)/i.test(l)) heads.push({at, end: at + l.length, t: l.replace(/^(##\s*|scene\s+\d+\s*[:.–—-]?\s*)/i, "").trim()}); at += l.length + 1; }
  const h = id === "s0" ? {at: 0, end: lines[0].length} : heads.find(x => x.t === title) || heads[+id.slice(1) - 1];
  if(!h){ toast("That slide isn't in the script any more."); return; }
  if(innerWidth <= 640) setOpen(false);                                      // on a phone the assistant covers the script
  const v = window.scriptEditor; (v ? v.dom : box).scrollIntoView({block: "center"});
  if(!v){ box.focus(); box.setSelectionRange(h.at, h.end); return; }
  const folds = []; CM.foldedRanges(v.state).between(h.at, h.end + 1, (from, to) => { folds.push(CM.unfoldEffect.of({from, to})); });
  v.dispatch({selection: {anchor: h.at, head: h.end}, effects: [...folds, CM.EditorView.scrollIntoView(h.at, {y: "center"})]}); v.focus();
}
aiEl.log.addEventListener("click", e => {
  const m = e.target.closest("[data-more]"), g = e.target.closest("[data-goto]");
  if(m){ const i = C.items[+m.dataset.more]; i.open = !i.open; const y = aiEl.log.scrollTop; render(); aiEl.log.scrollTop = y; }
  if(g) showSlide(g.dataset.goto, g.dataset.title);
});
aiEl.log.addEventListener("click", async e => {
  const b = e.target.closest("[data-act]"); if(!b) return;
  const i = C.items[+b.closest(".ai-card").dataset.i];
  if(W.viewing){ toast(VIEWING); return; }
  if(b.dataset.act === "undo"){ box.value = i.before; draft.set(i.before); parseNow(); i.undone = true; delete i.before; store.save(); render(); toast("Script restored"); }
  if(b.dataset.act === "apply") applyCard(i);
});

/* ---------- speaking instead of typing ---------- */
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
function stopListening(){ try{ C.rec && C.rec.stop(); }catch{} C.listening = false; $("#aiMic").classList.remove("on"); $("#aiMic").setAttribute("aria-label", "Speak your message"); }
if(SR){
  const mic = $("#aiMic"); mic.hidden = false;
  mic.addEventListener("click", () => {
    if(C.listening){ stopListening(); return; }
    const rec = C.rec = new SR(); rec.lang = navigator.language || "en-US"; rec.interimResults = true; rec.continuous = true;
    const base = aiEl.input.value ? aiEl.input.value.replace(/\s*$/, " ") : "";
    rec.onresult = ev => { aiEl.input.value = base + [...ev.results].map(r => r[0].transcript).join(" ").trim(); autosize(); };
    rec.onend = () => { C.listening = false; mic.classList.remove("on"); };
    rec.onerror = ev => { C.listening = false; mic.classList.remove("on"); if(ev.error === "not-allowed") toast("Allow the microphone in your browser to speak."); };
    try{ rec.start(); C.listening = true; mic.classList.add("on"); mic.setAttribute("aria-label", "Stop listening"); }catch{}
  });
}
