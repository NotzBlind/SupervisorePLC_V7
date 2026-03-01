/* ============================================================
   USERS
   ============================================================ */
let uEditing = null;

function usersStatus(msg, ok=true){
  const el = document.getElementById("users_status");
  el.textContent = msg;
  el.style.color = ok ? "var(--ok)" : "var(--ko)";
}

async function loadUsers(){
  try{
    const res = await fetch("/api/users", { headers: {...authHeaders()} });
    const data = await res.json();
    if(!res.ok) throw new Error(data.detail || "Errore lettura utenti");
    renderUsers(data.users || []);
    usersStatus("Utenti caricati", true);
  }catch(e){
    usersStatus("Errore: " + (e.message || e), false);
  }
}

function usersOpenForm(user=null){
  const form = document.getElementById("u_form");
  if(form){
    form.style.display = "block";
    form.open = true;
  }
  uEditing = user?.username || null;
  const hint = document.getElementById("u_form_hint");
  if(hint) hint.textContent = uEditing ? ("Modifica: " + uEditing) : "Nuovo";

  document.getElementById("u_username").value = user?.username || "";
  document.getElementById("u_username").disabled = !!uEditing;

  document.getElementById("u_password").value = "";
  document.getElementById("u_role").value = user?.role || "viewer";
  document.getElementById("u_active").value = String(user?.is_active ?? "1");

  const idleNum = Number(user?.idle_timeout_minutes);
  const idleMin = Number.isFinite(idleNum) ? idleNum : 0;
  if(document.getElementById("u_idle_timeout")) document.getElementById("u_idle_timeout").value = String(idleMin);

  usersStatus("", true);
}

function usersCloseForm(){
  const form = document.getElementById("u_form");
  if(form){
    form.open = false;
    form.style.display = "none";
  }
  uEditing = null;
  const hint = document.getElementById("u_form_hint");
  if(hint) hint.textContent = "";
}

function renderUsers(users){
  const tb = document.getElementById("users_tbody");
  tb.innerHTML = "";

  users.forEach(u=>{
    const tr = document.createElement("tr");

    // Normalizza: alcune versioni precedenti potrebbero aver salvato stringhe non numeriche
    // (es. timestamp) dentro idle_timeout_minutes.
    const idleNum = Number(u.idle_timeout_minutes);
    const idleMin = Number.isFinite(idleNum) ? idleNum : 0;

    const tdU = document.createElement("td"); tdU.textContent = u.username;
    const tdR = document.createElement("td"); tdR.textContent = u.role;
    const tdA = document.createElement("td"); tdA.textContent = String(u.is_active)==="1" ? "Si" : "No";
    const tdIdle = document.createElement("td"); tdIdle.textContent = String(idleMin);
    const tdC = document.createElement("td"); tdC.textContent = u.created_at || "";
    const tdUp= document.createElement("td"); tdUp.textContent = u.updated_at || "";

    const tdX = document.createElement("td");

    const btnEdit = document.createElement("button");
    btnEdit.textContent = "Modifica";
    btnEdit.onclick = ()=>{
      usersOpenForm(u);
      usersStatus("Modifica: " + u.username, true);
      showSection("users");
    };

    const btnToggle = document.createElement("button");
    btnToggle.textContent = (String(u.is_active)==="1") ? "Disattiva" : "Attiva";
    btnToggle.onclick = async ()=>{
      try{
        const username = u.username;
        const role = u.role;
        const is_active = (String(u.is_active)==="1") ? 0 : 1;

        const res = await fetch("/api/users",{
          method:"POST",
          headers: {"Content-Type":"application/json", ...authHeaders()},
          body: JSON.stringify({username, password: "", role, is_active, idle_timeout_minutes: idleMin})
        });
        const out = await res.json();
        if(!res.ok) throw new Error(out.detail || "Errore");
        usersStatus("Aggiornato: " + username, true);
        await loadUsers();
    // chiudi editor
    usersCloseForm();
      }catch(e){
        usersStatus("Errore: " + (e.message || e), false);
      }
    };


    const btnDelete = document.createElement("button");
    btnDelete.textContent = "Elimina";
    btnDelete.onclick = async ()=>{
      const username = u.username;
      if(!confirm(`Eliminare definitivamente l'utente "${username}"? Questa azione non è reversibile.`)) return;
      try{
        const res = await fetch(`/api/users/${encodeURIComponent(username)}`,{
          method:"DELETE",
          headers: { ...authHeaders() }
        });
        const out = await res.json();
        if(!res.ok) throw new Error(out.detail || "Errore");
        usersStatus("Eliminato: " + username, true);
        await loadUsers();
    // chiudi editor
    usersCloseForm();
      }catch(e){
        usersStatus("Errore: " + (e.message || e), false);
      }
    };

    tdX.appendChild(btnEdit);
    tdX.appendChild(document.createTextNode(" "));
    tdX.appendChild(btnToggle);
    tdX.appendChild(document.createTextNode(" "));
    tdX.appendChild(btnDelete);

    tr.appendChild(tdU);
    tr.appendChild(tdR);
    tr.appendChild(tdA);
    tr.appendChild(tdIdle);
    tr.appendChild(tdC);
    tr.appendChild(tdUp);
    tr.appendChild(tdX);

    tb.appendChild(tr);
  });
}

async function upsertUser(){
  try{
    const username = document.getElementById("u_username").value.trim();
    const password = document.getElementById("u_password").value;
    const role = document.getElementById("u_role").value;
    const is_active = Number(document.getElementById("u_active").value);
    const idle_timeout_minutes = Number((document.getElementById("u_idle_timeout")?.value) || 0);

    if(!username) throw new Error("Username obbligatorio");

    const res = await fetch("/api/users",{
      method:"POST",
      headers: {"Content-Type":"application/json", ...authHeaders()},
      body: JSON.stringify({username, password, role, is_active, idle_timeout_minutes})
    });
    const out = await res.json();
    if(!res.ok) throw new Error(out.detail || "Errore salvataggio utente");

    usersStatus("Utente salvato", true);
    document.getElementById("u_password").value = "";

    // Se ho modificato l'utente attualmente loggato, applica subito il nuovo idle timeout
    try{
      if(window.me && window.me.username && window.me.username === username){
        window.__idleSet?.(idle_timeout_minutes || 0);
      }
    }catch(e){}

    await loadUsers();
    // chiudi editor
    usersCloseForm();
  }catch(e){
    usersStatus("Errore: " + (e.message || e), false);
  }
}

function clearUserForm(){
  usersOpenForm(null);
}

function initUsersUI(){
  document.getElementById("btn_reload_users").onclick = loadUsers;
  document.getElementById("btn_save_user").onclick = upsertUser;
  document.getElementById("btn_new_user").onclick = ()=>usersOpenForm(null);
  document.getElementById("btn_cancel_user").onclick = (e)=>{ e?.preventDefault?.(); usersCloseForm(); };
}
