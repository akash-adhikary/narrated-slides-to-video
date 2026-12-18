// The Settings page: the Anthropic API key and the brand kit.
const PRESETS = {
  dark:  {background: "#0f1222", text: "#f4f5fa", accent: "#7c83ff", accent2: "#3dd6c6"},
  light: {background: "#ffffff", text: "#14161f", accent: "#4b4de0", accent2: "#0e9f97"},
};
const settings = {brand: null, saveTimer: null};

/* ---------- API key ---------- */
function savedKey(k){                       // a key's status in the hosted Studio, where nothing of the team's keys is shown
  if(k.source === "yours") return `Your own key <code>${esc(k.masked)}</code> · used only for your work`;
  if(k.source === "team") return "Using the team's key, which is never shown. Paste your own below to use that instead, for your work only.";
  if(k.source === "settings" && !k.masked) return "A team key is saved. It's never shown, even here.";
  if(k.source === "environment" && !k.masked) return "Set on the server. It's never shown.";
  return "";
}
function showKey(k){
  const el = $("#keyStatus");
  el.className = "key-status" + (k.set ? " ok" : "");
  el.innerHTML = !k.set ? "No key yet. Paste one below to design slides from scripts."
    : savedKey(k) || (k.source === "settings" ? `Saved key <code>${esc(k.masked)}</code>`
    : `Using <code>ANTHROPIC_API_KEY</code> from this computer's environment (<code>${esc(k.masked)}</code>). A key saved here takes priority.`);
  $("#keyRemove").hidden = !(k.set && ["settings", "yours"].includes(k.source));
}
$("#keyForm").addEventListener("submit", async e => {
  e.preventDefault();
  const key = $("#keyInput").value.trim();
  if(!key){ toast("Paste a key first"); return; }
  $("#keySave").disabled = true; $("#keySave").textContent = "Verifying…";
  try{
    showKey(await api("/api/settings/api-key", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({key})}));
    $("#keyInput").value = ""; toast("Key saved and verified");
  }catch(err){ toast(err.message); }
  finally{ $("#keySave").disabled = false; $("#keySave").textContent = "Save and verify"; }
});
$("#keyTest").addEventListener("click", async () => {
  $("#keyTest").textContent = "Testing…";
  try{ await api("/api/settings/api-key/test", {method: "POST"}); toast("Connected to Anthropic"); }
  catch(err){ toast(err.message); }
  finally{ $("#keyTest").textContent = "Test connection"; }
});
$("#keyRemove").addEventListener("click", async () => {
  if(!confirm("Remove the saved API key from this computer?")) return;
  showKey(await api("/api/settings/api-key", {method: "DELETE"})); toast("Saved key removed");
});

/* ---------- brand kit ---------- */
function fillBrand(b){
  settings.brand = b;
  document.querySelectorAll("#brandForm [data-k]").forEach(el => el.value = b[el.dataset.k] ?? "");
  document.querySelectorAll("#bStyle button").forEach(x => x.setAttribute("aria-checked", x.dataset.v === b.style));
  for(const [box, rm, src] of [["#logoBoxDark", "#logoRemoveDark", b.logo_on_dark || b.logo], ["#logoBoxLight", "#logoRemoveLight", b.logo_on_light || b.logo]]){
    $(box).innerHTML = src ? `<img src="${esc(src)}" alt="Logo">` : "No logo";
    $(rm).hidden = !src;
  }
  showKitCurrent(b);
}
function previewBrand(){
  const f = $("#brandFrame");
  f.onload = () => f.contentWindow.postMessage({html2mp4: "go", pos: 3}, "*");   // a content slide, fully revealed
  f.src = `/api/settings/brand-preview?v=${Date.now()}`;
}
async function saveBrand(changes){
  try{ fillBrand(await api("/api/settings/brand", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify(changes)})); previewBrand(); }
  catch(err){ toast(err.message); }
}
function queueSave(changes){
  Object.assign(settings.pending ??= {}, changes);
  clearTimeout(settings.saveTimer);
  settings.saveTimer = setTimeout(() => { const c = settings.pending; settings.pending = null; saveBrand(c); }, 350);
}
document.querySelectorAll("#brandForm [data-k]").forEach(el =>
  el.addEventListener(el.tagName === "SELECT" ? "change" : "input", () => queueSave({[el.dataset.k]: el.value})));
document.querySelectorAll("#bStyle button").forEach(b => b.addEventListener("click", () => saveBrand({style: b.dataset.v, ...PRESETS[b.dataset.v]})));
for(const input of [$("#logoInputDark"), $("#logoInputLight")]) input.addEventListener("change", async e => {
  const f = e.target.files[0]; if(!f) return;
  const fd = new FormData(); fd.append("file", f);
  try{ fillBrand(await api(`/api/settings/logo?slot=${input.dataset.slot}`, {method: "POST", body: fd})); previewBrand(); toast("Logo added"); }
  catch(err){ toast(err.message); }
  e.target.value = "";
});
for(const btn of [$("#logoRemoveDark"), $("#logoRemoveLight")]) btn.addEventListener("click", async () => {
  fillBrand(await api(`/api/settings/logo?slot=${btn.dataset.slot}`, {method: "DELETE"})); previewBrand();
});
$("#brandReset").addEventListener("click", async () => {
  if(!confirm("Reset colours, fonts, footer text and logo to the default look?")) return;
  fillBrand(await api("/api/settings/brand/reset", {method: "POST"})); previewBrand();
});

/* ---------- brand kit import ---------- */
const kit = {p: null, style: "dark", roles: null, role: "background", fonts: []};
const ROLE_NAMES = {background: "Background", text: "Text", accent: "Accent", accent2: "Second accent"};

function showKitCurrent(b){
  const el = $("#kitCurrent");
  if(!b.kit_name && !(b.palette || []).length){ el.hidden = true; return; }
  el.hidden = false;
  el.innerHTML = `<div class="mini-swatches">${(b.palette || []).slice(0, 6).map(c => `<i style="background:${esc(c.hex)}"></i>`).join("")}</div>
    <div class="grow"><b>${esc(b.kit_name || "Imported brand kit")}</b><small>${(b.palette || []).length} colours · ${esc(b.heading_font)} and ${esc(b.body_font)}
    · ${(b.rules || []).length} design rules${b.reference ? ` · style reference: ${esc(b.reference)}` : ""}</small></div>
    <button class="link" type="button" id="kitRemove">Remove</button>`;
  $("#kitRemove").onclick = async () => {
    if(!confirm("Remove the imported palette, design rules and style reference? Your colours, fonts and logos stay as they are.")) return;
    fillBrand(await api("/api/brandkit/remove", {method: "POST"})); toast("Brand kit removed");
  };
}

async function walk(entry, path = ""){
  if(entry.isFile) return [{file: await new Promise((ok, no) => entry.file(ok, no)), path: path + entry.name}];
  const reader = entry.createReader(), out = [];
  for(;;){
    const batch = await new Promise((ok, no) => reader.readEntries(ok, no));
    if(!batch.length) break;
    for(const e of batch) out.push(...await walk(e, `${path}${entry.name}/`));
  }
  return out;
}

async function analyzeKit(items){
  items = items.filter(({path}) => !path.split("/").some(p => p.startsWith(".")));
  if(!items.length) return;
  const drop = $("#kitDrop"), text = drop.querySelector("strong");
  drop.classList.add("busy");
  text.textContent = items.some(i => /\.pdf$/i.test(i.path)) ? "Reading your brand kit… Claude is reading the guidelines (about 30 seconds)" : "Reading your brand kit…";
  const fd = new FormData();
  items.forEach(({file, path}) => fd.append("files", file, path));
  try{ kit.p = await api("/api/brandkit/analyze", {method: "POST", body: fd}); openReview(); }
  catch(err){ toast(err.message); }
  finally{ drop.classList.remove("busy"); text.textContent = "Import a brand kit"; }
}

function openReview(){
  const p = kit.p;
  kit.style = "dark"; kit.role = "background"; kit.roles = {dark: {...p.dark}, light: {...p.light}};
  $("#kitName").textContent = p.kit_name || "Brand kit";
  const src = [];
  if(p.sources.pdf) src.push(p.sources.ai ? `<span class="ai">Guidelines read by Claude</span>` : "<span>Guidelines (basic scan)</span>");
  if(p.sources.logos) src.push(`<span>${p.sources.logos} logos</span>`);
  if(p.sources.fonts) src.push(`<span>${p.sources.fonts} font ${p.sources.fonts === 1 ? "family" : "families"}</span>`);
  if(p.sources.module) src.push("<span>1 module</span>");
  $("#kitSources").innerHTML = src.join("");
  $("#kitPalette").innerHTML = p.palette.map(c => `<button type="button" class="swatch" data-hex="${esc(c.hex)}" title="${esc(c.usage || c.group)}">
    <i style="background:${esc(c.hex)}"></i>${esc(c.name)} <small>${esc(c.hex)}</small></button>`).join("") || "<small class='hint'>No colours found.</small>";
  const fonts = [...new Set([...p.font_names, ...kit.fonts])];
  for(const [sel, val] of [["#kitHead", p.heading_font], ["#kitBody", p.body_font]])
    $(sel).innerHTML = fonts.map(f => `<option ${f === val ? "selected" : ""}>${esc(f)}</option>`).join("");
  const logoOpts = sel => `<option value="">No logo</option>` + p.logos.map(l =>
    `<option value="${l.id}" ${l.id === sel ? "selected" : ""}>${esc(l.name)} · ${l.tone === "light" ? "light" : "dark"} ${l.kind}</option>`).join("");
  $("#kitLogoDark").innerHTML = logoOpts(p.logo_on_dark); $("#kitLogoLight").innerHTML = logoOpts(p.logo_on_light);
  $("#kitRules").innerHTML = p.rules.map(r => `<li>${esc(r)}</li>`).join("");
  $("#kitRulesWrap").hidden = !p.rules.length; $("#kitRulesCount").textContent = p.rules.length || "";
  $("#kitRefWrap").hidden = !p.reference; if(p.reference) $("#kitRefName").textContent = p.reference.name;
  $("#kitNotes").textContent = p.notes.join(" ");
  renderRoles(); renderLogoThumbs();
  $("#kitReview").hidden = false;
  $("#kitReview").scrollIntoView({behavior: "smooth", block: "start"});
}
function renderRoles(){
  document.querySelectorAll("#kitStyle button").forEach(x => x.setAttribute("aria-checked", x.dataset.v === kit.style));
  const r = kit.roles[kit.style];
  $("#kitRoles").innerHTML = Object.entries(ROLE_NAMES).map(([k, label]) =>
    `<button type="button" class="role" data-role="${k}" aria-pressed="${k === kit.role}"><i style="background:${esc(r[k])}"></i><span>${label}<small>${esc(r[k])}</small></span></button>`).join("");
}
function renderLogoThumbs(){
  const by = Object.fromEntries(kit.p.logos.map(l => [l.id, l]));
  const d = by[$("#kitLogoDark").value], l = by[$("#kitLogoLight").value];
  $("#kitLogoThumbs").innerHTML = (d ? `<div class="on-dark"><img src="${esc(d.data_uri)}" alt=""></div>` : "") + (l ? `<div class="on-light"><img src="${esc(l.data_uri)}" alt=""></div>` : "");
}
$("#kitRoles").addEventListener("click", e => { const b = e.target.closest(".role"); if(b){ kit.role = b.dataset.role; renderRoles(); } });
$("#kitPalette").addEventListener("click", e => { const b = e.target.closest(".swatch"); if(b){ kit.roles[kit.style][kit.role] = b.dataset.hex; renderRoles(); } });
document.querySelectorAll("#kitStyle button").forEach(b => b.addEventListener("click", () => { kit.style = b.dataset.v; renderRoles(); }));
$("#kitLogoDark").addEventListener("change", renderLogoThumbs); $("#kitLogoLight").addEventListener("change", renderLogoThumbs);
$("#kitCancel").addEventListener("click", () => { $("#kitReview").hidden = true; kit.p = null; });
$("#kitApply").addEventListener("click", async () => {
  $("#kitApply").disabled = true;
  try{
    const b = await api("/api/brandkit/apply", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({id: kit.p.id, choices: {
      style: kit.style, ...kit.roles[kit.style], heading_font: $("#kitHead").value, body_font: $("#kitBody").value,
      logo_on_dark: $("#kitLogoDark").value, logo_on_light: $("#kitLogoLight").value, use_reference: $("#kitRef").checked}})});
    $("#kitReview").hidden = true; kit.p = null;
    await pageHooks.settings(); fillBrand(b); toast("Brand kit applied");
    $("#hBrand").scrollIntoView({behavior: "smooth"});
  }catch(err){ toast(err.message); }
  finally{ $("#kitApply").disabled = false; }
});
const kitDrop = $("#kitDrop");
["dragenter", "dragover"].forEach(ev => kitDrop.addEventListener(ev, e => { e.preventDefault(); kitDrop.classList.add("over"); }));
["dragleave", "drop"].forEach(ev => kitDrop.addEventListener(ev, () => kitDrop.classList.remove("over")));
kitDrop.addEventListener("drop", async e => {
  e.preventDefault();
  const entries = [...e.dataTransfer.items].map(i => i.webkitGetAsEntry && i.webkitGetAsEntry()).filter(Boolean);
  const items = entries.length ? (await Promise.all(entries.map(en => walk(en)))).flat() : [...e.dataTransfer.files].map(f => ({file: f, path: f.name}));
  analyzeKit(items);
});
$("#kitFolder").addEventListener("change", e => { analyzeKit([...e.target.files].map(f => ({file: f, path: f.webkitRelativePath || f.name}))); e.target.value = ""; });
$("#kitFiles").addEventListener("change", e => { analyzeKit([...e.target.files].map(f => ({file: f, path: f.name}))); e.target.value = ""; });

pageHooks.settings = async () => {
  try{
    const s = await api("/api/settings");
    showKey(s.api_key);
    kit.fonts = s.fonts;
    for(const sel of [$("#fHead"), $("#fBody")]) sel.innerHTML = s.fonts.map(f => `<option>${esc(f)}</option>`).join("");
    fillBrand(s.brand); previewBrand();
  }catch(err){ toast(err.message); }
};

/* ---------- glossary ---------- */
const gloss = {pron: {}, timer: null};
function renderPron(){
  $("#pronList").innerHTML = Object.entries(gloss.pron).map(([w, s]) => `<div><span><b>${esc(w)}</b> is said <b>${esc(s)}</b></span><button type="button" data-w="${esc(w)}" aria-label="Remove">Remove</button></div>`).join("");
}
async function saveGloss(){
  const g = await api("/api/settings/glossary", {method: "PUT", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({pronunciations: gloss.pron, banned: $("#glBanned").value.split("\n")})});
  gloss.pron = g.pronunciations; renderPron();
}
$("#pronAdd").addEventListener("click", async () => {
  const w = $("#pronWritten").value.trim(), s = $("#pronSaid").value.trim();
  if(!w || !s){ toast("Fill in both boxes"); return; }
  gloss.pron[w] = s; $("#pronWritten").value = $("#pronSaid").value = ""; await saveGloss(); toast("Saved");
});
$("#pronList").addEventListener("click", async e => { const b = e.target.closest("button"); if(b){ delete gloss.pron[b.dataset.w]; await saveGloss(); } });
$("#glBanned").addEventListener("input", () => { clearTimeout(gloss.timer); gloss.timer = setTimeout(saveGloss, 600); });
const loadSettings = pageHooks.settings;
pageHooks.settings = async () => {
  await loadSettings();
  const g = await api("/api/settings/glossary"); gloss.pron = g.pronunciations; renderPron(); $("#glBanned").value = (g.banned || []).join("\n");
};


/* ---------- design quality ---------- */
const DQ_NOTES = {balanced: "Recommended. About 2 to 3 minutes and $0.60 for a six-slide module. Clean, consistent slides that pass every check.",
                  thorough: "Claude takes more care over each layout and illustration. About 4 minutes and $0.90 for a six-slide module."};
function showQuality(v){
  document.querySelectorAll("#dqSeg button").forEach(b => b.setAttribute("aria-checked", b.dataset.v === v));
  $("#dqNote").textContent = DQ_NOTES[v];
}
document.querySelectorAll("#dqSeg button").forEach(b => b.addEventListener("click", async () => {
  showQuality(b.dataset.v);
  try{ await api("/api/settings/design-quality", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({value: b.dataset.v})}); }
  catch(err){ toast(err.message); }
}));
/* ---------- motion ---------- */
const MV_NOTES = {lively: "Recommended. Entrances, drawn icons and arrows, count-ups, soft glows and gently moving backgrounds, so it feels like a video and not a slide deck.",
                  calm: "Entrances and slide changes only. Nothing loops or glows."};
function showMotion(v){
  document.querySelectorAll("#mvSeg button").forEach(b => b.setAttribute("aria-checked", b.dataset.v === v));
  $("#mvNote").textContent = MV_NOTES[v];
}
document.querySelectorAll("#mvSeg button").forEach(b => b.addEventListener("click", async () => {
  showMotion(b.dataset.v);
  try{ await api("/api/settings/motion", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({value: b.dataset.v})}); toast("Applies to slides you design from now on"); }
  catch(err){ toast(err.message); }
}));
function showTransition(v){ document.querySelectorAll("#trSeg button").forEach(b => b.setAttribute("aria-checked", b.dataset.v === v)); }
document.querySelectorAll("#trSeg button").forEach(b => b.addEventListener("click", async () => {
  showTransition(b.dataset.v);
  try{ await api("/api/settings/transition", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({value: b.dataset.v})}); toast("Applies the next time a module's slides are updated"); }
  catch(err){ toast(err.message); }
}));
function showBackground(v){ document.querySelectorAll("#bgSeg button").forEach(b => b.setAttribute("aria-checked", b.dataset.v === v)); }
document.querySelectorAll("#bgSeg button").forEach(b => b.addEventListener("click", async () => {
  showBackground(b.dataset.v);
  try{ await api("/api/settings/background", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({value: b.dataset.v})}); toast("Applies the next time a module's slides are updated"); }
  catch(err){ toast(err.message); }
}));
/* ---------- pacing ---------- */
const HD_NOTES = {standard: "About a second and a half after the last sentence of each slide, then the next slide appears.",
                  comfortable: "About 1.5 seconds longer on every slide, so the last graphic can be taken in before the slide changes.",
                  relaxed: "About 3 seconds longer on every slide. For dense slides, or viewers who like to read the screen."};
function showHold(v){
  document.querySelectorAll("#hdSeg button").forEach(b => b.setAttribute("aria-checked", b.dataset.v === v));
  $("#hdNote").textContent = HD_NOTES[v] + " Applies to the preview player and to new videos. A slide's own \u201cHold:\u201d line in the script wins.";
}
document.querySelectorAll("#hdSeg button").forEach(b => b.addEventListener("click", async () => {
  showHold(b.dataset.v);
  try{ await api("/api/settings/hold", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({value: b.dataset.v})}); toast("Saved. It applies from now on, no redesign needed."); }
  catch(err){ toast(err.message); }
}));
/* ---------- voice: default narrator, ElevenLabs key and model ---------- */
const voiceUI = {audio: null};
function showVoice(v){
  const k = v.elevenlabs_key, el = $("#elKeyStatus");
  el.className = "key-status" + (k.set ? " ok" : "");
  el.innerHTML = !k.set ? "No ElevenLabs key yet. Paste one below for the most natural voices. Until then the voice on this computer is used."
    : savedKey(k) || (k.source === "settings" ? `Saved key <code>${esc(k.masked)}</code>`
    : `Using <code>ELEVENLABS_API_KEY</code> from this computer's environment (<code>${esc(k.masked)}</code>).`);
  $("#elKeyRemove").hidden = !(k.set && ["settings", "yours"].includes(k.source));
  $("#elKeyTest").hidden = !k.set;
  const sel = $("#nvSelect"); sel.innerHTML = "";
  const groups = {};
  v.voices.forEach(x => { (groups[x.engine] = groups[x.engine] || []).push(x); });
  Object.entries(groups).forEach(([engine, list]) => {
    const g = document.createElement("optgroup"); g.label = engine;
    list.forEach(x => { const o = document.createElement("option"); o.value = x.id; o.textContent = `${x.name}${x.desc ? " · " + x.desc : ""}`; g.append(o); });
    sel.append(g);
  });
  sel.value = v.narrator;
  const el11 = v.narrator.startsWith("el:");
  $("#nvNote").textContent = el11 ? "An ElevenLabs voice: lifelike, with natural inflection. Each sentence is voiced once, then kept."
    : k.set ? "A voice on this computer (Kokoro): free and offline. Choose an ElevenLabs voice above for a more natural delivery."
    : "A voice on this computer (Kokoro): free and offline. Add an ElevenLabs key below for more natural, expressive voices.";
  const seg = $("#elModel"); seg.innerHTML = "";
  v.models.forEach(m => { const b = document.createElement("button"); b.type = "button"; b.setAttribute("role", "radio"); b.dataset.v = m.id;
    b.textContent = m.name; b.setAttribute("aria-checked", m.id === v.model); b.title = m.desc; seg.append(b);
    b.addEventListener("click", () => saveVoice({model: m.id}, "Saved. New sentences use this model.")); });
  $("#elModelNote").textContent = (v.models.find(m => m.id === v.model) || {}).desc || "";
  $("#elModelRow").hidden = $("#elModelNote").hidden = !k.set;
  const g = v.google_key, gs = $("#ggKeyStatus");
  gs.className = "key-status" + (g.set ? " ok" : "");
  gs.innerHTML = !g.set ? "No Google key yet. Paste one below to use Google's Gemini voices."
    : savedKey(g) || (g.source === "settings" ? `Saved key <code>${esc(g.masked)}</code>`
    : `Using <code>GEMINI_API_KEY</code> from this computer's environment (<code>${esc(g.masked)}</code>).`);
  $("#ggKeyRemove").hidden = !(g.set && ["settings", "yours"].includes(g.source));
  $("#ggKeyTest").hidden = !g.set;
  const gseg = $("#ggModel"); gseg.innerHTML = "";
  v.google_models.forEach(m => { const b = document.createElement("button"); b.type = "button"; b.setAttribute("role", "radio"); b.dataset.v = m.id;
    b.textContent = m.name; b.setAttribute("aria-checked", m.id === v.google_model); b.title = m.desc; gseg.append(b);
    b.addEventListener("click", () => saveVoice({google_model: m.id}, "Saved. New sentences use this model.")); });
  $("#ggModelNote").textContent = (v.google_models.find(m => m.id === v.google_model) || {}).desc || "";
  $("#ggModelRow").hidden = $("#ggModelNote").hidden = !g.set;
  if (v.narrator.startsWith("gg:")) $("#nvNote").textContent = "A Google (Gemini) voice: natural and directable. Each sentence is voiced once, then kept.";
  const gf = v.google_fallback, any = gf.keys.some(k => k.set);
  $("#gfKeys").innerHTML = gf.keys.map((k, i) => `<div class="gf-slot" data-slot="${i}"><b>${i + 1}</b>` + (k.set
    ? `<span class="key-status ok">Saved key${k.masked ? ` <code>${esc(k.masked)}</code>` : ""} · billing on</span><button class="link" type="button" data-gf="test">Test</button><button class="link" type="button" data-gf="remove">Remove</button>`
    : `<form class="key-form" autocomplete="off"><input type="password" placeholder="${i ? "Second fallback key" : "First fallback key"} (AIza… or AQ.…)" spellcheck="false" aria-label="Google fallback key ${i + 1}"><button class="btn sm" type="submit">Save and verify</button></form>`) + `<small class="gf-err" role="alert" hidden></small></div>`).join("");
  $("#gfActions").hidden = !any; $("#gfLimit").value = gf.limit; $("#gfSpent").textContent = `About $${gf.spent.toFixed(2)} used this month.`;
  const q = v.groq_key, qs = $("#gqKeyStatus");
  qs.className = "key-status" + (q.set ? " ok" : "");
  qs.innerHTML = !q.set ? "No Groq key yet. Paste one below to use Groq's Orpheus voices."
    : savedKey(q) || (q.source === "settings" ? `Saved key <code>${esc(q.masked)}</code>`
    : `Using <code>GROQ_API_KEY</code> from this computer's environment (<code>${esc(q.masked)}</code>).`);
  $("#gqKeyRemove").hidden = !(q.set && ["settings", "yours"].includes(q.source));
  $("#gqKeyTest").hidden = !q.set;
  const gb = v.groq_backup; $("#gbKeyStatus").className = "key-status" + (gb.set ? " ok" : "");
  $("#gbKeyStatus").innerHTML = gb.set ? `Saved key${gb.masked ? ` <code>${esc(gb.masked)}</code>` : ""} · about $${gb.spent.toFixed(2)} of $${gb.limit.toFixed(2)} used this month` : "No backup key. When Groq's allowance runs out, another voice takes over.";
  $("#gbActions").hidden = !gb.set; $("#gbLimit").value = gb.limit;
  if (v.narrator.startsWith("gq:")) $("#nvNote").textContent = "A Groq (Orpheus) voice: expressive, acts on tone markers. Each sentence is voiced once, then kept.";
  $("#voiceOrder").hidden = [k.set, g.set, q.set].filter(Boolean).length < 2;
}
async function saveVoice(body, msg){
  try{ showVoice(await api("/api/settings/voice", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)})); toast(msg); }
  catch(err){ toast(err.message); }
}
$("#nvSelect").addEventListener("change", e => saveVoice({voice: e.target.value}, "Default narrator saved"));
$("#nvListen").addEventListener("click", () => {
  if (voiceUI.audio && !voiceUI.audio.paused) { voiceUI.audio.pause(); $("#nvListen").textContent = "Listen"; return; }
  const a = voiceUI.audio = new Audio(`/api/voice-sample/${encodeURIComponent($("#nvSelect").value)}?speed=0.9`);
  $("#nvListen").textContent = "Loading…";
  a.addEventListener("playing", () => { $("#nvListen").textContent = "Stop"; });
  a.addEventListener("ended", () => { $("#nvListen").textContent = "Listen"; });
  a.addEventListener("error", async () => { $("#nvListen").textContent = "Listen";
    try{ const r = await fetch(a.src); const j = await r.json(); toast(j.detail || "Couldn't play that voice"); }catch(e){ toast("Couldn't play that voice"); } });
  a.play().catch(() => {});
});
$("#elKeyForm").addEventListener("submit", async e => {
  e.preventDefault();
  const key = $("#elKeyInput").value.trim();
  if(!key){ toast("Paste a key first"); return; }
  $("#elKeySave").disabled = true; $("#elKeySave").textContent = "Verifying…";
  try{
    const r = await api("/api/settings/elevenlabs-key", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({key})});
    showVoice(r); $("#elKeyInput").value = "";
    const a = r.account || {};
    toast(a.limit ? `Key saved. ${Math.max(0, a.limit - a.used).toLocaleString()} of ${a.limit.toLocaleString()} characters left this month.` : "Key saved and verified");
  }catch(err){ toast(err.message); }
  finally{ $("#elKeySave").disabled = false; $("#elKeySave").textContent = "Save and verify"; }
});
$("#elKeyTest").addEventListener("click", async () => {
  $("#elKeyTest").textContent = "Testing…";
  try{ const r = await api("/api/settings/elevenlabs-key/test", {method: "POST"}); const a = r.account || {};
       toast(a.limit ? `Connected. ${Math.max(0, a.limit - a.used).toLocaleString()} of ${a.limit.toLocaleString()} characters left this month.` : "Connected to ElevenLabs"); }
  catch(err){ toast(err.message); }
  finally{ $("#elKeyTest").textContent = "Test connection"; }
});
$("#ggKeyForm").addEventListener("submit", async e => {
  e.preventDefault();
  const key = $("#ggKeyInput").value.trim();
  if(!key){ toast("Paste a key first"); return; }
  $("#ggKeySave").disabled = true; $("#ggKeySave").textContent = "Verifying…";
  try{
    const r = await api("/api/settings/google-key", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({key})});
    showVoice(r); $("#ggKeyInput").value = ""; toast("Key saved and verified. Google's voices are in the list above.");
  }catch(err){ toast(err.message); }
  finally{ $("#ggKeySave").disabled = false; $("#ggKeySave").textContent = "Save and verify"; }
});
$("#ggKeyTest").addEventListener("click", async () => {
  $("#ggKeyTest").textContent = "Testing…";
  try{ await api("/api/settings/google-key/test", {method: "POST"}); toast("Connected to Google"); }
  catch(err){ toast(err.message); }
  finally{ $("#ggKeyTest").textContent = "Test connection"; }
});
$("#ggKeyRemove").addEventListener("click", async () => {
  if(!confirm("Remove the saved Google key from this computer?")) return;
  showVoice(await api("/api/settings/google-key", {method: "DELETE"})); toast("Saved key removed");
});
// the Google fallback keys: a key on the free plan is refused, with what to do about it staying on the page
const gfSay = (slot, text) => { const e = $(`#gfKeys [data-slot="${slot}"] .gf-err`); if(e){ e.textContent = text; e.hidden = !text; } };
$("#gfKeys").addEventListener("submit", async e => {
  e.preventDefault(); const slot = +e.target.closest(".gf-slot").dataset.slot, i = e.target.querySelector("input"), b = e.target.querySelector("button"), key = i.value.trim();
  if(!key){ gfSay(slot, "Paste a key first."); return; }
  gfSay(slot, ""); b.disabled = true; b.textContent = "Checking its plan…";
  try{ showVoice(await api("/api/settings/google-fallback", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({slot, key})})); toast("Fallback key saved. It works, and billing is on."); }
  catch(err){ b.disabled = false; b.textContent = "Save and verify"; gfSay(slot, err.message); }
});
$("#gfKeys").addEventListener("click", async e => {
  const b = e.target.closest("[data-gf]"); if(!b) return; const slot = +b.closest(".gf-slot").dataset.slot;
  if(b.dataset.gf === "remove"){ if(confirm("Remove this fallback key from this computer?")){ showVoice(await api(`/api/settings/google-fallback/${slot}`, {method: "DELETE"})); toast("Fallback key removed"); } return; }
  b.textContent = "Testing…"; gfSay(slot, "");
  try{ const r = await api(`/api/settings/google-fallback/${slot}/test`, {method: "POST"}); toast(r.billed ? "It works, and billing is on." : "It works. Its plan couldn't be checked just now."); }catch(err){ gfSay(slot, err.message); }
  b.textContent = "Test";
});
$("#gfLimit").addEventListener("change", async e => {
  try{ showVoice(await api("/api/settings/google-fallback", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({limit: parseFloat(e.target.value) || 0})})); toast("Limit saved"); }catch(err){ toast(err.message); }
});
// Groq voices nothing until its voice's terms are accepted, once for each account: say so, with the way there
function groqTerms(r, which, saved){
  const el = $("#gqTerms"); el.hidden = r.terms !== false;
  if(r.terms === false){ el.innerHTML = `<b>One more step for ${which}.</b> Groq won't make any sound until the Orpheus terms are accepted for that account. <a href="${esc(r.terms_url)}" target="_blank" rel="noopener">Open Groq and accept them</a>, then press Test connection.`; el.scrollIntoView({block: "center", behavior: "smooth"}); return; }
  toast(r.terms === null ? `${saved} Groq's voice couldn't be tried just now (its allowance may be used up).` : `${saved} Groq's voice works.`);
}
$("#gbKeyForm").addEventListener("submit", async e => {
  e.preventDefault(); const key = $("#gbKeyInput").value.trim(); if(!key){ toast("Paste a key first"); return; }
  $("#gbKeySave").disabled = true; $("#gbKeySave").textContent = "Verifying…";
  try{ const r = await api("/api/settings/groq-backup", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({key})}); showVoice(r); $("#gbKeyInput").value = ""; groqTerms(r, "the backup key", "Backup key saved."); }
  catch(err){ toast(err.message); }
  finally{ $("#gbKeySave").disabled = false; $("#gbKeySave").textContent = "Save and verify"; }
});
$("#gbLimit").addEventListener("change", async e => {
  try{ showVoice(await api("/api/settings/groq-backup", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({limit: parseFloat(e.target.value) || 0})})); toast("Limit saved"); }catch(err){ toast(err.message); }
});
$("#gbKeyTest").addEventListener("click", async e => {
  const b = e.currentTarget; b.textContent = "Testing…";
  try{ groqTerms(await api("/api/settings/groq-key/test?backup=true", {method: "POST"}), "the backup key", "Connected."); }catch(err){ toast(err.message); }finally{ b.textContent = "Test connection"; }
});
$("#gbKeyRemove").addEventListener("click", async () => {
  if(!confirm("Remove the backup Groq key from this computer?")) return;
  showVoice(await api("/api/settings/groq-backup", {method: "DELETE"})); toast("Backup key removed");
});
$("#gqKeyForm").addEventListener("submit", async e => {
  e.preventDefault();
  const key = $("#gqKeyInput").value.trim();
  if(!key){ toast("Paste a key first"); return; }
  $("#gqKeySave").disabled = true; $("#gqKeySave").textContent = "Verifying…";
  try{
    const r = await api("/api/settings/groq-key", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({key})});
    showVoice(r); $("#gqKeyInput").value = "";
    groqTerms(r, "this key", "Key saved.");
  }catch(err){ toast(err.message); }
  finally{ $("#gqKeySave").disabled = false; $("#gqKeySave").textContent = "Save and verify"; }
});
$("#gqKeyTest").addEventListener("click", async () => {
  $("#gqKeyTest").textContent = "Testing…";
  try{ groqTerms(await api("/api/settings/groq-key/test", {method: "POST"}), "this key", "Connected."); }
  catch(err){ toast(err.message); }
  finally{ $("#gqKeyTest").textContent = "Test connection"; }
});
$("#gqKeyRemove").addEventListener("click", async () => {
  if(!confirm("Remove the saved Groq key from this computer?")) return;
  showVoice(await api("/api/settings/groq-key", {method: "DELETE"})); toast("Saved key removed");
});
$("#elKeyRemove").addEventListener("click", async () => {
  if(!confirm("Remove the saved ElevenLabs key from this computer? The voice on this computer will be used instead.")) return;
  showVoice(await api("/api/settings/elevenlabs-key", {method: "DELETE"})); toast("Saved key removed");
});

/* ---------- writing tone ---------- */
function showTone(t){
  const g = $("#toneGrid"); g.innerHTML = "";
  t.tones.forEach(x => {
    const b = document.createElement("button"); b.type = "button"; b.className = "tone"; b.setAttribute("role", "radio");
    b.setAttribute("aria-checked", x.id === t.tone); b.dataset.v = x.id;
    b.innerHTML = `<b>${esc(x.name)}</b><span>${esc(x.desc)}</span>`;
    b.addEventListener("click", async () => {
      try{ showTone(await api("/api/settings/tone", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({tone: x.id})})); toast(`New modules are written “${x.name}”`); }
      catch(err){ toast(err.message); }
    });
    g.append(b);
  });
  if (document.activeElement !== $("#houseStyle")) $("#houseStyle").value = t.house_style || "";
}
$("#houseStyle").addEventListener("change", async e => {
  try{ showTone(await api("/api/settings/tone", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({house_style: e.target.value})})); toast("House style saved"); }
  catch(err){ toast(err.message); }
});

const loadWithGloss = pageHooks.settings;
pageHooks.settings = async () => { await loadWithGloss(); const s = await api("/api/settings"); showQuality(s.design_quality); showMotion(s.motion || "lively"); showTransition(s.transition || "push"); showBackground(s.background || "living"); showHold(s.hold || "standard"); showVoice(s.voice); showTone(s.tone); if(window.showScope) showScope(s); };

// Usage: what each AI service has left (Groq and ElevenLabs say; Google and Claude are counted by the Studio)
async function showUsage(){
  try{
    const {services} = await api("/api/settings/usage");
    $("#usageList").innerHTML = services.map(x => {
      const pct = x.limit ? Math.max(0, Math.min(100, Math.round(100 * x.left / x.limit))) : null;
      const tone = pct == null ? "" : pct <= 10 ? " low" : pct <= 30 ? " mid" : "";
      return `<div class="use-row${x.set ? "" : " off"}"><div class="use-h"><b>${esc(x.service)}</b><span>${x.set ? esc(x.headline) : "No key saved"}</span></div>
        ${x.set && pct != null ? `<div class="use-bar${tone}"><i style="width:${pct}%"></i></div>` : ""}
        ${x.set ? `<small>${esc(x.detail || "")} ${esc(x.note || "")}</small>` : ""}</div>`; }).join("");
  }catch(err){ $("#usageList").innerHTML = `<p class="fine">${esc(err.message)}</p>`; }
}
$("#usageRefresh").addEventListener("click", showUsage);
pageHooks.settings = (prev => async () => { await prev(); showUsage(); })(pageHooks.settings);
