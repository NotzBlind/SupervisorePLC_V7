/* ============================================================
   BOOT
   ============================================================ */
async function boot(){
  initTheme();
  initSidebar();
  initNav();
  initAuthUI();
  initConfigUI();
  initUsersUI();
  initLogUI();
  initChatUI();
  initPrevManageUI();
  initMachinesUI();
  initShiftsUI();

  await refreshMe();
  connectWS();
}

boot();


/* ============================================================
   TOAST NOTIFICATIONS (flashOk / flashErr / flashInfo)
   ============================================================ */
function showToast(kind, title, msg, ms=2800){
  const host = document.getElementById("toastHost");
  if(!host){
    // fallback: no host -> console
    console.log(`[${kind}] ${title}: ${msg}`);
    return;
  }

  const el = document.createElement("div");
  el.className = "toast " + kind;
  el.innerHTML = `
    <div>
      <div class="t-title">${title}</div>
      <div class="t-msg">${escapeHtml(String(msg||""))}</div>
    </div>
  `;

  host.appendChild(el);

  setTimeout(()=>{
    el.style.opacity = "0";
    el.style.transform = "translateY(-6px)";
    el.style.transition = "all .18s ease";
    setTimeout(()=> el.remove(), 220);
  }, ms);
}

window.flashOk   = (msg)=> showToast("ok",   "OK", msg);
window.flashErr  = (msg)=> showToast("err",  "Errore", msg, 4200);
window.flashInfo = (msg)=> showToast("info", "Info", msg);

