/* ============================================================
   CONFIG JS (injected)
   ============================================================ */
const POLL_INTERVAL_MS = (window.APP_CONFIG && window.APP_CONFIG.poll_ms) || 1000;

/* ============================================================
   STATE
   ============================================================ */
// Token storage: this project uses sessionStorage (non persistente tra riavvii browser)
let token = sessionStorage.getItem("auth_token") || "";
let me = null;

// Azioni critiche: richiedi sempre credenziali prima di procedere (es. reset preventiva)
let pendingPrevResetAlarmId = null;
let loginPurpose = null; // "prev_reset" | null

let selectedPlc = localStorage.getItem("selected_plc") || null;
let snapshot = null;
let userOpenPlc = null;

const writeCache = {};     // key: "PLC.var" -> string
const liveRowBuilt = new Set();
const liveValCell = new Map();

let cfgObj = null;
let cfgSelectedPlc = null;

/* ============================================================
   HELPERS
   ============================================================ */
function authHeaders(){ return token ? {"Authorization":"Bearer "+token} : {}; }

function setToken(t){
  token = t || "";
  if(token) sessionStorage.setItem("auth_token", token);
  else sessionStorage.removeItem("auth_token");
}


function _b64urlDecodeToJson(seg){
  try{
    let s = String(seg||"").replace(/-/g,"+").replace(/_/g,"/");
    // pad
    while(s.length % 4) s += "=";
    const jsonStr = decodeURIComponent(Array.prototype.map.call(atob(s), c =>
      "%" + ("00" + c.charCodeAt(0).toString(16)).slice(-2)
    ).join(""));
    return JSON.parse(jsonStr);
  }catch(e){
    return null;
  }
}
function jwtPayload(){
  if(!token) return null;
  const parts = String(token).split(".");
  if(parts.length < 2) return null;
  return _b64urlDecodeToJson(parts[1]);
}

function escapeHtml(s){
  return String(s).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
}

function cssSafeId(s){
  return String(s).replace(/[^a-zA-Z0-9_\-]/g, "_");
}

function setAuthStatus(text, ok){
  const el = document.getElementById("auth_status");
  el.textContent = text;
  el.className = "pill " + (ok ? "ok" : "err");
}

function timeGreeting(){
  const h = new Date().getHours();
  if(h >= 5 && h < 12) return "Buongiorno";
  if(h >= 12 && h < 18) return "Buon pomeriggio";
  return "Buonasera";
}

/* ===== PERMESSI WRITE ===== */
function normRole(role){
  return String(role||"").toLowerCase().replace(/[^a-z]/g,"");
}

function roleLevel(role){
  const map = {viewer:0, operator:1, maintenance:2, admin:3, superadmin:4};
  return map[normRole(role)||"viewer"] ?? 0;
}
function canWriteNow(){
  // Se auth disabilitata nel config -> consentiamo scrittura
  if(me && me.auth_enabled === false) return true;

  // Caso normale: abbiamo /api/me
  if(me && me.username){
    return roleLevel(me.role) >= roleLevel("operator");
  }

  // Fallback robusto: se abbiamo un token valido, proviamo a leggere sub/role dal JWT.
  // (Il backend farà comunque enforcement, quindi è "safe": al massimo mostriamo i controlli e poi la write fallisce.)
  const p = jwtPayload() || {};
  const sub = (p.sub || "").trim();
  const r = p.role || p.roles || p.rol || p.r || "";
  if(!sub) return false;
  return roleLevel(r) >= roleLevel("operator");
}
function writeLockTooltip(){
  return "Bisogna effettuare il login";
}

/* Refresh immediato UI LIVE dopo login/logout (senza aspettare WS) */
function forceLiveUiRefresh(){
  if(!snapshot) return;
  // ricostruisco tabella per rigenerare i controlli write in base a me.role
  try{
    liveRowBuilt.clear();
    liveValCell.clear();
    buildLiveOnce(snapshot);
    updateLive(snapshot);
  }catch(e){
    // ignore
  }
}

/* ============================================================
   AUTH API
   ============================================================ */
async function refreshMe(){
  const $ = (id) => document.getElementById(id);

  const setText = (el, txt) => { if (el) el.textContent = txt; };
  const setDisplay = (el, v) => { if (el) el.style.display = v; };

  const hideIdleBanner = ()=>{ const b=document.getElementById("idle_banner"); if(b) b.style.display="none"; };
  try{
    const res  = await fetch("/api/me", { headers: { ...authHeaders() } });
    const data = await res.json();
    if(!res.ok) throw new Error(data.detail || "me failed");

    me = data;
    try{ window.me = me; }catch(e){}
    try{ window.__logSetRole?.(me.role, me.username); }catch(e){}

    const greet     = $("greet");
    const sub       = $("greet_sub");
    const logoutBtn = $("btn_logout");
    const sideUser  = $("sideUser");

    const navCfg        = $("nav_cfg");
    const navMachines   = $("nav_machines");
    const navUsers      = $("nav_users");
    const navLog        = $("nav_log");
    const navChat       = $("nav_chat");
    const navPrevManage = $("nav_prevmanage");
    const navShifts     = $("nav_shifts");

    if(me.auth_enabled === false){
      setAuthStatus("auth disabled", true);
      setText(greet, "Supervisore");
      setText(sub, "");
      setText(sideUser, "Auth disabilitata");
      setDisplay(logoutBtn, "none");
      try{ showLoginUI(false); }catch(e){}

      setDisplay(navCfg, "inline-block");
      setDisplay(navMachines, "inline-block");
      setDisplay(navUsers, "inline-block");
      setDisplay(navLog, "inline-block");
      setDisplay(navChat, "inline-block");
      setDisplay(navPrevManage, "inline-block");
      setDisplay(navShifts, "inline-block");
return;
    }

    if(me.username){
      setAuthStatus(`Loggato (${me.role})`, true);
      try{ window.__idleSet?.(me.idle_timeout_minutes || 0); }catch(e){}

      setText(greet, `${timeGreeting()}, ${me.username}`);
      setText(sub, `Ruolo: ${me.role}`);
      setText(sideUser, `${me.username} (${me.role})`);
      setDisplay(logoutBtn, "inline-block");
      try{ showLoginUI(false); }catch(e){}

      const isSuper = (normRole(me.role)==="superadmin");
      const isAdmin = ((normRole(me.role)==="admin" || normRole(me.role)==="superadmin"));
      const canSeeLogs = ((normRole(me.role)==="admin" || normRole(me.role)==="superadmin") || me.role === "operator" || me.role === "maintenance");

      setDisplay(navCfg, isAdmin ? "inline-block" : "none");
      setDisplay(navMachines, isAdmin ? "inline-block" : "none");
      setDisplay(navUsers, isAdmin ? "inline-block" : "none");
      setDisplay(navLog, canSeeLogs ? "inline-block" : "none");
      setDisplay(navChat, "inline-block");
      setDisplay(navPrevManage, canSeeLogs ? "inline-block" : "none");
      setDisplay(navShifts, isSuper ? "inline-block" : "none");
if(isAdmin){
        if (typeof loadConfig === "function") await loadConfig();
        if (typeof loadMachines === "function") await loadMachines(false);
        if (typeof loadUsers === "function") await loadUsers();
      }
      if(isSuper){
        if (typeof loadShifts === "function") await loadShifts(false);
      }else{
        try{ window.__setLogMode?.("prev", false); }catch(e){}
        try{ showSection("home"); }catch(e){}
      }
    } else {
      setAuthStatus("Non loggato", false);
      setText(greet, "Supervisore");
      setText(sub, "Accedi per configurare e gestire utenti (se abilitato).");
      setText(sideUser, "Non autenticato");
      setDisplay(logoutBtn, "none");
      try{ showLoginUI(true); }catch(e){}

      try{ window.__idleStop?.(); }catch(e){}


      try{ window.__idleSet?.(0); }catch(e){}
      try{ window.__idleHide?.(); }catch(e){}
      try{ hideIdleBanner(); }catch(e){}
      setDisplay(navCfg, "none");
      setDisplay(navMachines, "none");
      setDisplay(navUsers, "none");
      setDisplay(navLog, "none");
      setDisplay(navChat, "none");
      setDisplay(navPrevManage, "none");
      setDisplay(navShifts, "none");
      try{ showSection("home"); }catch(e){}
    }
  }catch(e){
    me = null;
    setAuthStatus("Non loggato", false);

    // anche qui tutto safe
    const greet     = document.getElementById("greet");
    const sub       = document.getElementById("greet_sub");
    const sideUser  = document.getElementById("sideUser");
    const logoutBtn = document.getElementById("btn_logout");

    setText(greet, "Supervisore");
    setText(sub, "Accedi per configurare e gestire utenti (se abilitato).");
    setText(sideUser, "Non autenticato");
    setDisplay(logoutBtn, "none");
    try{ showLoginUI(true); }catch(_){}


    try{ window.__idleStop?.(); }catch(_){}
    try{ window.__idleSet?.(0); }catch(_){}
    try{ window.__idleHide?.(); }catch(_){}
    try{ hideIdleBanner(); }catch(_){}
    setDisplay(document.getElementById("nav_cfg"), "none");
	    setDisplay(document.getElementById("nav_machines"), "none");
    setDisplay(document.getElementById("nav_users"), "none");
    setDisplay(document.getElementById("nav_log"), "none");
    setDisplay(document.getElementById("nav_prevmanage"), "none");
	    setDisplay(document.getElementById("nav_shifts"), "none");
    try{ showSection("home"); }catch(_){}
  }
}

async function login(){
  const username = document.getElementById("user").value.trim();
  const password = document.getElementById("pass").value;

  // Se la finestra è stata aperta per un reset preventiva, usa le credenziali
  // SOLO per eseguire il reset (no /api/login, no token, no log LOGIN).
  if(loginPurpose === "prev_reset"){
    const alarmId = pendingPrevResetAlarmId;
    if(!alarmId){
      alert("Nessun allarme selezionato");
      closeLoginModal();
      return;
    }

    try{
      const r = await fetch(`/api/preventive/${encodeURIComponent(alarmId)}/reset_with_creds`,{
        method:"POST",
        headers:{"Content-Type":"application/json"},
        body:JSON.stringify({username, password})
      });
      const out = await r.json().catch(()=>({}));
      if(!r.ok){
        alert(out.detail || "Credenziali non valide o reset fallito");
        return;
      }

      // successo
      document.getElementById("pass").value = "";
      pendingPrevResetAlarmId = null;
      closeLoginModal();

      // refresh immediato tabella allarmi
      try{
        const r2 = await fetch("/api/preventive/active");
        const d2 = await r2.json();
        updatePreventiveAlarms(d2.items || []);
      }catch(e){}

      return;
    }catch(e){
      alert(e?.message || String(e));
      return;
    }
  }

  const res = await fetch("/api/login",{
    method:"POST",
    headers:{"Content-Type":"application/json"},
    body:JSON.stringify({username,password})
  });
  const data = await res.json();
  if(res.ok){
    setToken(data.access_token);
    document.getElementById("pass").value = "";
    // chiudi eventuale modal/collapse
    closeLoginModal();
    document.getElementById("login_card").classList.remove("open");
    await refreshMe();
    forceLiveUiRefresh(); // ✅ refresh immediato UI write

    // Nota: il reset preventiva NON passa più da /api/login.
  } else {
    alert(data.detail || "Login failed");
  }
}

/* ============================================================
   WRITE (Soluzione 1 - GET cache-bust)
   ============================================================ */
async function writeVar(plc_id, name, value){
  const qs = new URLSearchParams({
    plc_id,
    name,
    value: String(value ?? ""),
    ts: String(Date.now())
  });
  const r = await fetch("/api/write?" + qs.toString(), { headers: {...authHeaders()} });
  const out = await r.json();
  if(!r.ok) throw new Error(out.detail || "Write failed");
  return out;
}


/* ============================================================
   REALTIME TABLE REFRESH (WS events, debounced, low-load)
   ============================================================ */
(function(){
  const pending = new Map();
  const dirty = new Set();

  function activeSectionId(){
    return document.querySelector(".section.active")?.id || "";
  }
  function isPageVisible(){
    return !document.hidden;
  }

  function schedule(key, fn, delayMs){
    if(!isPageVisible()){
      dirty.add(key);
      return;
    }
    const sec = activeSectionId();
    const needsActive = { users:"sec_users", config:"sec_cfg", logs:"sec_log", prevmanage:"sec_prevmanage" };
    const required = needsActive[key];
    if(required && sec !== required){
      dirty.add(key);
      return;
    }
    if(pending.has(key)) clearTimeout(pending.get(key));
    pending.set(key, setTimeout(async ()=>{
      pending.delete(key);
      try{ await fn(); }catch(e){}
    }, delayMs));
  }

  async function refreshDirty(){
    if(!isPageVisible()) return;
    const sec = activeSectionId();

    const run = async (key, requiredSec, fn) => {
      if(!dirty.has(key)) return;
      if(requiredSec && sec !== requiredSec) return;
      dirty.delete(key);
      try{ await fn(); }catch(e){}
    };

    if(typeof loadUsers === "function")      await run("users", "sec_users", ()=>loadUsers(false));
    if(typeof loadConfig === "function")     await run("config", "sec_cfg", ()=>loadConfig());
    if(typeof loadLogs === "function")       await run("logs", "sec_log", ()=>loadLogs(false));
    if(typeof loadPrevManage === "function") await run("prevmanage", "sec_prevmanage", ()=>loadPrevManage(false));
  }

  document.addEventListener("visibilitychange", ()=>{
    if(!document.hidden) refreshDirty();
  });

  try{
    const obs = new MutationObserver(()=>{ refreshDirty(); });
    obs.observe(document.body, { subtree:true, attributes:true, attributeFilter:["class"] });
  }catch(e){}

  window.__rtHandleEvent = function(ev){
    const e = String(ev||"");
    if(e === "users_changed"){
      if(typeof loadUsers === "function") schedule("users", ()=>loadUsers(false), 400);
      return;
    }
    if(e === "config_changed"){
      if(typeof loadConfig === "function") schedule("config", ()=>loadConfig(), 400);
      return;
    }
    if(e === "auditlog_changed"){
      if(typeof loadLogs === "function") schedule("logs", ()=>loadLogs(false), 700);
      return;
    }
    if(e === "prevmanage_changed"){
      if(typeof loadPrevManage === "function") schedule("prevmanage", ()=>loadPrevManage(false), 600);
      return;
    }
  };
})();


/* Export helpers for other modules */
try{
  // In this project the function name is authHeaders()
  window.authHeaders = authHeaders;
  // Backward compat
  window.authHeader  = authHeaders;
}catch(e){}
