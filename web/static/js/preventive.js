function normRole(role){ return String(role||"").toLowerCase().replace(/[^a-z]/g,""); }

/* ============================================================
   PREVENTIVE ALARMS UI
   ============================================================ */
function canResetPreventiveAlarms(){
  if(!me || !me.username) return false;
  return (["admin","superadmin","operator","maintenance"].includes(normRole(me.role)));
}

function openLoginModal(purpose=null){
  loginPurpose = purpose;
  const card = document.getElementById("login_card");
  const bd = document.getElementById("modal_backdrop");
  const closeBtn = document.getElementById("btn_login_close");
  const hint = document.getElementById("login_hint");

  // UX: quando serve per un'azione critica, mostra messaggio e pre-compila username
  if(hint){
    hint.textContent = (purpose === "prev_reset")
      ? "Conferma le credenziali per resettare l'allarme (richiesto anche se sei già loggato)."
      : "";
  }
  if(purpose === "prev_reset"){
    const u = document.getElementById("user");
    if(u && me && me.username){ u.value = me.username; }
    const p = document.getElementById("pass");
    if(p) p.value = "";
  }

  if(bd) bd.classList.add("open");
  if(card){
    card.classList.add("open");
    card.classList.add("modal");
  }
  if(closeBtn) closeBtn.style.display = "inline-block";
  // focus input
  setTimeout(()=>{ (purpose === "prev_reset" ? document.getElementById("pass") : document.getElementById("user"))?.focus(); }, 0);
}

function closeLoginModal(){
  const card = document.getElementById("login_card");
  const bd = document.getElementById("modal_backdrop");
  const closeBtn = document.getElementById("btn_login_close");
  const hint = document.getElementById("login_hint");
  if(bd) bd.classList.remove("open");
  if(card){
    card.classList.remove("modal");
    // chiudi sempre (anche in home)
    card.classList.remove("open");
  }
  if(closeBtn) closeBtn.style.display = "none";
  if(hint) hint.textContent = "";
  if(loginPurpose === "prev_reset"){
    // se l'utente chiude la finestra senza confermare, annulla l'azione pending
    pendingPrevResetAlarmId = null;
  }
  loginPurpose = null;
}

// compat: vecchio nome
function openLoginCard(){
  openLoginModal();
}

async function resetPreventiveAlarm(alarmId){
  // UX richiesta: per il reset chiedi SEMPRE le credenziali (anche se già loggato)
  pendingPrevResetAlarmId = alarmId;
  openLoginModal("prev_reset");
}

function updatePreventiveAlarms(items){
  const tbody = document.getElementById("prev_alarm_tbody");
  const badge = document.getElementById("prev_alarm_badge");
  if(!tbody) return;

  const n = (items||[]).length;
  if(badge) badge.textContent = n ? String(n) : "0";

  tbody.innerHTML = "";
  if(!n){
    const tr = document.createElement("tr");
    tr.innerHTML = `<td colspan="6" class="small">Nessun allarme attivo.</td>`;
    tbody.appendChild(tr);
    return;
  }

  for(const it of items){
    const tr = document.createElement("tr");
    const tag = (it.tag || "").toLowerCase();
    const tagPill = tag === "production" ? `<span class="pill ok">Produzione</span>` : `<span class="pill">Manutenzione</span>`;
    const when = it.first_ts || "";
    const id = it.alarm_id || it.id || "";

    tr.innerHTML = `
      <td>${escapeHtml(when)}</td>
      <td>${tagPill}</td>
      <td class="mono">${escapeHtml(id)}</td>
      <td>${escapeHtml(it.text || "")}</td>
      <td class="mono">${escapeHtml((it.plc_id||""))}.${escapeHtml((it.source_var||""))} = ${escapeHtml(String(it.current_value ?? ""))} / ${escapeHtml(String(it.trigger_value ?? ""))}</td>
      <td></td>
    `;

    const tdBtn = tr.lastElementChild;
    const btn = document.createElement("button");
    btn.textContent = "Reset";
    btn.className = "primary";
    btn.title = "Richiede conferma credenziali (operator/maintenance/admin/superadmin)";
    btn.onclick = ()=>resetPreventiveAlarm(id);
    tdBtn.appendChild(btn);

    tbody.appendChild(tr);
  }
}

function connectWS(){
  const proto = (location.protocol==="https:") ? "wss://" : "ws://";
  const ws=new WebSocket(proto+location.host+"/ws/live");
  ws.onmessage=(e)=>{
    const msg = JSON.parse(e.data);
    if(msg && msg.type === "event"){
      try{ window.__rtHandleEvent?.(msg.event); }catch(err){}
      return;
    }
    const snap = msg;
    if(!snapshot){
      try{ buildLiveOnce(snap); }catch(e){}
      try{ buildHomeMachinesOnce?.(snap); }catch(e){}
    }
    try{ updateLive(snap); }catch(e){}
    try{ updateHomeMachines?.(snap); }catch(e){}
  };
  ws.onclose=()=>setTimeout(connectWS, 1000);
}

/* ============================================================
   PREVENTIVE MANAGEMENT (CRUD)
   ============================================================ */
let pmMeta = null;   // /api/plcs/meta
let pmStore = null;  // /api/preventive/config
let pmEditingId = null;

function pmStatus(msg, ok=true){
  const el = document.getElementById("pm_status");
  el.textContent = msg;
  el.style.color = ok ? "var(--ok)" : "var(--ko)";
}

function _pmPlcIds(){
  return (pmMeta?.plcs || []).map(p=>p.id);
}

function _pmGetPlcMeta(plcId){
  return (pmMeta?.plcs || []).find(p=>p.id===plcId) || null;
}

function _pmGetStoreEntry(plcId){
  return (pmStore?.plcs || {})[plcId] || {alarm_output:{var:"",on_value:1,off_value:0}, alarms:[]};
}

function _pmWritableVars(plcId){
  const m = _pmGetPlcMeta(plcId);
  const out = [];
  (m?.dm_fields || []).forEach(f=>{
    const acc = String(f.access||"");
    if(acc.includes("W")) out.push(f.name);
  });
  return out;
}

function _pmReadableVars(plcId){
  const m = _pmGetPlcMeta(plcId);
  const out = [];
  (m?.dm_fields || []).forEach(f=>{
    const acc = String(f.access||"");
    if(!acc.includes("R") && !acc.includes("W")) return;
    const dt = String(f.data_type || "").toLowerCase();
if(dt.includes("bool")) return; // escludi bool/boolean
    // mostriamo tutte (tranne bool)
    out.push(f.name);
  });
  return out;
}

function renderPrevManage(){
  const plcSel = document.getElementById("pm_plc");
  const plcId = plcSel.value;
  const entry = _pmGetStoreEntry(plcId);

  // output vars
  const outSel = document.getElementById("pm_output_var");
  const writable = _pmWritableVars(plcId);
  outSel.innerHTML = "";
  const opt0 = document.createElement("option");
  opt0.value = "";
  opt0.textContent = "(nessuna)";
  outSel.appendChild(opt0);
  writable.forEach(v=>{
    const o = document.createElement("option");
    o.value = v;
    o.textContent = v;
    outSel.appendChild(o);
  });

  outSel.value = String(entry?.alarm_output?.var || "");
  document.getElementById("pm_output_on").value = String(entry?.alarm_output?.on_value ?? 1);
  document.getElementById("pm_output_off").value = String(entry?.alarm_output?.off_value ?? 0);

  // source vars
  const srcSel = document.getElementById("pm_source");
  srcSel.innerHTML = "";
  _pmReadableVars(plcId).forEach(v=>{
    const o = document.createElement("option");
    o.value = v;
    o.textContent = v;
    srcSel.appendChild(o);
  });

  // table
  const tb = document.getElementById("pm_tbody");
  tb.innerHTML = "";
  (entry.alarms || []).forEach(a=>{
    const tr = document.createElement("tr");
    const tdId = document.createElement("td"); tdId.textContent = a.id || "";
    const tdSv = document.createElement("td"); tdSv.textContent = a.source_var || "";
    const tdTv = document.createElement("td"); tdTv.textContent = String(a.trigger_value ?? "");
    const tdTg = document.createElement("td"); tdTg.textContent = a.tag || "";
    const tdTx = document.createElement("td"); tdTx.textContent = a.text || "";
    const tdEn = document.createElement("td"); tdEn.textContent = a.enabled ? "Si" : "No";

    const tdAx = document.createElement("td");
    const btnE = document.createElement("button");
    btnE.textContent = "Modifica";
    btnE.onclick = ()=>pmOpenForm(a);

    const btnD = document.createElement("button");
    btnD.textContent = "Elimina";
    btnD.onclick = ()=>pmDeleteAlarm(plcId, a.id);

    tdAx.appendChild(btnE);
    tdAx.appendChild(document.createTextNode(" "));
    tdAx.appendChild(btnD);

    tr.appendChild(tdId);
    tr.appendChild(tdSv);
    tr.appendChild(tdTv);
    tr.appendChild(tdTg);
    tr.appendChild(tdTx);
    tr.appendChild(tdEn);
    tr.appendChild(tdAx);
    tb.appendChild(tr);
  });
}

async function loadPrevManage(reset=false){
  try{
    if(reset || !pmMeta){
      const r1 = await fetch("/api/plcs/meta", { headers: {...authHeaders()} });
      const j1 = await r1.json();
      if(!r1.ok) throw new Error(j1.detail || "Errore meta PLC");
      pmMeta = j1;
    }

    const r2 = await fetch("/api/preventive/config", { headers: {...authHeaders()} });
    const j2 = await r2.json();
    if(!r2.ok) throw new Error(j2.detail || "Errore config preventiva");
    pmStore = j2;

    const plcSel = document.getElementById("pm_plc");
    const cur = plcSel.value;
    plcSel.innerHTML = "";
    _pmPlcIds().forEach(id=>{
      const o = document.createElement("option");
      o.value = id;
      o.textContent = id;
      plcSel.appendChild(o);
    });
    if(cur && _pmPlcIds().includes(cur)) plcSel.value = cur;

    renderPrevManage();
    pmStatus("Configurazione caricata", true);
  }catch(e){
    pmStatus("Errore: " + (e.message || e), false);
  }
}

function pmOpenForm(alarm=null){
  const form = document.getElementById("pm_form");
  form.style.display = "block";
  form.open = true;

  pmEditingId = alarm?.id || null;
  document.getElementById("pm_form_hint").textContent = pmEditingId ? ("Modifica: " + pmEditingId) : "Nuovo";

  document.getElementById("pm_id").value = alarm?.id || "";
  document.getElementById("pm_id").disabled = !!pmEditingId;
  document.getElementById("pm_source").value = alarm?.source_var || (document.getElementById("pm_source").value || "");
  document.getElementById("pm_trigger").value = String(alarm?.trigger_value ?? "");
  document.getElementById("pm_tag").value = alarm?.tag || "maintenance";
  document.getElementById("pm_text").value = alarm?.text || "";
  document.getElementById("pm_enabled").value = alarm?.enabled ? "1" : "0";
  const rs = document.getElementById("pm_reset_source");
  if(rs) rs.checked = !!(alarm?.reset_source_on_ack);
}

function pmCloseForm(){
  const form = document.getElementById("pm_form");
  form.open = false;
  form.style.display = "none";
  pmEditingId = null;
}

async function pmSaveOutput(){
  try{
    const plcId = document.getElementById("pm_plc").value;
    const varName = document.getElementById("pm_output_var").value;
    const on_value = Number(document.getElementById("pm_output_on").value);
    const off_value = Number(document.getElementById("pm_output_off").value);

    const res = await fetch(`/api/preventive/config/${encodeURIComponent(plcId)}/output`,{
      method:"POST",
      headers:{"Content-Type":"application/json", ...authHeaders()},
      body: JSON.stringify({var: varName, on_value, off_value})
    });
    const out = await res.json();
    if(!res.ok) throw new Error(out.detail || "Errore salvataggio uscita");

    pmStatus("Uscita salvata", true);
    await loadPrevManage(false);
  }catch(e){
    pmStatus("Errore: " + (e.message || e), false);
  }
}

async function pmSaveAlarm(){
  try{
    const plcId = document.getElementById("pm_plc").value;
    const id = document.getElementById("pm_id").value.trim();
    const source_var = document.getElementById("pm_source").value;
    const trigger_value = Number(document.getElementById("pm_trigger").value);
    const tag = document.getElementById("pm_tag").value;
    const text = document.getElementById("pm_text").value.trim();
    const enabled = document.getElementById("pm_enabled").value === "1";
    const reset_source_on_ack = !!document.getElementById("pm_reset_source")?.checked;

    if(!id) throw new Error("ID obbligatorio");
    if(!source_var) throw new Error("Variabile obbligatoria");
    if(!Number.isFinite(trigger_value)) throw new Error("Trigger non valido");
    if(!text) throw new Error("Testo obbligatorio");

    const res = await fetch(`/api/preventive/config/${encodeURIComponent(plcId)}/alarms`,{
      method:"POST",
      headers:{"Content-Type":"application/json", ...authHeaders()},
      body: JSON.stringify({id, source_var, trigger_value, tag, text, enabled, reset_source_on_ack})
    });
    const out = await res.json();
    if(!res.ok) throw new Error(out.detail || "Errore salvataggio allarme");

    pmStatus("Allarme salvato", true);
    pmCloseForm();
    await loadPrevManage(false);
  }catch(e){
    pmStatus("Errore: " + (e.message || e), false);
  }
}

async function pmDeleteAlarm(plcId, alarmId){
  try{
    if(!confirm(`Eliminare ${alarmId}?`)) return;

    const res = await fetch(`/api/preventive/config/${encodeURIComponent(plcId)}/alarms/${encodeURIComponent(alarmId)}`,{
      method:"DELETE",
      headers:{...authHeaders()},
    });
    const out = await res.json().catch(()=>({}));
    if(!res.ok) throw new Error(out.detail || "Errore eliminazione");

    pmStatus("Allarme eliminato", true);
    await loadPrevManage(false);
  }catch(e){
    pmStatus("Errore: " + (e.message || e), false);
  }
}

function initPrevManageUI(){
  const plcSel = document.getElementById("pm_plc");
  plcSel.onchange = ()=>renderPrevManage();

  document.getElementById("btn_pm_reload").onclick = ()=>loadPrevManage(true);
  document.getElementById("btn_pm_save_output").onclick = pmSaveOutput;
  document.getElementById("btn_pm_new").onclick = ()=>pmOpenForm(null);
  document.getElementById("btn_pm_save_alarm").onclick = pmSaveAlarm;
  document.getElementById("btn_pm_cancel").onclick = pmCloseForm;
}
