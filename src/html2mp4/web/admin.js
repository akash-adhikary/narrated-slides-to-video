// The admin page (login mode, admins only): people who can sign in, temporary passwords, roles.
(function(){
  const A = {me: null};
  const when = t => t ? new Date(t * 1000).toLocaleString(undefined, {month: "short", day: "numeric", hour: "numeric", minute: "2-digit"}) : "Never";
  const send = (url, body, method = "POST") => api(url, {method, headers: {"Content-Type": "application/json"}, body: JSON.stringify(body || {})});

  function showTemp(who, pw){ $("#tempWho").textContent = who; $("#tempPw").textContent = pw; $("#tempBox").hidden = false; $("#tempBox").scrollIntoView({block: "nearest"}); }
  $("#tempCopy").addEventListener("click", async () => { try{ await navigator.clipboard.writeText($("#tempPw").textContent); toast("Copied"); }catch{ toast("Select the password and copy it"); } });
  $("#tempClose").addEventListener("click", () => { $("#tempBox").hidden = true; $("#tempPw").textContent = ""; });

  async function load(){
    const [{user}, {users}] = await Promise.all([api("/api/auth/me"), api("/api/admin/users")]);
    A.me = user;
    $("#userCount").textContent = `${users.length} ${users.length === 1 ? "person" : "people"}`;
    $("#userRows").innerHTML = users.map(u => {
      const me = u.id === A.me.id;
      const status = u.disabled ? `<span class="pill off">Disabled</span>` : u.must_change ? `<span class="pill wait">Temporary password</span>` : `<span class="pill ok">Active</span>`;
      return `<tr data-id="${u.id}" data-name="${esc(u.username)}">
        <td><b>${esc(u.username)}</b>${me ? ` <small class="you">You</small>` : ""}</td>
        <td>${u.is_admin ? "Admin" : "Member"}</td><td>${status}</td><td>${when(u.last_login)}</td>
        <td class="admin-acts">${me ? "" : `<button class="link" data-act="reset">Reset password</button>
          <button class="link" data-act="role">${u.is_admin ? "Remove admin" : "Make admin"}</button>
          <button class="link ${u.disabled ? "" : "danger"}" data-act="${u.disabled ? "enable" : "disable"}">${u.disabled ? "Enable" : "Disable"}</button>`}</td></tr>`;
    }).join("");
  }

  $("#addForm").addEventListener("submit", async e => {
    e.preventDefault();
    try{
      const r = await send("/api/admin/users", {username: $("#newName").value.trim(), admin: $("#newAdmin").checked});
      $("#newName").value = ""; $("#newAdmin").checked = false;
      showTemp(r.user.username, r.temporary_password); await load();
    }catch(err){ toast(err.message); }
  });

  $("#userRows").addEventListener("click", async e => {
    const b = e.target.closest("[data-act]"); if(!b) return;
    const row = b.closest("tr"), id = row.dataset.id, name = row.dataset.name, act = b.dataset.act;
    try{
      if(act === "reset"){
        if(!confirm(`Give ${name} a new temporary password? They'll be signed out and must choose a new one.`)) return;
        showTemp(name, (await send(`/api/admin/users/${id}/reset`)).temporary_password);
      }else if(act === "role"){
        const make = b.textContent.startsWith("Make");
        if(!confirm(make ? `Make ${name} an admin? They'll manage people, keys and settings.` : `Remove ${name}'s admin rights?`)) return;
        await send(`/api/admin/users/${id}`, {admin: make}, "PATCH");
      }else{
        const off = act === "disable";
        if(off && !confirm(`Disable ${name}? They'll be signed out and can't sign in until you enable them again.`)) return;
        await send(`/api/admin/users/${id}`, {disabled: off}, "PATCH");
      }
      await load();
    }catch(err){ toast(err.message); }
  });

  load().catch(err => toast(err.message));
})();
