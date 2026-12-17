// The media library: images any module can use (Settings > Media library), the image picker above the script, and image
// attachments in the assistant. Edits (cut out, make it talk, crop...) make a new image; the original stays.
const M = {items: [], kinds: [], open: null, crop: null};
const KIND_LABEL = {mascot: "Mascot", logo: "Logo", icon: "Icon", photo: "Photo", background: "Background", other: "Other"};
const kb = n => n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`;
const badge = it => it.video ? "Clip" : it.animated ? ({talk: "Talks", character: "Alive"}[it.animated.mode] || "Moves") : it.transparent ? "Cut-out" : "";

async function loadMedia(){
  const r = await api("/api/media").catch(() => ({items: [], kinds: []}));
  M.items = r.items; M.kinds = r.kinds; renderMedia(); renderPicker();
  return r.items;
}
// What the library shows: groups that fold, and a search over names, companies, types and descriptions (every word typed has to be there).
const plain = s => String(s || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
function findMedia(q){
  const words = plain(q).split(/\s+/).filter(Boolean);
  return M.items.filter(it => !it.action_of).filter(it => {        // a clip cut out as a character's action lives with that character
    const t = plain([it.name, it.company, it.speaker, KIND_LABEL[it.kind] || it.kind, badge(it), it.description, it.pack && it.note].join(" ")); return words.every(w => t.includes(w)); }).slice().reverse();
}
const GROUPS = {character: "Characters", clip: "Clips", mascot: "Mascots", photo: "Photos", logo: "Logos", icon: "Icons", background: "Backgrounds", other: "Other"};
const groupOf = it => it.pack ? "pack:" + it.pack : it.animated && it.animated.mode === "character" ? "character" : it.video ? "clip" : GROUPS[it.kind] ? it.kind : "other";
const onDark = it => it.pack && it.on === "dark" ? " ondark" : "";       // a white logo is shown on a dark tile, or it couldn't be seen
const fold = {get all(){ try{ return JSON.parse(localStorage.getItem("h2m-media-fold")) || {}; }catch(e){ return {}; } },
  set(k, open){ try{ localStorage.setItem("h2m-media-fold", JSON.stringify({...fold.all, [k]: open})); }catch(e){} }};
const groupOpen = (k, n) => k in fold.all ? fold.all[k] : n <= 12;       // a big group starts closed
function renderMedia(){
  const g = $("#mdGrid"); if(!g) return;
  const q = $("#mdSearch").value.trim(), shown = findMedia(q), total = M.items.filter(it => !it.action_of).length, by = {};
  shown.forEach(it => (by[groupOf(it)] = by[groupOf(it)] || []).push(it));
  const keys = [...Object.keys(GROUPS), ...Object.keys(by).filter(k => k.startsWith("pack:")).sort()].filter(k => by[k]);
  $("#mdCount").textContent = total ? `${total} item${total > 1 ? "s" : ""} any module can use` : "Images and clips any module can use";
  $(".md-find").hidden = !total; $("#mdAll").hidden = !!q || !keys.length;
  $("#mdAll").textContent = keys.some(k => groupOpen(k, by[k].length)) ? "Collapse all" : "Expand all";
  g.innerHTML = keys.map(k => `<details class="md-group" data-g="${esc(k)}" ${q || groupOpen(k, by[k].length) ? "open" : ""}><summary>${esc(GROUPS[k] || (by[k][0].note || "From a pack").replace(/^from /, ""))}<span>${by[k].length}</span></summary><div class="md-grid">`
    + by[k].map(it => `<button type="button" class="md-card" data-id="${esc(it.id)}">
      <span class="md-th${it.transparent ? " chk" : ""}${onDark(it)}"><img src="${it.preview}" alt="" loading="lazy">${badge(it) ? `<i>${badge(it)}</i>` : ""}</span>
      <b>${esc(it.name)}</b><small>${KIND_LABEL[it.kind] || it.kind} · ${it.w}×${it.h} · ${kb(it.bytes)}</small></button>`).join("") + `</div></details>`).join("")
    || `<p class="md-empty">${total ? `Nothing matches “${esc(q)}”.` : "No images yet. Upload a mascot, a logo or an office photo to use them in your videos."}</p>`;
}
$("#mdSearch").addEventListener("input", renderMedia);
$("#mdGrid").addEventListener("click", e => {                             // (remembered only when a person folds it, not when a search opens it)
  const s = e.target.closest("summary"); if(!s || $("#mdSearch").value.trim()) return;
  fold.set(s.parentElement.dataset.g, !s.parentElement.open); setTimeout(() => { $("#mdAll").textContent = $("#mdGrid details[open]") ? "Collapse all" : "Expand all"; }, 0);
});
$("#mdAll").addEventListener("click", () => { const open = !$("#mdGrid details[open]"); document.querySelectorAll("#mdGrid details").forEach(d => fold.set(d.dataset.g, open)); renderMedia(); });
function foldLibrary(open){ $("#mdBody").hidden = !open; $("#mdFold").setAttribute("aria-expanded", open); }
$("#mdFold").addEventListener("click", () => { const open = $("#mdBody").hidden; fold.set("library", open); foldLibrary(open); });
foldLibrary(fold.all.library !== false);

/* ---------- uploading (Settings, and the assistant) ---------- */
async function uploadImages(files){
  const fd = new FormData(); [...files].forEach(f => fd.append("files", f));
  const r = await api("/api/media", {method: "POST", body: fd});
  if(r.errors && r.errors.length) toast(r.errors.join("; "));
  r.items.forEach(it => fold.set(groupOf(it), true)); $("#mdSearch").value = "";             // what was just added can be seen
  await loadMedia(); return r.items;
}
$("#mdFile").addEventListener("change", async e => {
  const files = e.target.files; if(!files.length) return;
  try{ const items = await uploadImages(files); toast(`Added ${items.length} image${items.length > 1 ? "s" : ""}. Claude is describing ${items.length > 1 ? "them" : "it"} in the background.`); setTimeout(loadMedia, 9000); }
  catch(err){ toast(err.message); }
  e.target.value = "";
});
const mdDrop = $("#mdDrop");
["dragover", "dragenter"].forEach(ev => mdDrop.addEventListener(ev, e => { e.preventDefault(); mdDrop.classList.add("over"); }));
["dragleave", "drop"].forEach(ev => mdDrop.addEventListener(ev, () => mdDrop.classList.remove("over")));
mdDrop.addEventListener("drop", async e => { e.preventDefault(); if(e.dataTransfer.files.length){ try{ await uploadImages(e.dataTransfer.files); toast("Added"); }catch(err){ toast(err.message); } } });

$("#mdDraw").addEventListener("click", async () => {
  const what = prompt("What should Claude draw? For example: a shield with a tick, for trust"); if(!what || !what.trim()) return;
  const b = $("#mdDraw"), t = b.textContent; b.disabled = true; b.textContent = "Drawing…";
  try{ const r = await post("/api/media/draw", {what: what.trim()}); fold.set(groupOf(r.item), true); await loadMedia(); openMedia(r.item.id); toast(`Drawn for about $${r.cost.toFixed(2)}`); }
  catch(err){ toast(err.message); }
  finally{ b.disabled = false; b.textContent = t; }
});

/* ---------- one image: details, edits, downloads ---------- */
$("#mdGrid").addEventListener("click", e => { const c = e.target.closest(".md-card"); if(c) openMedia(c.dataset.id); });
function openMedia(id){
  const it = M.items.find(x => x.id === id); if(!it) return;
  M.open = it; endCrop();
  const vid = $("#mdVid"); vid.hidden = !it.video; $("#mdImg").hidden = !!it.video;
  if (it.video) { vid.src = it.url + "?t=" + Date.now(); vid.play().catch(() => {}); } else { vid.removeAttribute("src"); vid.load(); $("#mdImg").src = it.preview + "?t=" + Date.now(); }
  $("#mdStage").classList.toggle("chk", !!it.transparent);
  $("#mdName").value = it.name; $("#mdDesc").value = it.description || ""; $("#mdSpeaker").value = it.speaker || "";
  $("#mdSpeakerL").hidden = !(it.animated && ["talk", "character"].includes(it.animated.mode));
  renderActor(it);
  $("#mdKind").innerHTML = M.kinds.map(k => `<option value="${k}" ${k === it.kind ? "selected" : ""}>${KIND_LABEL[k] || k}</option>`).join("");
  $("#mdMeta").textContent = [`${it.w}×${it.h}`, kb(it.bytes), it.format.toUpperCase(), it.transparent ? "transparent background" : "",
    it.video ? `${it.seconds} s clip` + (it.speech && it.speech.length ? `, speaks ${it.speech.map(([a, b]) => `${a}–${b} s`).join(", ")}` : ", no speech") : "",
    it.speaker ? `speaks as ${it.speaker}` : "",
    it.animated ? ({talk: "talks while the narrator speaks", character: "always moving; talks while the narrator speaks"}[it.animated.mode] || "loops") : "", it.note ? `made by ${it.note.replace(/_/g, " ")}` : ""].filter(Boolean).join(" · ");
  const fmts = it.format === "svg" ? [["svg"]] : it.video ? [["webm"], ["png"]] : it.animated ? [["gif"], ...(it.animated.rows > 1 ? [["gif", 1]] : []), ["webp"], ["png"]] : [["png"], ["jpg"], ["webp"], ["gif"]];
  $("#mdDl").innerHTML = fmts.map(([f, row]) => `<a class="link" href="/api/media/${encodeURIComponent(it.id)}/download?format=${f}${row ? "&row=1" : ""}">${f.toUpperCase()}${row ? " (talking)" : ""}${(it.animated || it.video) && f === "png" ? " (first frame)" : ""}</a>`).join("");
  document.querySelectorAll("#mdDlg .md-acts button").forEach(b => { const op = b.dataset.op || "crop";
    b.hidden = op === "character" ? !it.video : (it.video && op !== "remove_background");
    b.disabled = it.format === "svg" || (!!it.animated && !["resize", "flip", "trim", "pad", "rotate", "crop"].includes(op)) || (op === "animate" && !it.transparent)
      || (op === "character" && !(it.speech && it.speech.length)); });
  $("#mdDlg [data-op=character]").title = it.speech && it.speech.length ? "Makes a talking character from this clip: the quiet part becomes its idle loop, the speaking part its talking loop" : "This clip has no speech, so there's no talking part to use";
  $("#mdDlg [data-op=animate]").title = it.transparent ? "Claude finds the tail, ears and tongue; they move, the character breathes, and its mouth talks while the narrator speaks" : "Remove the background first: this works on a cut-out";
  $("#mdStatus").textContent = ""; $("#mdDlg").open || $("#mdDlg").showModal();
}
// a character: the voice it speaks with, and what it can do (clips of it, plus built-in motions)
const CV = {voices: null};
async function loadVoices(){ if(!CV.voices){ try{ CV.voices = await api("/api/voices/characters"); }catch(e){ CV.voices = {voices: []}; } } return CV.voices; }
async function renderActor(it){
  const isChar = it.animated && it.animated.mode === "character", isClip = !!it.video;
  $("#mdVoiceL").hidden = !isChar; $("#mdActions").hidden = !isChar; $("#mdClipTools").hidden = !isClip;
  if(isChar) $("#mdBundle").href = `/api/media/${encodeURIComponent(it.id)}/bundle`;
  if(isChar){
    const v = await loadVoices(); if(M.open !== it && M.open && M.open.id !== it.id) return;
    const [base, lift] = splitLift(it.voice), groups = [...new Set(v.voices.map(x => x.group))];
    const pick = x => base && (base === x.id || base.toLowerCase() === x.name.toLowerCase());
    let chosen = false;
    $("#mdVoice").innerHTML = `<option value="">Default (${esc((v.voices[0] || {}).name || "Puppy")})</option>` + groups.map(g => `<optgroup label="${esc(g)}">` + v.voices.filter(x => x.group === g).map(x => {
      const on = !chosen && pick(x); if(on) chosen = true;
      return `<option value="${esc(x.id)}" data-pitched="${x.pitched ? 1 : ""}" ${on ? "selected" : ""}>${esc(x.name)}: ${esc(x.description)}</option>`; }).join("") + `</optgroup>`).join("");
    $("#mdPitch").value = ["+2", "+4", "+6", "-2"].includes(lift) ? lift : "0"; pitchState(); charVoiceSaved();
    const clips = (it.actor && it.actor.clips) || {};
    $("#mdActionList").innerHTML = Object.entries(clips).map(([k, c]) => `<span class="md-chip clip" title="A clip of ${esc(it.speaker || it.name)}, ${c.seconds} s"><b>${esc(k)}</b><i>${c.seconds}s</i><button type="button" data-rm="${esc(k)}" aria-label="Remove ${esc(k)}">×</button></span>`).join("")
      + ((it.actor && it.actor.motions) || []).filter(m => !clips[m]).map(m => `<span class="md-chip" title="A built-in motion of the picture"><b>${esc(m)}</b></span>`).join("");
    const vids = M.items.filter(x => x.video && !x.action_of);
    $("#mdActClip").innerHTML = `<option value="">Choose a clip…</option>` + vids.map(x => `<option value="${esc(x.id)}">${esc(x.name)} (${x.seconds}s)</option>`).join("");
    $("#mdActName").value = "";
  }
  if(isClip){
    const chars = M.items.filter(x => x.animated && x.animated.mode === "character");
    $("#mdClipActor").innerHTML = chars.length ? chars.map(x => `<option value="${esc(x.id)}">${esc(x.name)}</option>`).join("") : `<option value="">No talking character yet</option>`;
    $("#mdClipAs").value = ""; $("#mdPartFrom").value = ""; $("#mdPartTo").value = "";
  }
}
// a narrator voice can be lifted for a character: saved as "<voice> +4"
function splitLift(v){ const m = String(v || "").match(/^(\S+) ([+-]\d{1,2})$/); return m ? [m[1], m[2]] : [String(v || ""), ""]; }
function pitchState(){ const o = $("#mdVoice").selectedOptions[0], fixed = !o || !o.value || !!o.dataset.pitched;
  $("#mdPitch").disabled = fixed; if(fixed) $("#mdPitch").value = "0"; }
function chosenVoice(){ const id = $("#mdVoice").value, p = $("#mdPitch").value; return id && p !== "0" && !$("#mdPitch").disabled ? `${id} ${p}` : id; }
// the voice saves as soon as it's chosen (and with its own button), so closing the window never loses it
function charVoiceSaved(){ const same = !!M.open && chosenVoice() === String(M.open.voice || "") ; const b = $("#mdVoiceSave");
  b.textContent = same ? "✓ Saved" : "Save voice"; b.disabled = same; }
async function saveCharVoice(){
  if(!M.open) return; const id = M.open.id, v = chosenVoice(), b = $("#mdVoiceSave"); b.disabled = true; b.textContent = "Saving…";
  try{ const it = await post(`/api/media/${id}`, {voice: v}, "PATCH"); M.open.voice = it.voice || ""; const x = M.items.find(i => i.id === id); if(x) x.voice = it.voice;
    charVoiceSaved(); toast(`${M.open.speaker || M.open.name} now speaks with ${v ? $("#mdVoice").selectedOptions[0].textContent.split(":")[0] + ($("#mdPitch").disabled || $("#mdPitch").value === "0" ? "" : ` (${$("#mdPitch").selectedOptions[0].textContent.toLowerCase()})`) : "the default voice"}`); }
  catch(err){ $("#mdStatus").textContent = err.message; charVoiceSaved(); }
}
$("#mdVoice").addEventListener("change", () => { pitchState(); saveCharVoice(); });
$("#mdPitch").addEventListener("change", saveCharVoice);
$("#mdVoiceSave").addEventListener("click", saveCharVoice);
$("#mdVoiceTry").addEventListener("click", () => {
  const id = chosenVoice() || (CV.voices && CV.voices.voices[0] ? CV.voices.voices[0].id : "puppy");
  const a = new Audio(`/api/voice-sample/${encodeURIComponent(id)}`); $("#mdStatus").textContent = "Playing a sample…"; a.onended = () => $("#mdStatus").textContent = ""; a.play().catch(e => $("#mdStatus").textContent = "The sample couldn't be played: " + e.message);
});
$("#mdActionList").addEventListener("click", async e => {
  const b = e.target.closest("[data-rm]"); if(!b) return;
  try{ await api(`/api/media/${M.open.id}/actions/${encodeURIComponent(b.dataset.rm)}`, {method: "DELETE"}); await loadMedia(); openMedia(M.open.id); toast(`Removed “${b.dataset.rm}”`); }catch(err){ toast(err.message); }
});
$("#mdActAdd").addEventListener("click", async () => {
  try{ await post(`/api/media/${M.open.id}/actions`, {name: $("#mdActName").value, clip: $("#mdActClip").value}); const id = M.open.id; await loadMedia(); openMedia(id); toast("Added"); }
  catch(err){ $("#mdStatus").textContent = err.message; }
});
$("#mdClipLink").addEventListener("click", async () => {
  const actor = $("#mdClipActor").value, btn = $("#mdClipLink"); if(!actor){ $("#mdStatus").textContent = "Make a talking character first (open a clip of a character speaking and choose Make a talking character)."; return; }
  const from = parseFloat($("#mdPartFrom").value), to = parseFloat($("#mdPartTo").value);          // optional: only this part of the clip
  btn.disabled = true; $("#mdStatus").textContent = "Cutting the clip out to match the character… (a few seconds)";
  try{ await post(`/api/media/${actor}/actions`, {name: $("#mdClipAs").value, clip: M.open.id, start: isNaN(from) ? null : from, end: isNaN(to) ? null : to}); await loadMedia(); toast(`Added as “${$("#mdClipAs").value}”`); $("#mdStatus").textContent = ""; }
  catch(err){ $("#mdStatus").textContent = err.message; }
  finally{ btn.disabled = false; }
});
$("#mdPartGo").addEventListener("click", () => runEdit("clip", {start: parseFloat($("#mdPartFrom").value), end: parseFloat($("#mdPartTo").value)}));
$("#mdClose").addEventListener("click", () => $("#mdDlg").close());
$("#mdDlg").addEventListener("close", () => $("#mdVid").pause());
$("#mdSave").addEventListener("click", async () => {
  try{ await post(`/api/media/${M.open.id}`, {name: $("#mdName").value, kind: $("#mdKind").value, description: $("#mdDesc").value, speaker: $("#mdSpeaker").value,
        ...(M.open.animated && M.open.animated.mode === "character" ? {voice: chosenVoice()} : {})}, "PATCH"); await loadMedia(); openMedia(M.open.id); toast("Saved"); }
  catch(err){ toast(err.message); }
});
$("#mdDescribe").addEventListener("click", async () => {
  $("#mdStatus").textContent = "Claude is looking at it…";
  try{ const it = await post(`/api/media/${M.open.id}/describe`, {}); $("#mdDesc").value = it.description; await loadMedia(); $("#mdStatus").textContent = it.suggested ? `Suggested name: “${it.suggested.name}” (${KIND_LABEL[it.suggested.kind]}).` : ""; }
  catch(err){ $("#mdStatus").textContent = err.message; }
});
$("#mdDelete").addEventListener("click", async () => {
  if(!confirm(`Delete “${M.open.name}” from the library? Slides already made keep their copy of it.`)) return;
  await api(`/api/media/${M.open.id}`, {method: "DELETE"}); $("#mdDlg").close(); loadMedia();
});
async function runEdit(op, params){
  const st = $("#mdStatus"); st.textContent = "Starting…";
  document.querySelectorAll("#mdDlg .md-acts button").forEach(b => b.disabled = true);
  try{
    const {id} = await post(`/api/media/${M.open.id}/edit`, {op, params});
    for(;;){
      await new Promise(r => setTimeout(r, 700));
      const j = await api(`/api/media/jobs/${id}`); st.textContent = j.label || "Working…";
      if(j.status === "done"){ await loadMedia(); openMedia(j.item.id); toast(`Made “${j.item.name}”`); return; }
      if(j.status === "failed") throw new Error(j.error);
    }
  }catch(err){ st.textContent = err.message; openMedia(M.open.id); st.textContent = err.message; }
}
document.querySelectorAll("#mdDlg .md-acts [data-op]").forEach(b => b.addEventListener("click", () => runEdit(b.dataset.op, b.dataset.p ? JSON.parse(b.dataset.p) : {})));

// crop: drag a box on the picture
function endCrop(){ M.crop = null; $("#mdCrop").hidden = true; $("#mdCropBar").hidden = true; $("#mdStage").classList.remove("cropping"); }
$("#mdCropGo").addEventListener("click", () => { M.crop = {box: null}; $("#mdCropBar").hidden = false; $("#mdStage").classList.add("cropping"); $("#mdCropApply").disabled = true; });
$("#mdCropCancel").addEventListener("click", endCrop);
$("#mdStage").addEventListener("pointerdown", e => {
  if(!M.crop) return; e.preventDefault();
  const r = $("#mdImg").getBoundingClientRect(), fx = x => Math.min(1, Math.max(0, (x - r.left) / r.width)), fy = y => Math.min(1, Math.max(0, (y - r.top) / r.height));
  const x0 = fx(e.clientX), y0 = fy(e.clientY), box = $("#mdCrop"), st = $("#mdStage").getBoundingClientRect();
  const move = ev => {
    const x1 = fx(ev.clientX), y1 = fy(ev.clientY); M.crop.box = [Math.min(x0, x1), Math.min(y0, y1), Math.max(x0, x1), Math.max(y0, y1)];
    Object.assign(box.style, {left: (r.left - st.left + M.crop.box[0] * r.width) + "px", top: (r.top - st.top + M.crop.box[1] * r.height) + "px",
      width: ((M.crop.box[2] - M.crop.box[0]) * r.width) + "px", height: ((M.crop.box[3] - M.crop.box[1]) * r.height) + "px"});
    box.hidden = false; $("#mdCropApply").disabled = (M.crop.box[2] - M.crop.box[0]) < 0.02 || (M.crop.box[3] - M.crop.box[1]) < 0.02;
  };
  const up = () => { removeEventListener("pointermove", move); removeEventListener("pointerup", up); };
  addEventListener("pointermove", move); addEventListener("pointerup", up);
});
$("#mdCropApply").addEventListener("click", () => { const b = M.crop && M.crop.box; endCrop(); if(b) runEdit("crop", {box: b}); });

/* ---------- Insert image (above the script): adds "Image: NAME" to the slide the cursor is in ---------- */
function renderPicker(){
  const m = $("#wImgMenu"); if(!m) return;
  const any = M.items.some(i => !i.action_of), q = $("#wImgSearch").value.trim(), found = findMedia(q); $("#wImgSearch").hidden = !any;
  m.innerHTML = `<div class="menu-h">Media library</div>` + (any ? found.map(it => `<button type="button" class="ip-row" data-name="${esc(it.name)}">
      <span class="ip-th${it.transparent ? " chk" : ""}${onDark(it)}"><img src="${it.preview}" alt="" loading="lazy"></span><span><b>${esc(it.name)}</b><small>${KIND_LABEL[it.kind] || it.kind}${badge(it) ? " · " + badge(it) : ""}</small></span></button>`).join("") || `<p class="ip-empty">Nothing matches “${esc(q)}”.</p>`
    : `<p class="ip-empty">No images yet. Add some in <a href="#settings">Settings > Media library</a>, or attach one in the assistant.</p>`);
}
$("#wImgPick").addEventListener("toggle", () => { if($("#wImgPick").open){ $("#wImgSearch").value = ""; loadMedia().then(() => $("#wImgSearch").focus()); } });
$("#wImgSearch").addEventListener("input", renderPicker);
$("#wImgMenu").addEventListener("click", e => {
  const b = e.target.closest(".ip-row"); if(!b) return;
  $("#wImgPick").open = false;
  const lines = box.value.split("\n"); let at = box.value.slice(0, box.selectionStart).split("\n").length - 1;
  let head = -1; for(let i = at; i >= 0; i--) if(lines[i].startsWith("## ")){ head = i; break; }
  if(head < 0){ head = lines.findIndex(l => l.startsWith("## ")); if(head < 0){ toast("Add a slide first: a line starting with '## '"); return; } }
  lines.splice(head + 1, 0, `Image: ${b.dataset.name}`);
  box.value = lines.join("\n"); draft.set(box.value); parseNow(); box.focus();
  toast(`Added to “${lines[head].slice(3)}”. The slide shows it when it's designed (or updated).`);
});

/* ---------- attaching images in the assistant ---------- */
C.attach = [];
function renderAttach(){
  const a = $("#aiAtt"), pics = C.attach.filter(x => !x.doc).length; a.hidden = !C.attach.length; a.classList.toggle("many", C.attach.length > 1);
  a.innerHTML = C.attach.map((it, k) => it.doc
    ? `<span class="ai-chip-img doc"><i aria-hidden="true">${esc(it.name.split(".").pop().slice(0, 4).toUpperCase())}</i><b>${esc(it.name)}</b><small>${it.words.toLocaleString()} words${it.cut ? ", first part only" : ""}</small><button type="button" data-k="${k}" aria-label="Remove">×</button></span>`
    : `<span class="ai-chip-img"><img src="${it.preview}" alt=""><b>${esc(it.name)}</b>`
    + `<input type="text" data-w="${k}" value="${esc(it.at || "")}" placeholder="Show it at these words (optional)" aria-label="The words in the script where ${esc(it.name)} appears" maxlength="120">`
    + `<button type="button" data-k="${k}" aria-label="Remove">×</button></span>`).join("")
    + (pics > 1 ? `<small class="ai-att-note">${pics} pictures: the assistant adds them all in one go.</small>` : "");
}
const isMedia = f => /^(image|video)\//.test(f.type) || /\.(svg|png|jpe?g|webp|gif|mp4|mov|webm|m4v)$/i.test(f.name);
async function attachFiles(files){
  const all = [...files], pics = all.filter(isMedia), docs = all.filter(f => !isMedia(f)), wrong = []; if(!all.length) return;
  const was = aiEl.state.textContent; aiEl.state.textContent = docs.length && !pics.length ? "Reading it…" : "Adding it to your library…";
  if(pics.length) try{ C.attach.push(...await uploadImages(pics)); }catch(err){ wrong.push(err.message); }
  if(docs.length) try{
    const fd = new FormData(); docs.forEach(f => fd.append("files", f)); const r = await api("/api/write/documents", {method: "POST", body: fd});
    C.attach.push(...r.items.map(d => ({...d, doc: true}))); wrong.push(...r.errors);
  }catch(err){ wrong.push(err.message); }
  renderAttach(); aiEl.state.textContent = was;
  const box = $("#aiDropNote"); box.hidden = !wrong.length; box.textContent = wrong.join(" ");                      // stays until the next message: a toast is easy to miss
  if(C.attach.length){ aiEl.input.focus(); if(!aiEl.input.value) aiEl.input.placeholder = "Say what to do with it…"; }
  render();
}
$("#aiFile").addEventListener("change", e => { attachFiles(e.target.files); e.target.value = ""; });
$("#aiAtt").addEventListener("input", e => { const w = e.target.closest("[data-w]"); if(w && C.attach[+w.dataset.w]) C.attach[+w.dataset.w].at = w.value; });
$("#aiAtt").addEventListener("keydown", e => { if(e.key === "Enter" && e.target.closest("[data-w]")){ e.preventDefault(); const n = $("#aiAtt").querySelectorAll("[data-w]")[+e.target.dataset.w + 1]; (n || aiEl.input).focus(); } });
$("#aiAtt").addEventListener("click", e => { const b = e.target.closest("[data-k]"); if(b){ C.attach.splice(+b.dataset.k, 1); renderAttach(); } });
aiEl.input.addEventListener("paste", e => { const f = [...(e.clipboardData || {}).files || []]; if(f.length){ e.preventDefault(); attachFiles(f); } });
aiEl.panel.addEventListener("dragover", e => { if([...e.dataTransfer.types].includes("Files")){ e.preventDefault(); aiEl.panel.classList.add("drop"); } });
aiEl.panel.addEventListener("dragleave", e => { if(!aiEl.panel.contains(e.relatedTarget)) aiEl.panel.classList.remove("drop"); });
aiEl.panel.addEventListener("drop", e => { aiEl.panel.classList.remove("drop"); if(e.dataTransfer.files.length){ e.preventDefault(); attachFiles(e.dataTransfer.files); } });

/* the card the chat shows after the assistant edited images */
function mediaCard(i){
  return `<div class="ai-card media"><h5>${SPARK.replace("<svg", '<svg stroke="none" fill="currentColor"')}Media library</h5><div class="ai-media">${i.media.map(r => r.item
    ? `<a class="ai-mi" href="#settings" data-id="${esc(r.item.id)}" title="Open in Settings > Media library"><span class="${r.item.transparent ? "chk" : ""}"><img src="${r.item.preview}?t=${Date.now()}" alt=""></span><b>${esc(r.item.name)}</b><small>${badge(r.item) || KIND_LABEL[r.item.kind] || ""}</small></a>`
    : `<div class="ai-mi bad"><b>${esc(r.op.replace(/_/g, " "))}</b><small>${esc(r.error)}</small></div>`).join("")}</div></div>`;
}
document.addEventListener("click", e => {
  const a = e.target.closest(".ai-mi[data-id]"); if(!a) return;
  setTimeout(async () => { await loadMedia(); openMedia(a.dataset.id); }, 250);
});
pageHooks.settings = (prev => async () => { await prev(); loadMedia(); })(pageHooks.settings);
loadMedia();

// bring in a character file
$("#mdMap").addEventListener("click", async () => {
  const places = prompt("Which places should the map show?\nSeparate several with ·  e.g.  Mountain View, California · Bangalore, India\n(An address pins the exact spot.)");
  if(!places || !places.trim()) return;
  const b = $("#mdMap"); b.disabled = true; b.textContent = "Making the map…";
  try{ const r = await api("/api/media/map", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({places})});
       toast(`Added “${r.item.name}”. Use it with an Image: line, or a Map: line in the script.`); loadMedia(); }
  catch(err){ toast(err.message); }
  finally{ b.disabled = false; b.textContent = "Add a map"; }
});
$("#mdImportFile").addEventListener("change", async e => {
  const f = e.target.files[0]; e.target.value = ""; if(!f) return;
  const fd = new FormData(); fd.append("file", f);
  try{
    toast("Importing the character…");
    const r = await api("/api/media/import", {method: "POST", body: fd});
    await loadMedia(); toast(`Imported “${r.item.name}”` + (r.notes.length ? ". " + r.notes[0] : ""));
  }catch(err){ toast(err.message); }
});
