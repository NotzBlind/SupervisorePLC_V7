

// === Filter PLCs based on selection ===
function filterSelectedPlcs(data) {
  const selected = JSON.parse(localStorage.getItem("selected_live_plcs") || "[]");
  if (!selected.length) return data;
  return data.filter(plc => selected.includes(plc.name || plc.ip));
}


// === Auto-rebuild LIVE table when PLC list changes (e.g., after config save/delete) ===
let __livePlcKey = null;
function __plcKeyFromSnap(snap){
  try{
    const ids = Object.keys((snap && snap.plc_status) ? snap.plc_status : {}).sort();
    return ids.join("|");
  }catch(e){ return ""; }
}
function __maybeRebuildLive(snap){
  const key = __plcKeyFromSnap(snap);
  if(__livePlcKey === null){
    __livePlcKey = key;
    return;
  }
  if(key !== __livePlcKey){
    __livePlcKey = key;
    try{
      liveRowBuilt.clear();
      liveValCell.clear();
      buildLiveOnce(snap);
    }catch(e){ /* ignore */ }
  }
}

/* ============================================================
   LIVE (WS + render once + update cells)
   ============================================================ */
function buildLiveOnce(snap){
  const liveDiv = document.getElementById("live");
  liveDiv.innerHTML="";

  const plcIds = Object.keys(snap.plc_status||{}).sort();
  if(!selectedPlc || !plcIds.includes(selectedPlc)) selectedPlc = plcIds[0] || "";
  localStorage.setItem("selected_plc", selectedPlc);

  const select = document.getElementById("plc_select");
  select.innerHTML="";
  plcIds.forEach(id=>{
    const opt=document.createElement("option");
    opt.value=id; opt.textContent=id;
    if(id===selectedPlc) opt.selected=true;
    select.appendChild(opt);
  });

  select.onchange=()=>{
    selectedPlc = select.value;
    userOpenPlc = null;
    localStorage.setItem("selected_plc", selectedPlc);
    updateLive(snapshot);
  };

  plcIds.forEach(plc=>{
    const det=document.createElement("details");
    det.open = (plc===selectedPlc);

    const sum=document.createElement("summary");
    const left=document.createElement("div");
    left.className="sum-left";
    const dot=document.createElement("span");
    dot.className="dot";
    dot.id="plcdot_"+plc;
    left.appendChild(dot);
    left.appendChild(document.createTextNode(plc));
    sum.appendChild(left);

    const right=document.createElement("span");
    right.className="mono";
    right.id="plcstat_"+plc;
    sum.appendChild(right);

    det.appendChild(sum);

    const wrap=document.createElement("div");
    wrap.className="table-wrap";
    const table=document.createElement("table");
    table.id="tbl_"+plc;
    table.innerHTML="<thead><tr><th>Nome</th><th>Valore</th><th>Write</th></tr></thead><tbody></tbody>";
    wrap.appendChild(table);
    det.appendChild(wrap);

    sum.addEventListener("click", ()=>{
      selectedPlc = plc;
      userOpenPlc = plc;
      localStorage.setItem("selected_plc", selectedPlc);
      document.getElementById("plc_select").value = selectedPlc;
    });

    liveDiv.appendChild(det);
  });
}

function updateLive(snap){
  __maybeRebuildLive(snap);

  snapshot = snap;

  // preventiva alarms
  try{
    const active = (snap.preventive_alarms && snap.preventive_alarms.active) ? snap.preventive_alarms.active : [];
    updatePreventiveAlarms(active);
  }catch(e){ /* ignore */ }

  const st = (snap.plc_status||{})[selectedPlc];
  const plcStatusDiv = document.getElementById("plc_status");
  if(st){
    plcStatusDiv.innerHTML = st.ok ? '<span class="dot ok"></span> OK'
                                  : '<span class="dot ko"></span> '+(st.error||"KO");
  }

  for(const [plcId, s] of Object.entries(snap.plc_status||{})){
    const dot = document.getElementById("plcdot_"+plcId);
    const txt = document.getElementById("plcstat_"+plcId);
    if(dot) dot.className = "dot " + (s.ok ? "ok" : "ko");
    if(txt) txt.textContent = s.ok ? "FINS OK" : ("KO: " + (s.error||""));
    const det = dot?.closest("details");
    if(det && userOpenPlc === null){
      det.open = (plcId === selectedPlc);
    }
  }

  for(const [k,v] of Object.entries(snap.values||{})){
    const parts = k.split(".");
    if(parts.length < 2) continue;
    const plc = parts[0];
    const name = parts.slice(1).join(".");

    const tbody = document.querySelector("#tbl_"+plc+" tbody");
    if(!tbody) continue;

    const dtype = (v.type || v.data_type || "");
    const isBool = (dtype === "BOOL_BIT");

    if(!liveRowBuilt.has(k)){
      liveRowBuilt.add(k);

      const tr = document.createElement("tr");
      tr.id = "row_"+cssSafeId(k);

      const tdN = document.createElement("td");
      tdN.textContent = name;

      const tdV = document.createElement("td");
      tdV.id = "val_"+cssSafeId(k);
      tdV.textContent = (v.value === null || v.value === undefined) ? "" : String(v.value);

      const tdW = document.createElement("td");

      tr.appendChild(tdN);
      tr.appendChild(tdV);
      tr.appendChild(tdW);
      tbody.appendChild(tr);

      liveValCell.set(k, tdV);

      if(v.access === "RW" || v.access === "W"){
        const wrap = document.createElement("div");
        wrap.className="tog";

        const fb = document.createElement("span");
        fb.className="muted";
        fb.id = "fb_"+cssSafeId(k);

        const allowWrite = canWriteNow();

        // wrapper "sfocato" + tooltip
        const gate = document.createElement("span");
        gate.className = allowWrite ? "rw-inline" : "rw-inline disabledWrap tip";
        if(!allowWrite) gate.setAttribute("data-tip", writeLockTooltip());

        if(isBool){
          const btnOn = document.createElement("button");
          btnOn.textContent = "ON";
          btnOn.className = "btnOn";
          btnOn.onclick = async ()=>{
            try{ fb.textContent="..."; await writeVar(plc, name, "1"); fb.textContent = "OK"; }
            catch(e){ fb.textContent="KO"; alert(e.message || e); }
          };

          const btnOff = document.createElement("button");
          btnOff.textContent = "OFF";
          btnOff.className = "btnOff";
          btnOff.onclick = async ()=>{
            try{ fb.textContent="..."; await writeVar(plc, name, "0"); fb.textContent = "OK"; }
            catch(e){ fb.textContent="KO"; alert(e.message || e); }
          };

          gate.appendChild(btnOn);
          gate.appendChild(btnOff);
          gate.appendChild(fb);
          wrap.appendChild(gate);
          tdW.appendChild(wrap);
        } else {
          const inp = document.createElement("input");
          inp.style.width = "160px";
          inp.id = "inp_"+cssSafeId(k);
          inp.value = (writeCache[k] === undefined) ? "" : writeCache[k];
          inp.addEventListener("input", (ev)=>{ writeCache[k] = ev.target.value; });

          const btn = document.createElement("button");
          btn.textContent = "Invia";
          btn.onclick = async ()=>{
            try{
              fb.textContent="...";
              const valToSend = (writeCache[k] === undefined) ? inp.value : writeCache[k];
              await writeVar(plc, name, valToSend);
              fb.textContent = "OK";
            }catch(e){
              fb.textContent="KO";
              alert(e.message || e);
            }
          };

          gate.appendChild(inp);
          gate.appendChild(btn);
          gate.appendChild(fb);

          wrap.appendChild(gate);
          tdW.appendChild(wrap);
        }
      } else {
        tdW.innerHTML = '<span class="small">-</span>';
      }
    }

    const tdVal = liveValCell.get(k);
    if(tdVal){
      const newVal = (v.value === null || v.value === undefined) ? "" : String(v.value);
      if(tdVal.textContent !== newVal){
        tdVal.textContent = newVal;
        tdVal.classList.remove("cell-flash");
        void tdVal.offsetWidth;
        tdVal.classList.add("cell-flash");
      }
    }

    const inpEl = document.getElementById("inp_"+cssSafeId(k));
    if(inpEl && document.activeElement !== inpEl){
      if(writeCache[k] === undefined){
        inpEl.value = (v.value === null || v.value === undefined) ? "" : String(v.value);
      } else {
        inpEl.value = writeCache[k];
      }
    }
  }
}
