/* ============================================================
   MACHINES CONFIG (Admin)
   ============================================================ */

let machinesObj = [];
let machinesPlcs = [];

function machinesStatus(msg, ok=true){
  const el = document.getElementById("machines_status");
  if(!el) return;
  el.textContent = msg || "";
  el.style.color = ok ? "var(--ok)" : "var(--ko)";
}

function _norm(s){ return String(s||"").trim(); }

function _computeUsedPlc(){
  const used = new Map(); // plc_id -> "M/S"
  for(const m of (machinesObj||[])){
    for(const st of (m.stations||[])){
      const pid = _norm(st.plc_id);
      if(pid) used.set(pid, `${_norm(m.id)}/${_norm(st.id)}`);
    }
  }
  return used;
}

function _plcOptionsHTML(currentPlcId){
  const used = _computeUsedPlc();
  const cur = _norm(currentPlcId);
  const opts = [];
  opts.push(`<option value="">-- seleziona PLC --</option>`);
  for(const p of (machinesPlcs||[])){
    const pid = _norm(p.id);
    const taken = used.has(pid) && pid !== cur;
    const label = taken ? `${pid} (già usato: ${used.get(pid)})` : pid;
    opts.push(`<option value="${escapeHtml(pid)}" ${pid===cur?"selected":""} ${taken?"disabled":""}>${escapeHtml(label)}</option>`);
  }
  return opts.join("");
}

function renderMachines(){
  const host = document.getElementById("machines_list");
  if(!host) return;

  if(!machinesObj || !machinesObj.length){
    host.innerHTML = `<div class="small">Nessuna macchina configurata.</div>`;
    return;
  }

  host.innerHTML = machinesObj.map((m, mi)=>{
    const mid = escapeHtml(_norm(m.id));
    const mname = escapeHtml(_norm(m.name||""));

    const stations = (m.stations||[]).map((s, si)=>{
      return `
        <tr>
          <td style="width:170px;"><input data-mi="${mi}" data-si="${si}" data-k="id" value="${escapeHtml(_norm(s.id))}" placeholder="Es: S1"/></td>
          <td style="width:240px;"><input data-mi="${mi}" data-si="${si}" data-k="name" value="${escapeHtml(_norm(s.name||""))}" placeholder="Nome stazione"/></td>
          <td style="width:260px;">
            <select data-mi="${mi}" data-si="${si}" data-k="plc_id">${_plcOptionsHTML(s.plc_id)}</select>
          </td>
          <td style="width:140px;">
            <button data-act="vars_station" data-mi="${mi}" data-si="${si}">Variabili</button>
          </td>
          <td style="width:120px; text-align:right;">
            <button data-act="rm_station" data-mi="${mi}" data-si="${si}">Rimuovi</button>
          </td>
        </tr>
      `;
    }).join("");

    return `
      <div class="card" style="margin-top:12px;">
        <div style="display:flex; gap:10px; align-items:center; flex-wrap:wrap; justify-content:space-between;">
          <div>
            <div style="display:flex; gap:10px; align-items:end; flex-wrap:wrap;">
              <div style="min-width:220px;">
                <label>ID macchina</label>
                <input data-mi="${mi}" data-k="id" value="${mid}"/>
              </div>
              <div style="min-width:300px;">
                <label>Nome</label>
                <input data-mi="${mi}" data-k="name" value="${mname}"/>
              </div>
            </div>
          </div>
          <div style="display:flex; gap:8px; align-items:center;">
            <button class="primary" data-act="add_station" data-mi="${mi}">Aggiungi stazione</button>
            <button data-act="rm_machine" data-mi="${mi}">Rimuovi macchina</button>
          </div>
        </div>

        <div class="sep"></div>
        <div class="table-wrap">
          <table style="min-width:980px;">
            <thead>
              <tr>
                <th>ID stazione</th>
                <th>Nome</th>
                <th>PLC associato</th>
                <th>Variabili</th>
                <th></th>
              </tr>
            </thead>
            <tbody>${stations || `<tr><td colspan="5" class="small">Nessuna stazione</td></tr>`}</tbody>
          </table>
        </div>
      </div>
    `;
  }).join("");

  // input binding
  host.querySelectorAll("input[data-mi][data-k]").forEach(el=>{
    el.oninput = ()=>{
      const mi = Number(el.dataset.mi);
      const k = el.dataset.k;
      machinesObj[mi][k] = el.value;
    };
  });
  host.querySelectorAll("input[data-mi][data-si][data-k]").forEach(el=>{
    el.oninput = ()=>{
      const mi = Number(el.dataset.mi);
      const si = Number(el.dataset.si);
      const k = el.dataset.k;
      machinesObj[mi].stations[si][k] = el.value;
    };
  });
  host.querySelectorAll("select[data-mi][data-si][data-k]").forEach(el=>{
    el.onchange = ()=>{
      const mi = Number(el.dataset.mi);
      const si = Number(el.dataset.si);
      machinesObj[mi].stations[si].plc_id = el.value;
      // rerender per aggiornare disabled PLC
      renderMachines();
    };
  });

  // action buttons
  host.querySelectorAll("button[data-act]").forEach(btn=>{
    btn.onclick = ()=>{
      const act = btn.dataset.act;
      const mi = Number(btn.dataset.mi);
      const si = btn.dataset.si!==undefined ? Number(btn.dataset.si) : null;
      if(act === "rm_machine"){
        machinesObj.splice(mi, 1);
        renderMachines();
        return;
      }
      if(act === "add_station"){
        machinesObj[mi].stations = machinesObj[mi].stations || [];
        machinesObj[mi].stations.push({
          id:"S"+(machinesObj[mi].stations.length+1),
          name:"",
          plc_id:"",
          good_var:"", scrap_var:"", toric_var:"",
          planned_time_var:"", run_time_var:"", down_time_var:"", ideal_cycle_var:"", total_count_var:"",
          planned_time_scale:1, run_time_scale:1, down_time_scale:1, ideal_cycle_scale:1,
        });
        renderMachines();
        return;
      }

      if(act === "vars_station"){
        openStationVars(mi, si);
        return;
      }
      if(act === "rm_station"){
        machinesObj[mi].stations.splice(si, 1);
        renderMachines();
        return;
      }
    };
  });
}


/* ============================================================
   Station variable mapping modal
   ============================================================ */

let __varsMi = null;
let __varsSi = null;

function _getPlcById(plcId){
  const pid = _norm(plcId);
  return (machinesPlcs||[]).find(p=>_norm(p.id)===pid) || null;
}

function _fieldOptions(plcObj, current){
  const cur = _norm(current);
  const out = [];
  out.push(`<option value="">(vuoto)</option>`);
  const fields = (plcObj && plcObj.dm_fields) ? plcObj.dm_fields : [];
  for(const f of fields){
    const n = _norm(f.name);
    if(!n) continue;
    out.push(`<option value="${escapeHtml(n)}" ${n===cur?"selected":""}>${escapeHtml(n)}</option>`);
  }
  return out.join("");
}

function closeVarsModal(){
  document.getElementById("vars_backdrop")?.classList.remove("open");
  document.getElementById("vars_modal")?.classList.remove("open");
  __varsMi = null; __varsSi = null;
}

function openStationVars(mi, si){
  const m = machinesObj?.[mi];
  const st = m?.stations?.[si];
  if(!m || !st) return;

  if(!_norm(st.plc_id)){
    window.flashErr?.("Seleziona prima un PLC per la stazione");
    return;
  }

  const plcObj = _getPlcById(st.plc_id);
  if(!plcObj){
    window.flashErr?.("PLC non trovato in configurazione");
    return;
  }

  __varsMi = mi; __varsSi = si;

  const title = `${_norm(m.id)}/${_norm(st.id)} — ${_norm(st.name||"")}`.trim();
  const elTitle = document.getElementById("vars_title");
  if(elTitle) elTitle.textContent = `Variabili stazione: ${title}`;

  const goodSel = document.getElementById("vars_good");
  const scrapSel = document.getElementById("vars_scrap");
  const toricSel = document.getElementById("vars_toric");

  const plannedSel = document.getElementById("vars_planned");
  const runSel = document.getElementById("vars_run");
  const downSel = document.getElementById("vars_down");
  const idealSel = document.getElementById("vars_ideal");
  const totalSel = document.getElementById("vars_total");

  if(goodSel)  goodSel.innerHTML  = _fieldOptions(plcObj, st.good_var);
  if(scrapSel) scrapSel.innerHTML = _fieldOptions(plcObj, st.scrap_var);
  if(toricSel) toricSel.innerHTML = _fieldOptions(plcObj, st.toric_var);

  if(plannedSel) plannedSel.innerHTML = _fieldOptions(plcObj, st.planned_time_var);
  if(runSel)     runSel.innerHTML     = _fieldOptions(plcObj, st.run_time_var);
  if(downSel)    downSel.innerHTML    = _fieldOptions(plcObj, st.down_time_var);
  if(idealSel)   idealSel.innerHTML   = _fieldOptions(plcObj, st.ideal_cycle_var);
  if(totalSel)   totalSel.innerHTML   = _fieldOptions(plcObj, st.total_count_var);

  // scales
  const ps = document.getElementById("vars_planned_scale");
  const rs = document.getElementById("vars_run_scale");
  const ds = document.getElementById("vars_down_scale");
  const is = document.getElementById("vars_ideal_scale");
  if(ps) ps.value = String(st.planned_time_scale ?? 1);
  if(rs) rs.value = String(st.run_time_scale ?? 1);
  if(ds) ds.value = String(st.down_time_scale ?? 1);
  if(is) is.value = String(st.ideal_cycle_scale ?? 1);

  document.getElementById("vars_backdrop")?.classList.add("open");
  document.getElementById("vars_modal")?.classList.add("open");
}

function initVarsModal(){
  const b = document.getElementById("vars_backdrop");
  if(b) b.onclick = closeVarsModal;

  document.getElementById("btn_vars_close")?.addEventListener("click", closeVarsModal);

  document.getElementById("btn_vars_save")?.addEventListener("click", ()=>{
    if(__varsMi===null || __varsSi===null) return;
    const st = machinesObj[__varsMi]?.stations?.[__varsSi];
    if(!st) return;

    st.good_var  = document.getElementById("vars_good")?.value || "";
    st.scrap_var = document.getElementById("vars_scrap")?.value || "";
    st.toric_var = document.getElementById("vars_toric")?.value || "";

    st.planned_time_var = document.getElementById("vars_planned")?.value || "";
    st.run_time_var     = document.getElementById("vars_run")?.value || "";
    st.down_time_var    = document.getElementById("vars_down")?.value || "";
    st.ideal_cycle_var  = document.getElementById("vars_ideal")?.value || "";
    st.total_count_var  = document.getElementById("vars_total")?.value || "";

    function _num(id){
      const v = Number(document.getElementById(id)?.value);
      return (isFinite(v) && v>0) ? v : 1;
    }
    st.planned_time_scale = _num("vars_planned_scale");
    st.run_time_scale     = _num("vars_run_scale");
    st.down_time_scale    = _num("vars_down_scale");
    st.ideal_cycle_scale  = _num("vars_ideal_scale");

    closeVarsModal();
    machinesStatus("Variabili stazione aggiornate (salva per applicare)", true);
  });
}

async function loadMachines(showToast=false){
  try{
    // prendi config (serve anche lista PLC)
    const res = await fetch("/api/config", { headers: { ...authHeaders() } });
    const data = await res.json();
    if(!res.ok) throw new Error(data.detail || "Errore lettura config");

    machinesPlcs = data.plcs || [];
    machinesObj = data.machines || [];

    renderMachines();
    machinesStatus("Configurazione macchine caricata", true);
    if(showToast) window.flashOk?.("Configurazione macchine caricata");
  }catch(e){
    machinesStatus("Errore: " + (e.message || e), false);
    if(showToast) window.flashErr?.(e.message || e);
  }
}

async function saveMachines(){
  try{
    // piccola normalizzazione (trim)
    const out = (machinesObj||[]).map(m=>({
      id: _norm(m.id),
      name: _norm(m.name||""),
      stations: (m.stations||[]).map(s=>({
        id: _norm(s.id),
        name: _norm(s.name||""),
        plc_id: _norm(s.plc_id),
        good_var: _norm(s.good_var||""),
        scrap_var: _norm(s.scrap_var||""),
        toric_var: _norm(s.toric_var||""),

        planned_time_var: _norm(s.planned_time_var||""),
        run_time_var: _norm(s.run_time_var||""),
        down_time_var: _norm(s.down_time_var||""),
        ideal_cycle_var: _norm(s.ideal_cycle_var||""),
        total_count_var: _norm(s.total_count_var||""),

        planned_time_scale: Number(s.planned_time_scale ?? 1) || 1,
        run_time_scale: Number(s.run_time_scale ?? 1) || 1,
        down_time_scale: Number(s.down_time_scale ?? 1) || 1,
        ideal_cycle_scale: Number(s.ideal_cycle_scale ?? 1) || 1,
      }))
    }));

    const res = await fetch("/api/machines", {
      method: "POST",
      headers: { "Content-Type":"application/json", ...authHeaders() },
      body: JSON.stringify({ machines: out })
    });
    const data = await res.json();
    if(!res.ok) throw new Error(data.detail || "Errore salvataggio");

    machinesStatus("Salvato", true);
    window.flashOk?.("Configurazione macchine salvata");
    await loadMachines(false);
  }catch(e){
    machinesStatus("Errore: " + (e.message || e), false);
    window.flashErr?.(e.message || e);
  }
}

function initMachinesUI(){
  const btnReload = document.getElementById("btn_reload_machines");
  const btnSave   = document.getElementById("btn_save_machines");
  const btnAddM   = document.getElementById("btn_add_machine");

  if(btnReload) btnReload.onclick = ()=>loadMachines(true);
  if(btnSave)   btnSave.onclick   = ()=>saveMachines();

  if(btnAddM){
    btnAddM.onclick = ()=>{
      const id = _norm(document.getElementById("mach_id")?.value);
      const name = _norm(document.getElementById("mach_name")?.value);
      if(!id){
        window.flashErr?.("Inserisci un ID macchina");
        return;
      }
      machinesObj = machinesObj || [];
      machinesObj.push({ id, name, stations: [] });
      if(document.getElementById("mach_id")) document.getElementById("mach_id").value = "";
      if(document.getElementById("mach_name")) document.getElementById("mach_name").value = "";
      renderMachines();
    };
  }
  try{ initVarsModal(); }catch(e){}
}

// export globals for nav/api.js
window.loadMachines = loadMachines;
window.initMachinesUI = initMachinesUI;


/* ============================================================
   HOME - DASHBOARD (Machines / Stations)
   ============================================================ */

let homeViewMode = localStorage.getItem("home_view_mode") || "machine"; // machine | station
let homeTarget = localStorage.getItem("home_target") || "";
let __homeKey = null;

function initHomeMachinesUI(){
  const modeSel = document.getElementById("home_view_mode");
  const targetSel = document.getElementById("home_target_select");
  if(!modeSel || !targetSel) return;

  modeSel.value = homeViewMode;

  modeSel.onchange = ()=>{
    homeViewMode = modeSel.value || "machine";
    localStorage.setItem("home_view_mode", homeViewMode);
    homeTarget = "";
    localStorage.setItem("home_target", homeTarget);
    try{ updateHomeMachines(snapshot); }catch(e){}
  };

  targetSel.onchange = ()=>{
    homeTarget = targetSel.value || "";
    localStorage.setItem("home_target", homeTarget);
    try{ updateHomeMachines(snapshot); }catch(e){}
  };
}

function __homeKeyFromSnap(snap){
  try{
    const machines = (snap && snap.machines) ? snap.machines : {};
    const mids = Object.keys(machines).sort();
    // include stations ids too (for station mode list changes)
    const stationKeys = [];
    for(const mid of mids){
      const sts = machines[mid]?.stations || [];
      for(const st of sts){
        stationKeys.push(`${mid}::${st.id}`);
      }
    }
    stationKeys.sort();
    return `${mids.join("|")}#${stationKeys.join("|")}`;
  }catch(e){ return ""; }
}

function buildHomeMachinesOnce(snap){
  initHomeMachinesUI();
  __homeKey = __homeKeyFromSnap(snap);
  updateHomeMachines(snap);
}

function __setGauge(gaugeId, valueId, val){
  const g = document.getElementById(gaugeId);
  const v = document.getElementById(valueId);
  if(!g || !v) return;

  if(val === null || val === undefined || isNaN(Number(val))){
    g.style.setProperty("--p", 0);
    g.classList.add("is-null");
    v.textContent = "-";
    return;
  }
  g.classList.remove("is-null");
  const p = Math.max(0, Math.min(100, Number(val)));
  g.style.setProperty("--p", p);
  v.textContent = `${p.toFixed(1)}%`;
}

function updateHomeMachines(snap){
  const modeSel = document.getElementById("home_view_mode");
  const targetSel = document.getElementById("home_target_select");
  const summaryEl = document.getElementById("home_summary");

  const kGood = document.getElementById("k_good");
  const kScrap = document.getElementById("k_scrap");
  const kToric = document.getElementById("k_toric");
  const kTotal = document.getElementById("k_total");

  if(!modeSel || !targetSel || !summaryEl || !kGood || !kScrap || !kToric || !kTotal) return;

  const machines = (snap && snap.machines) ? snap.machines : {};
  const mids = Object.keys(machines).sort();

  // rebuild selects if structure changes or mode changes
  const key = __homeKeyFromSnap(snap) + `|${homeViewMode}`;
  if(__homeKey !== key){
    __homeKey = key;
    targetSel.innerHTML = "";

    if(homeViewMode === "machine"){
      if(!mids.length){
        const opt=document.createElement("option");
        opt.value=""; opt.textContent="(nessuna macchina)";
        targetSel.appendChild(opt);
      }else{
        for(const mid of mids){
          const opt=document.createElement("option");
          opt.value = mid;
          opt.textContent = machines[mid]?.name ? `${mid} — ${machines[mid].name}` : mid;
          targetSel.appendChild(opt);
        }
      }
    }else{
      // station mode: flatten
      const all = [];
      for(const mid of mids){
        const m = machines[mid];
        const mname = m?.name || "";
        const sts = m?.stations || [];
        for(const st of sts){
          const sid = st?.id || "";
          if(!sid) continue;
          const sname = st?.name || "";
          all.push({
            key: `${mid}::${sid}`,
            label: `${mid}${mname ? " — "+mname : ""} / ${sid}${sname ? " — "+sname : ""}`
          });
        }
      }
      if(!all.length){
        const opt=document.createElement("option");
        opt.value=""; opt.textContent="(nessuna stazione)";
        targetSel.appendChild(opt);
      }else{
        all.sort((a,b)=>a.label.localeCompare(b.label));
        for(const it of all){
          const opt=document.createElement("option");
          opt.value = it.key;
          opt.textContent = it.label;
          targetSel.appendChild(opt);
        }
      }
    }
  }

  // enforce mode value
  modeSel.value = homeViewMode;

  // choose default target if empty/invalid
  if(homeViewMode === "machine"){
    if(!homeTarget || !machines[homeTarget]){
      homeTarget = mids[0] || "";
      localStorage.setItem("home_target", homeTarget);
    }
  }else{
    const validKeys = Array.from(targetSel.options).map(o=>o.value);
    if(!homeTarget || !validKeys.includes(homeTarget)){
      homeTarget = validKeys[0] || "";
      localStorage.setItem("home_target", homeTarget);
    }
  }
  targetSel.value = homeTarget || "";

  // get data to show
  let title = "-";
  let good = 0, scrap = 0, toric = 0;
  let a = null, p = null, q = null, oee = null;

  if(homeViewMode === "machine"){
    const m = (homeTarget && machines[homeTarget]) ? machines[homeTarget] : null;
    if(!m){
      summaryEl.textContent = "Nessuna macchina configurata. Vai su Configurazione macchine (admin).";
      __setGauge("g_oee","g_oee_v", null);
      __setGauge("g_a","g_a_v", null);
      __setGauge("g_p","g_p_v", null);
      __setGauge("g_q","g_q_v", null);
      kGood.textContent="-"; kScrap.textContent="-"; kToric.textContent="-"; kTotal.textContent="-";
      return;
    }

    title = m?.name ? `${homeTarget} — ${m.name}` : homeTarget;
    const t = m.totals || {};
    good = Number(t.good ?? 0);
    scrap = Number(t.scrap ?? 0);
    toric = Number(t.toric ?? 0);
    // prefer overall OEE (A*P*Q) if available, else sum-stations
    oee = (t.oee_overall !== null && t.oee_overall !== undefined) ? t.oee_overall : t.oee;
    a = (t.availability !== undefined) ? t.availability : null;
    p = (t.performance !== undefined) ? t.performance : null;
    q = (t.quality !== undefined) ? t.quality : null;
  }else{
    // station
    const parts = (homeTarget || "").split("::");
    const mid = parts[0] || "";
    const sid = parts[1] || "";
    const m = (mid && machines[mid]) ? machines[mid] : null;
    const st = m ? (m.stations || []).find(x => (x && x.id) === sid) : null;

    if(!m || !st){
      summaryEl.textContent = "Nessuna stazione configurata. Vai su Configurazione macchine (admin).";
      __setGauge("g_oee","g_oee_v", null);
      __setGauge("g_a","g_a_v", null);
      __setGauge("g_p","g_p_v", null);
      __setGauge("g_q","g_q_v", null);
      kGood.textContent="-"; kScrap.textContent="-"; kToric.textContent="-"; kTotal.textContent="-";
      return;
    }

    const mname = m?.name ? ` — ${m.name}` : "";
    const sname = st?.name ? ` — ${st.name}` : "";
    title = `${mid}${mname} / ${sid}${sname}`;
    good = Number(st.good ?? 0);
    scrap = Number(st.scrap ?? 0);
    toric = Number(st.toric ?? 0);
    oee = st.oee;
    a = st.availability;
    p = st.performance;
    q = st.quality;
  }

  const total = good + scrap + toric;

  summaryEl.textContent = `${title}`;
  kGood.textContent = String(good);
  kScrap.textContent = String(scrap);
  kToric.textContent = String(toric);
  kTotal.textContent = String(total);

  __setGauge("g_oee","g_oee_v", oee);
  __setGauge("g_a","g_a_v", a);
  __setGauge("g_p","g_p_v", p);
  __setGauge("g_q","g_q_v", q);
}
// hook also from initMachinesUI (so Home works even before first WS)
const __oldInitMachinesUI = (typeof initMachinesUI === "function") ? initMachinesUI : null;
initMachinesUI = function(){
  try{ __oldInitMachinesUI?.(); }catch(e){}
  try{ initHomeMachinesUI(); }catch(e){}
};
