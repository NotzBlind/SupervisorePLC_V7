/* ============================================================
   SIDEBAR (mobile)
   ============================================================ */
function initSidebar(){
  const sidebar = document.getElementById("sidebar");
  const overlay = document.getElementById("overlay");

  function openSide(){ sidebar.classList.add("open"); overlay.classList.add("open"); }
  function closeSide(){ sidebar.classList.remove("open"); overlay.classList.remove("open"); }

  document.getElementById("btnOpenSide").onclick = openSide;
  document.getElementById("btnCloseSide").onclick = closeSide;
  overlay.onclick = closeSide;

  window.__closeSide = closeSide;
}

/* ============================================================
   NAVIGATION
   ============================================================ */
function showSection(key){
  // Safe toggle: some nav items/sections can be hidden or not present depending on role/build.
  ["home","cfg","machines","users","log","chat","prevmanage","shifts"].forEach(k=>{
    const sec = document.getElementById("sec_"+k);
    if(sec) sec.classList.toggle("active", k===key);
    const nav = document.getElementById("nav_"+k);
    if(nav) nav.classList.toggle("active", k===key);
  });
  window.__closeSide?.();
}

function initNav(){
  document.getElementById("nav_home").onclick = ()=>showSection("home");
  document.getElementById("nav_cfg").onclick  = ()=>showSection("cfg");
  document.getElementById("nav_machines").onclick = ()=>{ showSection("machines"); loadMachines(true); };
  document.getElementById("nav_users").onclick= ()=>showSection("users");
  document.getElementById("nav_log").onclick  = ()=>{ showSection("log"); loadLogs(true); };
  document.getElementById("nav_chat").onclick = ()=>{ showSection("chat"); try{ window.__chatResetUnread?.(); }catch(e){} };
  document.getElementById("nav_prevmanage").onclick = ()=>{ showSection("prevmanage"); loadPrevManage(true); };
  document.getElementById("nav_shifts").onclick = ()=>{ showSection("shifts"); loadShifts(true); };
}
