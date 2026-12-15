// The sign-in page (login mode only): sign in, and choose a new password when one is due.
(function(){
  const $ = s => document.querySelector(s);
  const H = {"Content-Type": "application/json", "X-Studio-Request": "1"};
  async function send(url, body){
    const r = await fetch(url, {method: "POST", headers: H, body: JSON.stringify(body)});
    const b = await r.json().catch(() => ({}));
    if(!r.ok) throw new Error(b.detail || "Something went wrong. Try again.");
    return b;
  }
  function err(el, msg){ el.textContent = msg; el.hidden = !msg; }
  function showChange(){ $("#signIn").hidden = true; $("#change").hidden = false; $("#current").focus(); }
  const next = () => location.replace("./");                 // the Studio's home, wherever it is served (a site root or a path)

  fetch("/api/auth/me").then(r => r.json()).then(m => {
    if(m.user && m.user.must_change) showChange();
    else if(m.user) next();
  }).catch(() => {});

  $("#signInForm").addEventListener("submit", async e => {
    e.preventDefault(); err($("#signInErr"), ""); $("#signInGo").disabled = true;
    try{
      const r = await send("/api/auth/login", {username: $("#username").value, password: $("#password").value});
      if(r.user.must_change){ $("#current").value = $("#password").value; showChange(); $("#newPw").focus(); }
      else next();
    }catch(x){ err($("#signInErr"), x.message); $("#password").select(); }
    finally{ $("#signInGo").disabled = false; }
  });

  $("#changeForm").addEventListener("submit", async e => {
    e.preventDefault(); err($("#changeErr"), "");
    if($("#newPw").value !== $("#newPw2").value){ err($("#changeErr"), "The two new passwords don't match."); return; }
    $("#changeGo").disabled = true;
    try{ await send("/api/auth/password", {current: $("#current").value, new: $("#newPw").value}); next(); }
    catch(x){ err($("#changeErr"), x.message); }
    finally{ $("#changeGo").disabled = false; }
  });
})();
