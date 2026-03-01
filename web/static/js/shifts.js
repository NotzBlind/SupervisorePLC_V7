
/* ============================================================
   SHIFTS UI (superadmin edit)
   ============================================================ */
let __shifts = [];
let __shiftEditingId = null;

async function safeJson(res){
  const ct = (res.headers.get('content-type')||'').toLowerCase();
  if(ct.includes('application/json')) return await res.json();
  const txt = await res.text();
  return { detail: txt };
}


function getAuthH(){
  if(window.authHeaders) return window.authHeaders();
  if(window.authHeader) return window.authHeader();
  if(typeof authHeaders === "function") return authHeaders();
  if(typeof authHeader === "function") return authHeader();
  return {};
}


function daysMaskToLabels(mask){
  const names = ["Lun","Mar","Mer","Gio","Ven","Sab","Dom"];
  const out = [];
  for(let i=0;i<7;i++){
    if(mask & (1<<i)) out.push(names[i]);
  }
  return out.join(" ");
}

function buildDaysSelector(){
  const wrap = document.getElementById("sh_days");
  if(!wrap) return;
  wrap.innerHTML = "";
  const names = ["Lun","Mar","Mer","Gio","Ven","Sab","Dom"];
  for(let i=0;i<7;i++){
    const lab = document.createElement("label");
    lab.style.display="inline-flex";
    lab.style.alignItems="center";
    lab.style.gap="8px";
    lab.style.margin="0 12px 8px 0";
    lab.style.cursor="pointer";
    const cb = document.createElement("input");
    cb.type="checkbox";
    cb.id="sh_d_"+i;
    cb.style.width="18px";
    cb.style.height="18px";
    const sp = document.createElement("span");
    sp.textContent = names[i];
    lab.appendChild(cb);
    lab.appendChild(sp);
    wrap.appendChild(lab);
  }
}

function getDaysMaskFromUI(){
  let m = 0;
  for(let i=0;i<7;i++){
    const cb = document.getElementById("sh_d_"+i);
    if(cb && cb.checked) m |= (1<<i);
  }
  return m;
}

function setDaysMaskToUI(mask){
  for(let i=0;i<7;i++){
    const cb = document.getElementById("sh_d_"+i);
    if(cb) cb.checked = !!(mask & (1<<i));
  }
}

function showShiftErr(msg){
  const el = document.getElementById("sh_err");
  if(!el) return;
  if(msg){
    el.style.display="block";
    el.textContent = msg;
  }else{
    el.style.display="none";
    el.textContent = "";
  }
}

async function loadShifts(showToast){
  try{
    const res = await fetch("/api/shifts", { headers: getAuthH() });
    const data = await safeJson(res);
    if(!res.ok) throw new Error(data.detail || "Errore caricamento turni");
    __shifts = data.shifts || [];
    renderShiftsTable();
    if(showToast) flashOk("Turni aggiornati");
  }catch(e){
    console.error(e);
    if(showToast) flashErr(String(e.message||e));
  }
}

function renderShiftsTable(){
  const tb = document.getElementById("sh_tbl");
  if(!tb) return;
  tb.innerHTML = "";
  for(const sh of __shifts){
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${escapeHtml(sh.name||"")}</td>
      <td>${escapeHtml(sh.start_time||"")}</td>
      <td>${escapeHtml(sh.end_time||"")}</td>
      <td>${escapeHtml(daysMaskToLabels(parseInt(sh.days_mask||0)))}</td>
      <td>
        <button class="iconbtn" data-act="edit">Modifica</button>
        <button class="danger" data-act="del">Elimina</button>
      </td>
    `;
    tr.querySelector('[data-act="edit"]').onclick = ()=>editShift(sh);
    tr.querySelector('[data-act="del"]').onclick = ()=>deleteShift(sh);
    tb.appendChild(tr);
  }
}

function clearShiftForm(){
  __shiftEditingId = null;
  document.getElementById("sh_name").value = "";
  document.getElementById("sh_start").value = "";
  document.getElementById("sh_end").value = "";
  setDaysMaskToUI(0);
  showShiftErr("");
  const btn = document.getElementById("btn_sh_save");
  if(btn) btn.textContent = "Salva";
}

function editShift(sh){
  __shiftEditingId = sh.id;
  document.getElementById("sh_name").value = sh.name || "";
  document.getElementById("sh_start").value = sh.start_time || "";
  document.getElementById("sh_end").value = sh.end_time || "";
  setDaysMaskToUI(parseInt(sh.days_mask||0));
  showShiftErr("");
  const btn = document.getElementById("btn_sh_save");
  if(btn) btn.textContent = "Aggiorna";
}

function validateShiftLocal(body){
  if(!body.name || !body.name.trim()) return "Nome turno obbligatorio";
  if(!/^\d{2}:\d{2}$/.test(body.start_time||"")) return "Inizio non valido (HH:MM)";
  if(!/^\d{2}:\d{2}$/.test(body.end_time||"")) return "Fine non valida (HH:MM)";
  if(body.days_mask === 0) return "Seleziona almeno un giorno";
  if(body.start_time === body.end_time) return "Inizio e fine non possono essere uguali";
  return "";
}

async function saveShift(){
  showShiftErr("");
  const body = {
    name: (document.getElementById("sh_name").value || "").trim(),
    start_time: document.getElementById("sh_start").value,
    end_time: document.getElementById("sh_end").value,
    days_mask: getDaysMaskFromUI()
  };
  const msg = validateShiftLocal(body);
  if(msg){ showShiftErr(msg); return; }

  try{
    const isEdit = (__shiftEditingId !== null && __shiftEditingId !== undefined);
    const url = isEdit ? `/api/shifts/${__shiftEditingId}` : `/api/shifts`;
    const method = isEdit ? "PUT" : "POST";
    const res = await fetch(url, {
      method,
      headers: { "Content-Type":"application/json", ...getAuthH() },
      body: JSON.stringify(body)
    });
    const data = await safeJson(res);
    if(!res.ok) throw new Error(data.detail || "Errore salvataggio turno");
    await loadShifts(false);
    clearShiftForm();
    flashOk(isEdit ? "Turno aggiornato" : "Turno creato");
  }catch(e){
    console.error(e);
    showShiftErr(String(e.message||e));
  }
}

async function deleteShift(sh){
  if(!confirm(`Eliminare il turno '${sh.name}'?`)) return;
  try{
    const res = await fetch(`/api/shifts/${sh.id}`, {
      method:"DELETE",
      headers: getAuthH()
    });
    const data = await safeJson(res);
    if(!res.ok) throw new Error(data.detail || "Errore eliminazione turno");
    await loadShifts(false);
    flashOk("Turno eliminato");
  }catch(e){
    console.error(e);
    flashErr(String(e.message||e));
  }
}

function initShiftsUI(){
  buildDaysSelector();
  const btnSave = document.getElementById("btn_sh_save");
  const btnClear = document.getElementById("btn_sh_clear");
  if(btnSave) btnSave.onclick = saveShift;
  if(btnClear) btnClear.onclick = clearShiftForm;
}
