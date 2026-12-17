// Shared helpers and page routing.
const $ = s => document.querySelector(s);
const fmt = s => { s = Math.max(0, Math.round(s)); const m = Math.floor(s/60); return m ? `${m} min ${String(s%60).padStart(2,"0")} s` : `${s} s`; };
const clock = s => { s = Math.round(s); return `${Math.floor(s/60)}:${String(s%60).padStart(2,"0")}`; };
const esc = s => String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function toast(msg){ const t = $("#toast"); t.textContent = msg; t.classList.add("show"); clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("show"), 2600); }
async function api(url, opts){ const r = await fetch(url, opts); const b = await r.json().catch(() => ({})); if(!r.ok) throw new Error(b.detail || "Something went wrong."); return b; }
addEventListener("scroll", () => $("#top").classList.toggle("scrolled", scrollY > 8), {passive:true});

/* ---------- pages: #create, #settings (and #library, which lives on the Create page) ---------- */
const PAGES = ["write", "create", "settings"];
const pageHooks = {};                       // page name -> function run when the page is shown
function route(){
  const [h, arg, ver] = (location.hash.slice(1) || "write").split("/");     // #write/<module id>[/v<n>] opens that module, at that version
  const page = PAGES.includes(h) ? h : "create";
  document.body.dataset.page = page;
  document.querySelectorAll(".page").forEach(p => p.hidden = p.id !== `page-${page}`);
  document.querySelectorAll(".tabs a").forEach(a => a.dataset.page === page ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  if(h === "library") setTimeout(() => $("#library").scrollIntoView({behavior:"smooth"}), 50);
  else scrollTo({top:0});
  pageHooks[page]?.(arg ? decodeURIComponent(arg) : "", ver || "");
}
addEventListener("hashchange", route);
addEventListener("DOMContentLoaded", route);

/* ---------- What's new: shown once after an update, and from the header ---------- */
async function whatsNew(show){
  let w; try{ w = await api("/api/whatsnew"); }catch(e){ return; }
  const seen = (() => { try{ return localStorage.getItem("h2m-seen-version"); }catch(e){ return null; } })();
  $("#wnDot").hidden = seen === w.version;
  if(!show && seen === w.version) return;                                     // seen already: only from the header link
  $("#wnVer").textContent = `Version ${w.version} · ${w.date}`; $("#wnLead").textContent = w.headline;
  $("#wnBody").innerHTML = w.sections.map(s => `<section class="wn-sec"><h3>${esc(s.title)}</h3>` +
    s.items.map(([t, d]) => `<div class="wn-item"><i></i><div><b>${esc(t)}</b><span>${esc(d)}</span></div></div>`).join("") + `</section>`).join("");
  const done = () => { try{ localStorage.setItem("h2m-seen-version", w.version); }catch(e){} $("#wnDot").hidden = true; };
  $("#wnDlg").onclose = done; $("#wnDlg").open || $("#wnDlg").showModal();
}
$("#wnOpen").addEventListener("click", () => whatsNew(true));
$("#wnClose").addEventListener("click", () => $("#wnDlg").close());
$("#wnOk").addEventListener("click", () => $("#wnDlg").close());
$("#wnDlg").addEventListener("click", e => { if(e.target === e.currentTarget) e.currentTarget.close(); });
setTimeout(() => whatsNew(false), 900);

/* ---------- Report a problem: one file to send on, made and read here first ---------- */
const pageErrors = [];
addEventListener("error", e => { if(e.message) pageErrors.push(`${new Date().toISOString()} ${e.message} (${(e.filename || "").split("/").pop()}:${e.lineno || 0})`); });
addEventListener("unhandledrejection", e => pageErrors.push(`${new Date().toISOString()} ${e.reason && e.reason.message || e.reason}`));
const rpModule = () => (document.body.dataset.page === "write" && typeof W !== "undefined" && W.project) || null;
const rpBody = more => JSON.stringify({project: rpModule(), note: $("#rpNote").value, chat: $("#rpChat").checked, script: $("#rpScript").checked, slides: $("#rpSlides").checked,
  browser: {agent: navigator.userAgent, page: location.hash, errors: pageErrors.slice(-20)}, ...more});
const rpPost = more => fetch("/api/report", {method: "POST", headers: {"Content-Type": "application/json"}, body: rpBody(more)});
async function rpPreview(){
  if(!$("#rpSee").open) return;
  const r = await rpPost({preview: true}).then(r => r.json()).catch(() => null);
  $("#rpText").textContent = r && r.text || "Couldn't prepare it. Is the Studio still running?";
}
$("#rpOpen").addEventListener("click", () => {
  const m = !!rpModule(); $("#rpState").textContent = "";
  document.querySelectorAll("#rpDlg .rp-opt").forEach(o => o.hidden = !m);
  $("#rpFor").textContent = m ? `It will cover “${($("#aiModule").textContent || "").trim() || "the module you have open"}”:` : "No module is open, so it will cover the Studio itself. If the problem is in a module, open that one on the Write page first.";
  $("#rpDlg").showModal(); rpPreview(); $("#rpNote").focus();
});
$("#rpClose").addEventListener("click", () => $("#rpDlg").close());
$("#rpDlg").addEventListener("click", e => { if(e.target === e.currentTarget) e.currentTarget.close(); });
$("#rpSee").addEventListener("toggle", rpPreview);
$("#rpDlg").addEventListener("change", rpPreview);
$("#rpSave").addEventListener("click", async () => {
  const b = $("#rpSave"); b.disabled = true; $("#rpState").textContent = "Making it…";
  try{
    const r = await rpPost(); if(!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || "It couldn't be made.");
    const name = decodeURIComponent((/filename\*=(?:UTF-8'')?([^;]+)/i.exec(r.headers.get("Content-Disposition")) || [])[1] || "problem-report.zip");
    const a = document.createElement("a"); a.href = URL.createObjectURL(await r.blob()); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000);
    $("#rpState").textContent = "Saved in your Downloads folder. Send that file on."; $("#rpNote").value = "";
  }catch(e){ $("#rpState").textContent = e.message; }
  b.disabled = false;
});
