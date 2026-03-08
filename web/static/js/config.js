/* ============================================================
   CONFIG / USERS / LOG (il tuo codice invariato sotto)
   ============================================================ */


/* ============================================================
   CONFIG VALIDATION (duplicati/overlap + nomi duplicati)
   ============================================================ */
function clearCfgErrors(){
  document.querySelectorAll(".cell-error").forEach(el=>el.classList.remove("cell-error"));
  const msg = document.getElementById("cfg_errmsg");
  if(msg) msg.textContent = "";
}

function markCfgError(fieldIndex, col){
  const id = `cfg_${col}_${fieldIndex}`;
  const el = document.getElementById(id);
  if(el) el.classList.add("cell-error");
}

function dtWordSpan(dt){
  if(dt === "UINT32" || dt === "INT32" || dt === "REAL") return 2;
  if(dt === "LREAL") return 4;
  return 1;
}

function validatePlcFields(plc){
  const errs = [];
  const fields = plc.dm_fields || [];

  const nameOcc = new Map(); // nameLower -> idx
  const wordOcc = new Map(); // dmWord -> idx
  const boolOcc = new Map(); // area|dm|bit -> idx

  fields.forEach((f, idx)=>{
    const name = (f.name || "").trim();
    const lname = name.toLowerCase();
    const dt = (f.data_type || "UINT16").toUpperCase();

    if(!name){
      errs.push(`${plc.id}: nome vuoto (riga ${idx+1})`);
      markCfgError(idx, "name");
    }else{
      if(nameOcc.has(lname)){
        const other = nameOcc.get(lname);
        errs.push(`${plc.id}: NOME DUPLICATO "${name}" (righe ${other+1} e ${idx+1})`);
        markCfgError(idx, "name");
        markCfgError(other, "name");
      }else{
        nameOcc.set(lname, idx);
      }
    }

    if(f.dm === null || f.dm === undefined || Number.isNaN(Number(f.dm))){
      errs.push(`${plc.id}: DM non valido per "${name || ('riga '+(idx+1))}"`);
      markCfgError(idx, "dm");
      return;
    }

    const dm = Number(f.dm);

    if(dt === "BOOL_BIT"){
      const area = String(f.area || "CIO").toUpperCase();
      const bit = (f.bit === null || f.bit === undefined) ? NaN : Number(f.bit);

      if(!["CIO","WR","HR"].includes(area)){
        errs.push(`${plc.id}: area BOOL non valida per "${name}" (solo CIO/WR/HR)`);
        markCfgError(idx, "area");
      }
      if(!Number.isFinite(bit) || bit < 0 || bit > 15){
        errs.push(`${plc.id}: bit non valido per "${name}" (0..15)`);
        markCfgError(idx, "bit");
      }

      const key = `${area}|${dm}|${bit}`;
      if(boolOcc.has(key)){
        const other = boolOcc.get(key);
        errs.push(`${plc.id}: DUPLICATO BOOL ${area} DM${dm}.${bit} (righe ${other+1} e ${idx+1})`);
        markCfgError(idx, "area"); markCfgError(idx, "dm"); markCfgError(idx, "bit");
        markCfgError(other, "area"); markCfgError(other, "dm"); markCfgError(other, "bit");
      }else{
        boolOcc.set(key, idx);
      }
      return;
    }

    // WORD/NUM overlap su word
    const span = dtWordSpan(dt);
    for(let w = dm; w < dm + span; w++){
      if(wordOcc.has(w)){
        const other = wordOcc.get(w);
        errs.push(`${plc.id}: SOVRAPPOSIZIONE DM${w} (righe ${other+1} e ${idx+1})`);
        markCfgError(idx, "dm");
        markCfgError(other, "dm");
      }else{
        wordOcc.set(w, idx);
      }
    }
  });

  return errs;
}

function validateAllConfig(){
  clearCfgErrors();
  if(!cfgObj || !cfgObj.plcs) return [];
  const allErrs = [];
  for(const plc of cfgObj.plcs){
    allErrs.push(...validatePlcFields(plc));
  }
  const msg = document.getElementById("cfg_errmsg");
  if(msg){
    msg.textContent = allErrs.length ? ("CONFLITTI CONFIG:\n- " + allErrs.join("\n- ")) : "";
  }
  return allErrs;
}

/* ============================================================
   CONFIG
   ============================================================ */
function cfgStatus(msg, ok=true){
  const el = document.getElementById("cfg_status");
  el.textContent = msg;
  el.style.color = ok ? "var(--ok)" : "var(--ko)";
}

function ensureDefaultVars(plc){
  const defaults = [
    { name: "TCM", data_type: "REAL", access: "R", word_order: "LOW_HIGH" },
    { name: "OEE", data_type: "REAL", access: "R", word_order: "LOW_HIGH" },
    { name: "GoodCount", data_type: "UINT32", access: "R", word_order: "LOW_HIGH" },
    { name: "ScrapCount", data_type: "UINT32", access: "R", word_order: "LOW_HIGH" },
    { name: "ToricCount", data_type: "UINT32", access: "R", word_order: "LOW_HIGH" },
  ];

  plc.dm_fields = plc.dm_fields || [];
  for(const d of defaults){
    // compatibilità: se esistono legacy Good/Scrap non aggiungere i nuovi
    const exists = plc.dm_fields.some(f => f.name === d.name) ||
                   (d.name==="GoodCount" && plc.dm_fields.some(f=>f.name==="Good")) ||
                   (d.name==="ScrapCount" && plc.dm_fields.some(f=>f.name==="Scrap"));
    if(!exists){
      plc.dm_fields.unshift({
        name: d.name, dm: 0, data_type: d.data_type,
        bit: null, area: null, access: d.access, word_order: d.word_order,
        is_default: true
      });
    }
  }
  for(const f of plc.dm_fields){
    if(["TCM","OEE","GoodCount","ScrapCount","ToricCount","Good","Scrap"].includes(f.name)){
      f.is_default = true;
      if(!f.access) f.access = "R";
      if(!f.word_order && (f.data_type==="REAL" || f.data_type==="INT32" || f.data_type==="UINT32")){
        f.word_order = "LOW_HIGH";
      }
    }
    // normalizza data_type
    if(typeof f.data_type === "string") f.data_type = f.data_type.toUpperCase();
    // normalizza area BOOL: solo CIO/WR/HR
    if(f.data_type === "BOOL_BIT"){
      if(!f.area || String(f.area).toUpperCase() === "DM") f.area = "CIO";
      f.area = String(f.area).toUpperCase();
    }
  }
}

async function loadConfig(){
  try{
    const res = await fetch("/api/config", { headers: {...authHeaders()} });
    const data = await res.json();
    if(!res.ok) throw new Error(data.detail || "Errore lettura config");

    cfgObj = data;
    if(!cfgObj.plcs) cfgObj.plcs = [];

    for(const plc of cfgObj.plcs){
      ensureDefaultVars(plc);
      if(typeof plc.protocol === "string") plc.protocol = plc.protocol.toUpperCase();
    }

    renderConfig();
    validateAllConfig();
    cfgStatus("Config caricata", true);
  }catch(e){
    cfgStatus("Errore: " + (e.message || e), false);
  }
}

async function saveConfig(){
  try{
    if(!cfgObj) throw new Error("Config non caricata");

    // VALIDAZIONE: blocca il salvataggio se ci sono conflitti
    const errs = validateAllConfig();
    if(errs.length){
      cfgStatus("Impossibile salvare: correggi i conflitti evidenziati", false);
      alert("Correggi questi conflitti prima di salvare:\n\n" + errs.slice(0, 30).join("\n") + (errs.length>30 ? "\n... (altri)" : ""));
      return;
    }

    for(const plc of cfgObj.plcs || []){
      if(typeof plc.protocol === "string") plc.protocol = plc.protocol.toUpperCase();
      plc.dm_fields = (plc.dm_fields || []).map(f => ({
        name: f.name,
        dm: Number(f.dm),
        data_type: String(f.data_type || "UINT16").toUpperCase(),
        bit: (f.bit === "" || f.bit === null || f.bit === undefined) ? null : Number(f.bit),
        area: (f.area === "" || f.area === null || f.area === undefined) ? null : String(f.area),
        access: f.access || "R",
        word_order: f.word_order || null,
        is_default: !!f.is_default
      }));
      // forza area BOOL senza DM
      for(const f of plc.dm_fields){
        if(String(f.data_type).toUpperCase() === "BOOL_BIT"){
          const a = String(f.area || "CIO").toUpperCase();
          f.area = (a === "DM") ? "CIO" : a;
        }
      }
    }

    const res = await fetch("/api/config", {
      method:"POST",
      headers: {"Content-Type":"application/json", ...authHeaders()},
      body: JSON.stringify(cfgObj)
    });
    const out = await res.json();
    if(!res.ok) throw new Error(out.detail || "Errore salvataggio");

    cfgStatus("Config salvata", true);
    await loadConfig();
  }catch(e){
    cfgStatus("Errore: " + (e.message || e), false);
  }
}

function initConfigUI(){
  document.getElementById("btn_reload_cfg").onclick = loadConfig;
  document.getElementById("btn_save_cfg").onclick = saveConfig;

  document.getElementById("btn_add_plc").onclick = ()=>{
    const f = document.getElementById("add_plc_form");
    f.style.display = (f.style.display === "none" || !f.style.display) ? "block" : "none";
  };
  document.getElementById("btn_cancel_add_plc").onclick = ()=>{
    document.getElementById("add_plc_form").style.display = "none";
  };
  document.getElementById("btn_confirm_add_plc").onclick = ()=>{
    if(!cfgObj) { alert("Carica prima la config"); return; }
    cfgObj.plcs = cfgObj.plcs || [];

    const id = document.getElementById("new_plc_id").value.trim();
    const ip = document.getElementById("new_plc_ip").value.trim();
    const plc_node = Number(document.getElementById("new_plc_node").value);
    const local_node = Number(document.getElementById("new_local_node").value);
    const plc_port = Number(document.getElementById("new_plc_port").value || 9600);
    const protocol = (document.getElementById("new_plc_protocol").value || "FINS").toUpperCase();

    if(!id) { alert("Inserisci PLC ID"); return; }
    if(cfgObj.plcs.some(p => p.id === id)) { alert("Esiste già un PLC con questo ID"); return; }
    if(!ip || !Number.isFinite(plc_node) || !Number.isFinite(local_node) || !Number.isFinite(plc_port)) {
      alert("Completa i campi FINS"); return;
    }

    const plc = { id, protocol, fins: { plc_ip: ip, plc_node, plc_port, local_node }, dm_fields: [] };
    ensureDefaultVars(plc);
    cfgObj.plcs.push(plc);
    cfgSelectedPlc = id;

    document.getElementById("add_plc_form").style.display = "none";
    cfgStatus("PLC aggiunto (ricorda di Salvare Config)", true);
    renderConfig();
    validateAllConfig();
  };

  document.getElementById("btn_remove_plc").onclick = ()=>{
    if(!cfgObj || !cfgObj.plcs || cfgObj.plcs.length === 0) return;
    if(!cfgSelectedPlc) return;
    const ok = confirm("Vuoi rimuovere " + cfgSelectedPlc + " dalla config?");
    if(!ok) return;
    cfgObj.plcs = cfgObj.plcs.filter(p => p.id !== cfgSelectedPlc);
    cfgSelectedPlc = (cfgObj.plcs[0] ? cfgObj.plcs[0].id : null);
    cfgStatus("PLC rimosso (ricorda di Salvare Config)", true);
    renderConfig();
    validateAllConfig();
  };
}

function renderConfig(){
  const sel = document.getElementById("cfg_plc_select");
  const block = document.getElementById("cfg_plc_block");
  sel.innerHTML = "";
  block.innerHTML = "";

  const plcs = (cfgObj && cfgObj.plcs) ? cfgObj.plcs : [];
  const ids = plcs.map(p => p.id).sort();

  if(!cfgSelectedPlc || !ids.includes(cfgSelectedPlc)) cfgSelectedPlc = ids[0] || null;

  for(const id of ids){
    const opt = document.createElement("option");
    opt.value = id;
    opt.textContent = id;
    if(id === cfgSelectedPlc) opt.selected = true;
    sel.appendChild(opt);
  }
  sel.onchange = ()=>{ cfgSelectedPlc = sel.value; renderConfig(); validateAllConfig(); };

  if(!cfgSelectedPlc){ block.innerHTML = '<div class="small">Nessun PLC presente in config.</div>'; return; }
  const plc = plcs.find(p => p.id === cfgSelectedPlc);
  if(!plc){ block.innerHTML = '<div class="small">PLC non trovato.</div>'; return; }

  ensureDefaultVars(plc);

  const head = document.createElement("div");
  head.innerHTML = `
    <div style="display:flex; gap:10px; align-items:center; flex-wrap:wrap;">
      <span class="tag"><b>${escapeHtml(plc.id)}</b></span>
      <span class="small">Protocollo: <span class="mono">${escapeHtml(plc.protocol || "")}</span></span>
      <span class="small">IP: <span class="mono">${escapeHtml(String(plc.fins?.plc_ip || ""))}</span></span>
    </div>`;
  block.appendChild(head);

  const toolbar = document.createElement("div");
  toolbar.style.marginTop = "12px";
  toolbar.innerHTML = `
    <div class="small"><b>Campi (configurabili)</b></div>
    <div style="display:flex; gap:10px; align-items:end; flex-wrap:wrap; margin-top:10px;">
      <div style="width:260px;">
        <label style="margin:0 0 6px 0;">Tipo campo</label>
        <select id="cfg_new_type">
          <option value="WORDNUM_DM">WORD/NUM (DM)</option>
          <option value="BOOL_BIT">BOOL (Bit)</option>
        </select>
      </div>
      <button id="cfg_add_field">+ Aggiungi campo</button>
      <button id="cfg_clear_fields">Svuota</button>
      <button class="primary" id="cfg_save_btn">Salva configurazione</button>
    </div>`;
  block.appendChild(toolbar);

  block.appendChild(renderFieldsTableUnified(plc));

  const errDiv = document.createElement("div");
  errDiv.id = "cfg_errmsg";
  errDiv.className = "errmsg";
  block.appendChild(errDiv);

  toolbar.querySelector("#cfg_add_field").onclick = ()=>{
    const t = toolbar.querySelector("#cfg_new_type").value;
    plc.dm_fields = plc.dm_fields || [];
    const idx = plc.dm_fields.length + 1;
    plc.dm_fields.push(
      t === "BOOL_BIT"
      ? { name:"BoolVar"+idx, dm:0, data_type:"BOOL_BIT", area:"CIO", bit:0, access:"R", word_order:null, is_default:false }
      : { name:"Var"+idx, dm:0, data_type:"UINT16", area:null, bit:null, access:"R", word_order:null, is_default:false }
    );
    cfgStatus("Campo aggiunto (ricorda di Salvare Config)", true);
    renderConfig();
    validateAllConfig();
  };

  toolbar.querySelector("#cfg_clear_fields").onclick = ()=>{
    const ok = confirm("Vuoi rimuovere TUTTI i campi del PLC? (i default verranno ricreati)");
    if(!ok) return;
    plc.dm_fields = [];
    ensureDefaultVars(plc);
    cfgStatus("Campi svuotati (ricorda di Salvare Config)", true);
    renderConfig();
    validateAllConfig();
  };

  toolbar.querySelector("#cfg_save_btn").onclick = saveConfig;

  validateAllConfig();
}

function renderFieldsTableUnified(plc){
  const wrap = document.createElement("div");
  wrap.className = "table-wrap";

  const fields = plc.dm_fields || [];
  const tbl = document.createElement("table");
  tbl.innerHTML = `
    <thead>
      <tr>
        <th>Nome</th><th>Tipo</th><th>Area (solo BOOL)</th><th>Word/DM</th>
        <th>Bit (solo BOOL)</th><th>Accesso</th><th>Word order (32/64)</th><th></th>
      </tr>
    </thead>
    <tbody></tbody>`;
  const tb = tbl.querySelector("tbody");

  function mkInput(value){
    const i = document.createElement("input");
    i.value = (value === null || value === undefined) ? "" : String(value);
    return i;
  }
  function mkSelect(options, value){
    const s = document.createElement("select");
    options.forEach(o=>{
      const opt=document.createElement("option");
      opt.value=o; opt.textContent=o;
      if(String(o)===String(value)) opt.selected=true;
      s.appendChild(opt);
    });
    return s;
  }

  fields.forEach((f, i)=>{
    const tr = document.createElement("tr");

    const tdName = document.createElement("td");
    const inpName = mkInput(f.name);
    inpName.id = "cfg_name_"+i;
    inpName.oninput = ()=>{
      f.name = inpName.value.trim();
      cfgStatus("Modifiche non salvate", true);
      validateAllConfig();
    };
    tdName.appendChild(inpName); tr.appendChild(tdName);

    const tdType = document.createElement("td");
    const selType = mkSelect(["UINT16","INT16","UINT32","INT32","REAL","LREAL","BOOL_BIT"], (f.data_type || "UINT16").toUpperCase());
    selType.id = "cfg_type_"+i;
    selType.onchange = ()=>{
      f.data_type = selType.value;

      if(f.data_type !== "BOOL_BIT"){
        f.area = null;
        f.bit = null;
      } else {
        if(!f.area || String(f.area).toUpperCase() === "DM") f.area = "CIO";
        if(f.bit === null || f.bit === undefined) f.bit = 0;
      }

      if(["REAL","UINT32","INT32","LREAL"].includes(f.data_type)){
        if(!f.word_order) f.word_order = "LOW_HIGH";
      } else {
        f.word_order = null;
      }

      cfgStatus("Modifiche non salvate", true);
      renderConfig();
      validateAllConfig();
    };
    tdType.appendChild(selType); tr.appendChild(tdType);

    const tdArea = document.createElement("td");
    if(String(f.data_type).toUpperCase() === "BOOL_BIT"){
      if(!f.area || String(f.area).toUpperCase() === "DM") f.area = "CIO";
      const selArea = mkSelect(["CIO","WR","HR"], String(f.area || "CIO").toUpperCase());
      selArea.id = "cfg_area_"+i;
      selArea.onchange = ()=>{
        f.area = selArea.value;
        cfgStatus("Modifiche non salvate", true);
        validateAllConfig();
      };
      tdArea.appendChild(selArea);
    } else {
      tdArea.innerHTML = '<span class="small">-</span>';
    }
    tr.appendChild(tdArea);

    const tdDm = document.createElement("td");
    const inpDm = mkInput(f.dm);
    inpDm.id = "cfg_dm_"+i;
    inpDm.type = "number";
    inpDm.oninput = ()=>{
      f.dm = Number(inpDm.value);
      cfgStatus("Modifiche non salvate", true);
      validateAllConfig();
    };
    tdDm.appendChild(inpDm); tr.appendChild(tdDm);

    const tdBit = document.createElement("td");
    if(String(f.data_type).toUpperCase() === "BOOL_BIT"){
      const inpBit = mkInput(f.bit ?? 0);
      inpBit.id = "cfg_bit_"+i;
      inpBit.type="number"; inpBit.min="0"; inpBit.max="15";
      inpBit.oninput = ()=>{
        f.bit = Number(inpBit.value);
        cfgStatus("Modifiche non salvate", true);
        validateAllConfig();
      };
      tdBit.appendChild(inpBit);
    } else tdBit.innerHTML = '<span class="small">-</span>';
    tr.appendChild(tdBit);

    const tdAcc = document.createElement("td");
    const selAcc = mkSelect(["R","W","RW"], f.access || "R");
    selAcc.id = "cfg_access_"+i;
    selAcc.onchange = ()=>{
      f.access = selAcc.value;
      cfgStatus("Modifiche non salvate", true);
      validateAllConfig();
    };
    tdAcc.appendChild(selAcc); tr.appendChild(tdAcc);

    const tdOrd = document.createElement("td");
    if(["REAL","UINT32","INT32","LREAL"].includes(String(f.data_type).toUpperCase())){
      const selOrd = mkSelect(["LOW_HIGH","HIGH_LOW"], f.word_order || "LOW_HIGH");
      selOrd.id = "cfg_wordorder_"+i;
      selOrd.onchange = ()=>{
        f.word_order = selOrd.value;
        cfgStatus("Modifiche non salvate", true);
        validateAllConfig();
      };
      tdOrd.appendChild(selOrd);
    } else tdOrd.innerHTML = '<span class="small">-</span>';
    tr.appendChild(tdOrd);

    const tdDel = document.createElement("td");
    const btnDel = document.createElement("button");
    btnDel.textContent="Rimuovi";
    btnDel.onclick=()=>{
      plc.dm_fields.splice(i,1);
      cfgStatus("Campo rimosso (ricorda di Salvare Config)", true);
      renderConfig();
      validateAllConfig();
    };
    tdDel.appendChild(btnDel); tr.appendChild(tdDel);

    tb.appendChild(tr);
  });

  wrap.appendChild(tbl);
  return wrap;
}


// === PLC Selection for Live View ===
async function renderPlcSelector(plcs) {
  const container = document.createElement("div");
  container.style.marginTop = "20px";

  const label = document.createElement("label");
  label.innerText = "PLC da visualizzare nel Live:";
  label.style.display = "block";
  label.style.marginBottom = "8px";

  const select = document.createElement("select");
  select.multiple = true;
  select.style.width = "100%";
  select.style.height = "120px";

  plcs.forEach(plc => {
    const option = document.createElement("option");
    option.value = plc.name || plc.ip;
    option.text = plc.name || plc.ip;
    select.appendChild(option);
  });

  select.addEventListener("change", () => {
    const selected = Array.from(select.selectedOptions).map(o => o.value);
    localStorage.setItem("selected_live_plcs", JSON.stringify(selected));
  });

  container.appendChild(label);
  container.appendChild(select);

  document.getElementById("config-root")?.appendChild(container);
}

// Hook after config load
if (typeof loadConfig === "function") {
  const originalLoadConfig = loadConfig;
  loadConfig = async function() {
    const cfg = await originalLoadConfig();
    if (cfg && cfg.plcs) {
      renderPlcSelector(cfg.plcs);
    }
    return cfg;
  }
}
