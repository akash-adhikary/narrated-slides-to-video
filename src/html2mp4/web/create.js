// The Create video page: upload, voice, music, preview, render, library.
const STEPS = ["Recording the voiceover","Timing the animations","Animating the slides","Mixing the sound","Finishing up"];
const SHORT = ["Voiceover","Timing","Animation","Sound mix","Finishing"];
const state = { upload:null, voice:"af_heart", speed:0.9, music:"gentle-pulse", volume:"balanced", quality:"1440p", burn:"off", job:null, options:null, preview:null };
const VOL = {subtle:"subtle", balanced:"balanced", present:"present"};
const settingsKey = () => [state.upload?.upload_id, state.voice, state.speed, state.music, state.volume, JSON.stringify(sortedCast(state.cast))].join("|");
const sortedCast = c => Object.keys(c || {}).sort().reduce((o, k) => (o[k] = c[k], o), {});
const fileUrl = (id, kind, dl) => `/api/jobs/${id}/file/${kind}${dl ? "?download=1" : ""}`;

/* ---------- audio previews ---------- */
const audio = new Audio(); let playingBtn = null;
function stopAudio(){ audio.pause(); if(playingBtn){ playingBtn.classList.remove("playing","loading"); playingBtn = null; } }
audio.addEventListener("ended", stopAudio);
audio.addEventListener("playing", () => playingBtn && playingBtn.classList.replace("loading","playing"));
audio.addEventListener("error", () => { if(playingBtn){ toast("Couldn't load that preview."); stopAudio(); } });
function preview(btn, url){
  if(playingBtn === btn){ stopAudio(); return; }
  stopAudio(); playingBtn = btn; btn.classList.add("loading");
  audio.src = url; audio.play().catch(() => {});
}
const playSvg = `<svg class="i-play" viewBox="0 0 12 12"><path d="M3 1.5v9l7.5-4.5z"/></svg><svg class="i-stop" viewBox="0 0 12 12"><rect x="2.5" y="2.5" width="7" height="7" rx="1.2"/></svg>`;

/* ---------- options ---------- */
function tile(group, id, name, desc, previewUrl, extra=""){
  const el = document.createElement("div");
  el.className = "tile"; el.setAttribute("role","radio"); el.tabIndex = 0; el.dataset.id = id;
  el.innerHTML = `<div class="tile-text"><div class="tile-name">${esc(name)}${extra}</div><div class="tile-desc">${esc(desc)}</div></div>` +
    (previewUrl ? `<button class="play" aria-label="Preview ${esc(name)}">${playSvg}</button>` : "");
  el.addEventListener("click", e => { if(e.target.closest(".play")) return; select(group, id, true); });
  el.addEventListener("keydown", e => { if(e.key === " " || e.key === "Enter"){ e.preventDefault(); select(group, id, true); } });
  const p = el.querySelector(".play");
  if(p) p.addEventListener("click", () => preview(p, typeof previewUrl === "function" ? previewUrl() : previewUrl));
  return el;
}
function select(group, id, byUser){
  state[group] = id; if(byUser) state[group + "Chosen"] = true;
  document.querySelectorAll(`#${group === "voice" ? "voices" : "music"} .tile`).forEach(t => t.setAttribute("aria-checked", t.dataset.id === id));
  $("#volRow").classList.toggle("off", state.music === "none");
  markGroups(); summary(); if(byUser) afterChange();
  if(group === "voice") renderCast();                                  // a character's note depends on the narrator's service
}
// a video is made and a setting changes: back to Preview / Create for the new version (the made one stays in Your videos)
const fullKey = () => settingsKey() + "|" + state.quality + "|" + state.burn;
state.made = state.made || {};                                         // settings -> the finished video made with them, this session
function afterChange(){
  if(!state.upload || !$("#result").classList.contains("show")) { changedNote(); return; }
  $("#player").pause(); view("create"); summary(); changedNote();
  $("#cardCreate").scrollIntoView({behavior: "smooth", block: "center"});
}
function changedNote(){
  const last = state.lastJob, n = $("#createChanged");
  if(!last || !state.upload || last.upload !== state.upload.upload_id){ n.hidden = true; return; }
  const name = id => (state.options.voices.find(x => x.id === id) || {}).name || id;
  const mus = id => id === "none" ? "no music" : ((state.options.music.find(x => x.id === id) || {}).name || "your track");
  const diff = [last.voice !== state.voice && `voice: ${name(last.voice)} → <b>${esc(name(state.voice))}</b>`,
                last.music !== state.music && `music: ${esc(mus(last.music))} → <b>${esc(mus(state.music))}</b>`,
                last.volume !== state.volume && `music volume → <b>${esc(state.volume)}</b>`,
                last.quality !== state.quality && `quality → <b>${esc(state.quality)}</b>`,
                (last.burn || "off") !== state.burn && `captions → <b>${state.burn === "on" ? "always visible" : "with a button"}</b>`,
                ...[...new Set([...Object.keys(last.cast || {}), ...Object.keys(state.cast || {})])].filter(n => (last.cast || {})[n] !== (state.cast || {})[n])
                  .map(n => `${esc(n)}'s voice → <b>${esc(name((state.cast || {})[n] || "") || "their own")}</b>`)].filter(Boolean);
  const again = state.made[fullKey()];
  n.hidden = !diff.length && !again;
  n.innerHTML = again ? `You already made this version. <button class="link" type="button" id="showMade">Show it</button> (no voicing again)`
    : `Changed since your last video: ${diff.join(", ")}. <b>Preview</b> to hear it, or <b>Create video</b> for the new version. Sentences already voiced with a voice are reused, so switching back costs nothing.`;
  const b = $("#showMade"); if(b) b.onclick = () => showResult(again);
}
function seg(sel, key, after){
  document.querySelectorAll(`${sel} button`).forEach(b => b.addEventListener("click", () => {
    state[key] = isNaN(+b.dataset.v) ? b.dataset.v : parseFloat(b.dataset.v);
    document.querySelectorAll(`${sel} button`).forEach(x => x.setAttribute("aria-checked", x === b));
    after && after(); summary(); afterChange();
  }));
}
seg("#vol", "volume");
seg("#burn", "burn");
seg("#qual", "quality", () => { $("#qualHint").textContent = state.quality === "1440p"
  ? "Sharpest text, still a small web-friendly file" : "Full HD, quicker to make and a little smaller"; });
/* Many voices and tracks: shown one group at a time (ElevenLabs / Google / this computer; upbeat / calm), each list scrolling within a
   fixed height, so the card stays short. The group holding the current choice is marked. */
function groups(tabsSel, gridSel, items, make, active){
  const tabs = $(tabsSel), grid = $(gridSel); tabs.innerHTML = ""; grid.innerHTML = "";
  const names = [...new Set(items.map(x => x.group).filter(g => g !== "always"))];
  tabs.hidden = names.length < 2;
  const show = name => {
    tabs.querySelectorAll("button").forEach(b => b.setAttribute("aria-selected", b.dataset.g === name));
    grid.querySelectorAll(".tile").forEach(t => t.hidden = t.dataset.group !== name && !(t.dataset.group === "always"));
    grid.scrollTop = 0;
  };
  names.forEach(name => {
    const b = document.createElement("button"); b.type = "button"; b.setAttribute("role", "tab"); b.dataset.g = name;
    b.innerHTML = `${esc(name)} <span class="n">${items.filter(x => x.group === name).length}</span>`;
    b.addEventListener("click", () => show(name)); tabs.append(b);
  });
  items.forEach(x => { const t = make(x); t.dataset.group = x.group; grid.append(t); });
  show(names.includes(active) ? active : names[0]);
}
function markGroups(){
  [["#voiceTabs", "#voices", state.voice], ["#musicTabs", "#music", state.music]].forEach(([tabs, grid, id]) => {
    const g = document.querySelector(`${grid} .tile[data-id="${CSS.escape(id)}"]`)?.dataset.group;
    document.querySelectorAll(`${tabs} button`).forEach(b => b.classList.toggle("has-choice", b.dataset.g === g));
  });
}
async function loadOptions(){
  const o = state.options = await api("/api/options");
  $("#outDir").textContent = o.output.replace(/^\/Users\/[^/]+/, "~");
  $("#libWhere").textContent = "Saved in " + o.output.replace(/^\/Users\/[^/]+/, "~");
  const keep = (list, id) => list.some(x => x.id === id);
  if(!state.voiceChosen || !keep(o.voices, state.voice)) state.voice = o.default_voice || state.voice;
  if(!state.musicChosen || !(keep(o.music, state.music) || state.music === "none" || state.music.startsWith("upload:"))) state.music = o.default_music || state.music;
  const engineName = e => e.startsWith("Kokoro") ? "On this computer" : e.replace(" (Gemini)", "");
  const vg = v => engineName(v.engine || "Kokoro");
  groups("#voiceTabs", "#voices", o.voices.map(v => ({...v, group: vg(v)})),
    v => tile("voice", v.id, v.name, v.desc, () => { if(v.heard === false){ v.heard = true; toast("First listen to this voice: it uses one Google request, then it's saved for good."); }
      return `/api/voice-sample/${encodeURIComponent(v.id)}?speed=${state.speed}`; }, v.id === o.default_voice ? `<span class="badge">Default</span>` : ""),
    vg(o.voices.find(v => v.id === state.voice) || o.voices[0]));
  const own = document.querySelector('#music .tile[data-id^="upload:"]');
  const tracks = [{id: "none", name: "No music", desc: "Voice only", group: "always"}, ...o.music];
  groups("#musicTabs", "#music", tracks,
    m => tile("music", m.id, m.name, m.desc, m.id === "none" ? null : `/api/music-preview/${m.id}`, m.id === o.default_music ? `<span class="badge">Default</span>` : ""),
    (o.music.find(m => m.id === state.music) || o.music[0]).group);
  if(own) $("#music").append(own);
  select("voice", state.voice); select("music", state.music);
}
pageHooks.create = () => { if(state.options) loadOptions().catch(() => {}); };      // voices change when a key is added in Settings
seg("#pace", "speed", stopAudio);
$("#ownInput").addEventListener("change", async e => {
  const f = e.target.files[0]; if(!f) return;
  const fd = new FormData(); fd.append("file", f);
  try{
    const r = await api("/api/music-upload", {method:"POST", body:fd});
    document.querySelector('#music .tile[data-id^="upload:"]')?.remove();
    const t = tile("music", r.music_id, "Your track", r.name, null); t.dataset.group = "always"; $("#music").append(t);
    select("music", r.music_id, true); toast("Your track will play under the narration");
  }catch(err){ toast(err.message); }
  e.target.value = "";
});

/* ---------- upload ---------- */
const drop = $("#drop");
["dragenter","dragover"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave","drop"].forEach(ev => drop.addEventListener(ev, () => drop.classList.remove("over")));
drop.addEventListener("drop", e => { e.preventDefault(); if(e.dataTransfer.files[0]) upload(e.dataTransfer.files[0]); });
$("#fileInput").addEventListener("change", e => { if(e.target.files[0]) upload(e.target.files[0]); e.target.value = ""; });
$("#changeFile").addEventListener("click", () => $("#fileInput").click());

async function upload(f){
  $("#uploadErr").classList.remove("show");
  drop.classList.add("busy"); $("#dropText").textContent = "Reading your module";
  const fd = new FormData(); fd.append("file", f);
  try{ showUpload(await api("/api/inspect", {method:"POST", body:fd})); toast("Module loaded"); }
  catch(err){ $("#uploadErr").textContent = err.message; $("#uploadErr").classList.add("show"); }
  finally{ drop.classList.remove("busy"); $("#dropText").textContent = "Drop your HTML file here"; }
}

// Show a module that's been read (an upload, or one designed on the Write page) and unlock the next steps.
function showUpload(u){
  state.upload = u; state.cast = {}; renderCast();
  $("#uploadErr").classList.remove("show");
  drop.style.display = "none"; $("#file").classList.add("show");
  $("#fileTitle").textContent = u.title;
  const mins = Math.max(1, Math.round(u.words / 2.4 / state.speed / 60));
  $("#fileMeta").innerHTML = `<span>${esc(u.filename)}</span><i>·</i><span>${u.scenes.length} slides</span><i>·</i><span>${u.sentences} sentences</span><i>·</i><span>about ${mins} min of video</span>`;
  $("#scriptBody").innerHTML = u.scenes.map((s, i) => `<div class="scene"><h4>Slide ${i + 1}</h4>${s.chunks.map(c => `<p>${esc(c)}</p>`).join("")}</div>`).join("");
  $("#script").hidden = false;
  ["#cardVoice","#cardMusic","#cardCreate"].forEach(s => $(s).classList.remove("locked"));
  if(state.preview){ state.preview = null; $("#pv").classList.remove("show"); previewIdle("Preview 10 s"); }
  summary();
}

function summary(){
  const u = state.upload; if(!u || !state.options) return;
  const v = state.options.voices.find(x => x.id === state.voice);
  const m = state.music === "none" ? "no music" : (state.options.music.find(x => x.id === state.music)?.name.toLowerCase() || "your track");
  const len = u.words / 2.4 / state.speed;
  const make = 40 + len * (state.quality === "1080p" ? 1.4 : 2.2);
  const vol = state.music === "none" ? "" : ` at ${state.volume} volume`;
  $("#createSum").innerHTML = `<b>${esc(v.name)}</b> voice, ${esc(m)}${vol}. About <b>${fmt(len)}</b> of video, ready in roughly ${Math.max(1, Math.round(make / 60))} min.`;
  $("#go").disabled = false;
  $("#pvGo").disabled = state.preview && state.preview.status === "running";
  $("#pvStale").classList.toggle("show", !!(state.preview && state.preview.done && state.preview.key !== settingsKey()));
}

/* ---------- preview ---------- */
const jobBody = () => ({upload_id: state.upload.upload_id, voice: state.voice, speed: state.speed, music: state.music,
                        music_volume: state.volume, quality: state.quality, burn: state.burn === "on", cast: state.cast || {}});
const waitText = x => x.waiting_for ? `Waiting for “${x.waiting_for}” to finish first` : "Starting…";
function describe(j){
  const o = state.options, v = o.voices.find(x => x.id === j.voice)?.name || j.voice;
  const pace = {0.85:"relaxed", 0.9:"natural", 1:"brisk"}[j.speed] || `${j.speed}×`;
  const m = j.music === "none" ? "no music" : `${(o.music.find(x => x.id === j.music)?.name || "your track").toLowerCase()} (${j.music_volume})`;
  return `<b>${o.preview_seconds}-second preview</b> · ${esc(v)}, ${pace} pace · ${esc(m)}`;
}
function previewIdle(text){ $("#pvGo").disabled = !state.upload; $("#pvGoText").textContent = text; }
function pollPreview(j, key){
  state.preview = {id: j.id, key, status: "running"};
  $("#pv").classList.add("show"); $("#pvWait").hidden = false; $("#pvPlayerWrap").hidden = true; $("#pvCancel").hidden = false;
  $("#pvMeta").innerHTML = describe(j); $("#pvStale").classList.remove("show");
  $("#pvGo").disabled = true; $("#pvGoText").textContent = "Preparing…";
  clearInterval(state.pvTimer);
  const tick = async () => {
    const x = await api(`/api/jobs/${j.id}`).catch(() => null); if(!x || state.preview?.id !== j.id) return;
    $("#pvLabel").textContent = x.status === "queued" ? waitText(x) : x.status === "cancelling" ? "Stopping…" : `${x.label}… ${Math.round(x.progress * 100)}%`;
    $("#pvBar").style.width = Math.max(3, Math.round(x.progress * 100)) + "%";
    if(!["done","failed","cancelled"].includes(x.status)) return;
    clearInterval(state.pvTimer); state.preview.status = x.status; state.preview.done = x.status === "done";
    if(x.status === "cancelled"){ $("#pv").classList.remove("show"); previewIdle("Preview 10 s"); return; }
    previewIdle("Preview again");
    if(x.status === "failed"){ $("#pv").classList.remove("show"); toast(x.error || "The preview couldn't be made"); return; }
    const pl = $("#pvPlayer");
    pl.innerHTML = `<track kind="captions" srclang="en" label="English" src="${fileUrl(x.id, "vtt")}">`;
    pl.src = fileUrl(x.id, "mp4");
    $("#pvWait").hidden = true; $("#pvPlayerWrap").hidden = false;
    if(x.voice_note){ $("#pvMeta").innerHTML = `<span class="voice-warn inline">Not the voice you chose: ${esc(x.voice_note)}</span>`; }
    pl.play().catch(() => {});
    summary();
  };
  tick(); state.pvTimer = setInterval(tick, 600);
}
$("#pvGo").addEventListener("click", async () => {
  stopAudio(); $("#pvPlayer").pause();
  $("#pvGo").disabled = true;
  try{
    const j = await api("/api/preview", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify(jobBody())});
    pollPreview(j, settingsKey());
  }catch(err){ toast(err.message); previewIdle("Preview 10 s"); }
});
$("#pvCancel").addEventListener("click", async () => {
  if(!state.preview) return;
  $("#pvCancel").hidden = true; $("#pvLabel").textContent = "Stopping…";
  await fetch(`/api/jobs/${state.preview.id}/cancel`, {method:"POST"});
});

/* ---------- create & progress ---------- */
$("#steps").innerHTML = SHORT.map(s => `<div class="step"><i></i><span>${s}</span></div>`).join("");
$("#go").addEventListener("click", async () => {
  stopAudio(); $("#pvPlayer").pause();
  const made = state.made[fullKey()];
  if(made){ showResult(made); toast("You already made this version: here it is."); return; }      // same module and settings: nothing to redo
  $("#go").disabled = true;
  try{
    const j = await api("/api/jobs", {method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify(jobBody())});
    if(j.reused) toast("You already made this exact video: here it is. Nothing was voiced or rendered again.");
    track(j);
  }catch(err){ toast(err.message); $("#go").disabled = false; }
});
function view(which){
  $("#create").style.display = which === "create" ? "" : "none";
  $("#prog").classList.toggle("show", which === "prog");
  $("#result").classList.toggle("show", which === "result");
  ["#cardUpload","#cardVoice","#cardMusic"].forEach(s => $(s).classList.toggle("locked", which === "prog" || (s !== "#cardUpload" && !state.upload)));
}
function track(j){
  state.job = j.id; view("prog"); renderJob(j);
  $("#cardCreate").scrollIntoView({behavior:"smooth", block:"center"});
  clearInterval(track._t);
  track._t = setInterval(async () => {
    try{
      const x = await api(`/api/jobs/${j.id}`); renderJob(x);
      if(["done","failed","cancelled"].includes(x.status)){ clearInterval(track._t); loadLibrary(); }
    }catch{}
  }, 800);
}
function renderJob(j){
  $("#progTitle").textContent = j.title;
  const p = Math.round((j.progress || 0) * 100);
  $("#pct").innerHTML = `${p}<small>%</small>`;
  $("#barFill").style.width = Math.max(2, p) + "%";
  $("#progLabel").textContent = j.status === "queued" ? waitText(j) : j.status === "cancelling" ? "Stopping…" : (j.label || "Working");
  $("#progCancel").disabled = j.status === "cancelling";
  const k = (j.label || "").startsWith("Paused") ? 2 : STEPS.indexOf(j.label);
  document.querySelectorAll(".step").forEach((s, i) => { s.classList.toggle("done", k > i || j.status === "done"); s.classList.toggle("active", i === k && j.status === "running"); });
  $("#eta").textContent = j.eta != null ? (j.eta < 20 ? "Almost there…" : `About ${fmt(j.eta)} left`) : "Estimating time…";
  if(j.status === "done") showResult(j);
  if(j.status === "cancelled"){ view("create"); summary(); toast("Video cancelled"); }
  if(j.status === "failed"){ view("create"); $("#go").disabled = false; toast("The video couldn't be created"); $("#uploadErr").textContent = j.error; $("#uploadErr").classList.add("show"); $("#cardUpload").scrollIntoView({behavior:"smooth"}); }
}
function showResult(j){
  view("result"); $("#createChanged").hidden = true;
  if(state.upload && j.upload_id === state.upload.upload_id){
    const k = [j.upload_id, j.voice_requested || j.voice, j.speed, j.music, j.music_volume, JSON.stringify(sortedCast(j.cast))].join("|") + "|" + j.quality + "|" + (j.burn ? "on" : "off");
    if(!j.voice_note) state.made[k] = j;                                  // a video in a fallback voice isn't the one asked for
    state.lastJob = {upload: j.upload_id, voice: j.voice_requested || j.voice, music: j.music, volume: j.music_volume, quality: j.quality, burn: j.burn ? "on" : "off", cast: j.cast || {}};
  }
  const note = $("#resNote"); note.hidden = !j.voice_note;
  if(j.voice_note) note.innerHTML = `<b>Not the voice you chose.</b> ${esc(j.voice_note)} Choose the voice again later (or another one) and press Create video.`;
  const v = state.options.voices.find(x => x.id === j.voice);
  const m = j.music === "none" ? "No music" : (state.options.music.find(x => x.id === j.music)?.name || "Your track");
  $("#resTitle").textContent = j.title;
  $("#resMeta").textContent = `${clock(j.duration)} · ${v ? v.name : j.voice} voice · ${m} · Captions included`;
  const pl = $("#player");
  if(pl.dataset.job !== j.id){
    pl.dataset.job = j.id; pl.innerHTML = `<track kind="captions" srclang="en" label="English" src="${fileUrl(j.id,"vtt")}">`;
    pl.src = fileUrl(j.id, "mp4");
  }
  $("#resPkg").hidden = !j.folder; $("#resPkg").href = `/api/jobs/${j.id}/package.zip`;
  $("#resDownload").href = fileUrl(j.id, "mp4", 1); $("#resSrt").href = fileUrl(j.id, "srt", 1); $("#resVtt").href = fileUrl(j.id, "vtt", 1);
  $("#resReveal").onclick = () => fetch(`/api/jobs/${j.id}/reveal`, {method:"POST"});
}
$("#progCancel").addEventListener("click", async () => {
  if(!state.job || !confirm("Stop creating this video? You can start it again any time.")) return;
  await fetch(`/api/jobs/${state.job}/cancel`, {method:"POST"});
});
$("#resAgain").addEventListener("click", () => { $("#player").pause(); view("create"); summary(); changedNote(); $("#cardVoice").scrollIntoView({behavior:"smooth", block:"start"}); });

/* ---------- library ---------- */
async function loadLibrary(){
  const list = await api("/api/jobs");
  $("#libCount").textContent = list.filter(j => j.status === "done").length;
  const sig = list.map(j => j.id + j.status + (j.status === "running" ? Math.round(j.progress * 20) : "")).join();
  if(sig === loadLibrary.sig) return list;          // unchanged: don't reload the thumbnails
  loadLibrary.sig = sig;
  if(!list.length){ $("#lib").innerHTML = `<div class="lib-empty">Videos you create will appear here.</div>`; return list; }
  const when = t => new Date(t * 1000).toLocaleString(undefined, {month:"short", day:"numeric", hour:"numeric", minute:"2-digit"});
  $("#lib").innerHTML = `<div class="items">${list.map(j => `
    <article class="item fade-in" data-id="${j.id}">
      <div class="thumb">${j.status === "done"
        ? `<video src="${fileUrl(j.id,"mp4")}#t=4" preload="metadata" muted playsinline></video><span class="dur">${clock(j.duration)}</span>`
        : `<div class="state ${j.status === "failed" ? "err" : ""}">${j.status === "failed" ? esc(j.error || "Failed")
            : j.status === "cancelled" ? "Cancelled" : j.status === "queued" ? "Waiting to start"
            : j.status === "cancelling" ? "Stopping…" : `Creating… ${Math.round(j.progress * 100)}%`}</div>`}</div>
      <div class="item-b">
        <div><div class="item-t">${esc(j.title)}</div><div class="item-m">${when(j.created)}</div></div>
        <div class="item-a">${j.status === "done" ? `
          <a class="link" href="${fileUrl(j.id,"mp4",1)}">Download</a>
          <a class="link" href="${fileUrl(j.id,"srt",1)}">.srt</a>
          <a class="link" href="${fileUrl(j.id,"vtt",1)}">.vtt</a>
          <button class="link" data-act="reveal">Show</button>` : ""}
          ${["done","failed","cancelled"].includes(j.status) ? `<button class="link rm" data-act="rm" title="Remove from this list (the file stays on disk)">Remove</button>`
            : j.status !== "cancelling" ? `<button class="link rm" data-act="cancel">Cancel</button>` : ""}
        </div>
      </div>
    </article>`).join("")}</div>`;
  return list;
}
$("#lib").addEventListener("click", async e => {
  const item = e.target.closest(".item"); if(!item) return;
  const id = item.dataset.id, act = e.target.closest("[data-act]")?.dataset.act;
  if(act === "reveal") return fetch(`/api/jobs/${id}/reveal`, {method:"POST"});
  if(act === "rm"){ await fetch(`/api/jobs/${id}`, {method:"DELETE"}); loadLibrary(); return; }
  if(act === "cancel"){ if(confirm("Stop creating this video?")){ await fetch(`/api/jobs/${id}/cancel`, {method:"POST"}); loadLibrary(); } return; }
  if(e.target.closest(".thumb") && item.querySelector("video")){
    const j = await api(`/api/jobs/${id}`); $("#cardCreate").classList.remove("locked"); showResult(j);
    $("#cardCreate").scrollIntoView({behavior:"smooth", block:"center"});
    reopen(j);
  }
});

// an old video, opened from the list: its module and the settings it was made with come back, so "Try another voice or music"
// works on it (changing only the music or its level reuses the picture and remixes the sound; a new voice re-times the slides)
async function reopen(j){
  try{
    const r = await post(`/api/jobs/${j.id}/reopen`, {});
    showUpload(r.upload);
    const st = r.settings, known = (list, id) => list.some(x => x.id === id);
    if(known(state.options.voices, st.voice)) select("voice", st.voice, false);
    if(st.music === "none" || known(state.options.music, st.music) || st.music.startsWith("upload:")) select("music", st.music, false);
    state.speed = st.speed;
    [["#vol", "volume", st.music_volume], ["#qual", "quality", st.quality], ["#burn", "burn", st.burn ? "on" : "off"]].forEach(([sel, key, v]) => {
      state[key] = v; document.querySelectorAll(`${sel} button`).forEach(b => b.setAttribute("aria-checked", b.dataset.v === v)); });
    state.cast = st.cast || {}; renderCast();
    state.lastJob = {upload: r.upload.upload_id, voice: st.voice, music: st.music, volume: st.music_volume, quality: st.quality, burn: state.burn, cast: state.cast};
    state.made[fullKey()] = j;
    view("result"); summary();
  }catch(err){ toast(err.message); }
}

// open a video package: its module, voice clips and settings come back, ready to make again (or to try another voice or music)
async function openPackage(files){
  if(!files.length) return;
  const fd = new FormData();
  for(const f of files) fd.append("files", f, f.webkitRelativePath || f.name);
  toast("Opening the package…");
  try{
    const r = await api("/api/packages/open", {method: "POST", body: fd});
    showUpload(r.upload);
    const st = r.settings, known = (list, id) => list.some(x => x.id === id);
    if(known(state.options.voices, st.voice)) select("voice", st.voice, false);
    if(st.music === "none" || known(state.options.music, st.music) || st.music.startsWith("upload:")) select("music", st.music, false);
    state.speed = st.speed;
    [["#vol", "volume", st.music_volume], ["#qual", "quality", st.quality], ["#burn", "burn", st.burn ? "on" : "off"]].forEach(([sel, key, v]) => {
      state[key] = v; document.querySelectorAll(`${sel} button`).forEach(b => b.setAttribute("aria-checked", b.dataset.v === v)); });
    state.cast = st.cast || {}; renderCast();
    view("create"); summary();
    toast(`Opened “${r.name}”${r.clips_added ? ` with ${r.clips_added} voice clips` : ""}.${r.project ? " It's also in your modules on the Write page." : ""}`);
    $("#cardCreate").scrollIntoView({behavior: "smooth", block: "center"});
  }catch(err){ toast(err.message); }
}
$("#pkgDir").addEventListener("change", e => { openPackage([...e.target.files]); e.target.value = ""; });
$("#pkgZip").addEventListener("change", e => { openPackage([...e.target.files]); e.target.value = ""; });

/* ---------- characters: each one's voice for this video (the narrator is chosen above) ---------- */
state.cast = {};                                        // character -> voice chosen for this video, only where it differs from the module's own
let castVoices = null;
async function castVoiceList(){ if(!castVoices){ try{ castVoices = (await api("/api/voices/characters")).voices; }catch(e){ castVoices = []; } } return castVoices; }
const castValue = (id, pitch, pitched) => id + (pitch && pitch !== "0" && !pitched ? " " + pitch : "");
const online = v => /^(el|gg|gq):/.test(v || "");                       // a voice from ElevenLabs, Google or Groq (the others are made on this computer)
async function renderCast(){
  const u = state.upload, cast = (u && u.cast) || [];
  $("#castBox").hidden = !cast.length; if(!cast.length) return;
  const list = await castVoiceList(), groups = [...new Set(list.map(v => v.group))];
  $("#castRows").innerHTML = cast.map((c, i) => {
    const own = castValue(c.choice, c.pitch, false), chosen = state.cast[c.name] || own;
    const [id, lift] = (chosen.match(/^(\S+)(?: ([+-]\d{1,2}))?$/) || [, chosen, "0"]).slice(1);
    const opts = groups.map(g => `<optgroup label="${esc(g)}">` + list.filter(v => v.group === g).map(v =>
      `<option value="${esc(v.id)}" data-pitched="${v.pitched ? 1 : ""}" ${v.id === id ? "selected" : ""}>${esc(v.name)}: ${esc(v.description)}</option>`).join("") + `</optgroup>`).join("");
    const known = list.some(v => v.id === id);
    return `<div class="cast-row${state.cast[c.name] ? " changed" : ""}" data-i="${i}">
      ${c.picture ? `<img class="cast-pic" src="/api/media/${encodeURIComponent(c.picture)}/preview" alt="">` : `<div class="cast-pic none">${esc(c.name[0])}</div>`}
      <div class="cast-name"><b>${esc(c.name)}</b><small>${c.lines} line${c.lines === 1 ? "" : "s"}${c.sex ? " · " + c.sex : ""}</small></div>
      <select class="cast-voice" aria-label="${esc(c.name)}'s voice">${known ? "" : `<option value="${esc(id)}" selected>${esc(id)} (this module's)</option>`}${opts}</select>
      <select class="cast-pitch" aria-label="${esc(c.name)}'s pitch" title="Lift a voice to make it sound more like a character">
        ${[["0", "Natural pitch"], ["+2", "A little higher"], ["+4", "Higher, playful"], ["+6", "Cartoon"], ["-2", "A little lower"]].map(([v, l]) => `<option value="${v}" ${v === (lift || "0") ? "selected" : ""}>${l}</option>`).join("")}</select>
      <button class="play" type="button" aria-label="Listen to ${esc(c.name)}'s voice">${playSvg}</button>
      <div class="cast-foot">${state.cast[c.name] ? `<span>Changed for this video.</span><button class="link" type="button" data-cast="reset">Back to ${esc(c.name)}'s own</button>` : `<span>${esc(c.name)}'s own voice in this module.</span>`}
        ${c.picture ? `<button class="link" type="button" data-cast="save" title="Use this voice for ${esc(c.name)} in every module from now on">Make it ${esc(c.name)}'s voice everywhere</button>` : ""}
        ${online(state.voice) && !online(id) ? `<span class="cast-mixed">Made on this computer, next to an online narrator: they won't sound like one recording, and ${esc(c.name)} can't act on tones. Choose a voice from the narrator's service for a closer match.</span>` : ""}</div>
    </div>`;
  }).join("");
  $("#castRows").querySelectorAll(".cast-row").forEach(row => {
    const v = row.querySelector(".cast-voice"), p = row.querySelector(".cast-pitch");
    const fix = () => { const o = v.selectedOptions[0]; p.disabled = !!(o && o.dataset.pitched); if(p.disabled) p.value = "0"; }; fix();
  });
}
function castChoiceOf(row){
  const v = row.querySelector(".cast-voice"), p = row.querySelector(".cast-pitch"), o = v.selectedOptions[0];
  return castValue(v.value, p.value, !!(o && o.dataset.pitched));
}
$("#castRows").addEventListener("change", e => {
  const row = e.target.closest(".cast-row"); if(!row) return;
  const c = state.upload.cast[+row.dataset.i], val = castChoiceOf(row), own = castValue(c.choice, c.pitch, false);
  if(val === own) delete state.cast[c.name]; else state.cast[c.name] = val;
  renderCast(); summary(); afterChange();
});
$("#castRows").addEventListener("click", async e => {
  const row = e.target.closest(".cast-row"); if(!row) return;
  const c = state.upload.cast[+row.dataset.i];
  if(e.target.closest(".play")){ const b = e.target.closest(".play"); preview(b, `/api/voice-sample/${encodeURIComponent(castChoiceOf(row))}`); return; }
  const act = e.target.closest("[data-cast]")?.dataset.cast;
  if(act === "reset"){ delete state.cast[c.name]; renderCast(); summary(); afterChange(); }
  if(act === "save"){
    try{ await post(`/api/media/${encodeURIComponent(c.picture)}`, {voice: castChoiceOf(row)}, "PATCH");
      toast(`${c.name} now speaks with this voice in every module (new designs and updates; this video uses it already).`); }
    catch(err){ toast(err.message); }
  }
});

/* ---------- start ---------- */
(async () => {
  await loadOptions();
  await loadLibrary();
  const active = await api("/api/active");       // jobs keep running on this computer even if the page was closed
  const video = active.find(j => j.kind !== "preview"), preview = active.filter(j => j.kind === "preview").pop();
  if(video || preview) $("#cardCreate").classList.remove("locked");
  if(preview) pollPreview(preview, null);
  if(video) track(video);
  setInterval(() => loadLibrary().catch(() => {}), 4000);                 // keeps the list current if work was started elsewhere
})().catch(err => toast(err.message));
