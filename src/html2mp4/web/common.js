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
  if(!document.querySelector(".page")) return;                              // a page of its own (the admin page): nothing to route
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

/* ---------- signing in (only when the Studio runs with sign-in on; on a laptop none of this shows) ---------- */
// every write carries the Studio's request header (cross-site forms can't), and a lapsed session goes back to the sign-in page
(function(){
  const plain = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = typeof input === "string" ? input : input.url, method = (init.method || (input.method) || "GET").toUpperCase();
    if(!["GET", "HEAD", "OPTIONS"].includes(method) && (url.startsWith("/") || url.startsWith(location.origin))){
      const h = new Headers(init.headers || (typeof input === "string" ? undefined : input.headers)); h.set("X-Studio-Request", "1");
      init = {...init, headers: h};
    }
    const r = await plain(input, init);
    if((r.status === 401 || r.status === 403) && (url.startsWith("/api/") || url.startsWith(location.origin + "/api/"))){
      const b = await r.clone().json().catch(() => ({}));
      if(b.signin || b.password_change) location.assign("/login");
    }
    return r;
  };
})();
async function showSignedIn(){
  let me; try{ me = await (await fetch("/api/auth/me")).json(); }catch{ return; }
  if(!me.enabled || !me.user) return;
  document.body.dataset.signedIn = "1"; document.body.dataset.admin = me.user.is_admin ? "1" : "";
  const tabs = document.querySelector(".top .tabs");
  if(me.user.is_admin && tabs && !tabs.querySelector('a[href="/admin"]')) tabs.insertAdjacentHTML("beforeend", `<a href="/admin">Admin</a>`);
  let chip = $("#userChip");
  if(!chip){ chip = document.createElement("span"); chip.className = "user-chip"; chip.id = "userChip"; document.querySelector(".top-in").append(chip); }
  chip.innerHTML = `<span class="who" title="Signed in as ${esc(me.user.username)}" aria-label="Signed in as ${esc(me.user.username)}">${esc(me.user.username[0])}</span><button class="link" type="button" id="signOut">Sign out</button>`;
  $("#signOut").addEventListener("click", async () => { await fetch("/api/auth/logout", {method: "POST"}); location.assign("/login"); });
  document.querySelectorAll(".lib-h > span").forEach(e => { if(/Narrated Videos folder/.test(e.textContent)) e.textContent = "Private to you"; });
  document.querySelectorAll(".made-where").forEach(e => { e.textContent = "Videos are made on the Studio's server."; });
  document.querySelectorAll(".key-where").forEach(e => { e.textContent = "Keys are stored on the Studio's server, used for the whole team, and can be changed only by an admin."; });
  const settings = $("#page-settings");
  if(settings && !me.user.is_admin && !$("#adminOnlyNote"))
    settings.insertAdjacentHTML("afterbegin", `<div class="admin-only-note" id="adminOnlyNote">Settings are shared by the whole team for now, so only an admin can change them. You can still see how things are set up.</div>`);
}
addEventListener("DOMContentLoaded", showSignedIn);
