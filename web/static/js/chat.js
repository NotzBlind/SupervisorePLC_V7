/* ============================================================
   CHAT realtime (WS) - Option A
   ============================================================ */

let chatWS = null;
let chatConnected = false;
let chatUnread = 0;

function chatStatus(msg, ok=true){
  const el = document.getElementById("chat_status");
  if(!el) return;
  el.textContent = msg || "";
  el.style.color = ok ? "" : "var(--ko)";
}

function chatAppendMessage(m){
  const box = document.getElementById("chat_box");
  if(!box) return;

  const line = document.createElement("div");
  line.className = "small";
  const ts = (m.ts || "").replace("T"," ").slice(0,19);
  const user = m.username || "?";
  const text = m.message || "";

  line.innerHTML = `<b>[${ts}] ${escapeHtml(user)}:</b> ${escapeHtml(text)}`;
  box.appendChild(line);

  // autoscroll if near bottom
  const nearBottom = (box.scrollTop + box.clientHeight) >= (box.scrollHeight - 80);
  if(nearBottom) box.scrollTop = box.scrollHeight;
}

function chatSetHistory(msgs){
  const box = document.getElementById("chat_box");
  if(!box) return;
  box.innerHTML = "";
  (msgs || []).forEach(chatAppendMessage);
  box.scrollTop = box.scrollHeight;
}

function chatUpdateBadge(){
  const btn = document.getElementById("nav_chat");
  if(!btn) return;
  const base = "Chat";
  if(chatUnread > 0){
    btn.textContent = `${base} (${chatUnread})`;
  }else{
    btn.textContent = base;
  }
}

function chatIsActiveSection(){
  return document.querySelector(".section.active")?.id === "sec_chat";
}

function chatToken(){
  // usa la stessa chiave di api.js (setToken)
  try{
    return sessionStorage.getItem("auth_token") || "";
  }catch(e){ return ""; }
}

function connectChatWS(){
  // Connect only on-demand (when user opens Chat)
  const authDisabled = (window.me && window.me.auth_enabled === false);
  const tok = chatToken();

  if(!authDisabled && !tok){
    chatStatus("Token mancante: fai logout/login o ricarica la pagina.", false);
    return;
  }

  try{
    if(chatWS && (chatWS.readyState === 0 || chatWS.readyState === 1)) return;
  }catch(e){}

  const proto = (location.protocol === "https:") ? "wss" : "ws";
  const url = `${proto}://${location.host}/ws/chat?token=${encodeURIComponent(tok)}`;

  chatStatus("Connessione...", true);
  try{ chatWS = new WebSocket(url); }catch(e){
    chatStatus("WS non disponibile", false);
    return;
  }

  chatWS.onopen = ()=>{
    chatConnected = true;
    chatStatus("Connesso", true);
  };

  chatWS.onclose = (ev)=>{
    chatConnected = false;
    const code = ev && typeof ev.code === "number" ? ev.code : 0;
    if(code === 1008){
      const reason = (ev && ev.reason) ? String(ev.reason) : "";
      const extra = reason ? ` (${reason})` : "";
      chatStatus(`Chat disconnessa. Ricarica la pagina.${extra}`, false);
      return;
    }
    chatStatus("Disconnesso", false);
    // niente reconnect automatico: si riconnette quando riapri la sezione Chat
  };

  chatWS.onerror = ()=>{
    chatStatus("Errore WS", false);
  };

  chatWS.onmessage = (e)=>{
    let msg=null;
    try{ msg = JSON.parse(e.data); }catch(err){ return; }
    if(!msg) return;

    if(msg.type === "history"){
      chatSetHistory(msg.messages || []);
      return;
    }
    if(msg.type === "chat"){
      chatAppendMessage(msg);

      if(!chatIsActiveSection()){
        chatUnread++;
        chatUpdateBadge();
      }
      return;
    }
  };
}

function disconnectChatWS(){
  try{
    if(chatWS){
      chatWS.onopen = chatWS.onclose = chatWS.onerror = chatWS.onmessage = null;
      chatWS.close();
    }
  }catch(e){}
  chatWS = null;
  chatConnected = false;
  chatStatus("");
}
window.__chatDisconnect = disconnectChatWS;

function chatSend(){
  const input = document.getElementById("chat_input");
  if(!input) return;
  const text = (input.value || "").trim();
  if(!text) return;

  if(!chatWS || chatWS.readyState !== 1){
    chatStatus("Non connesso", false);
    return;
  }

  try{
    chatWS.send(JSON.stringify({text}));
    input.value = "";
  }catch(e){
    chatStatus("Invio fallito", false);
  }
}

function initChatUI(){
  const btnSend = document.getElementById("chat_send");
  const input = document.getElementById("chat_input");
  if(btnSend) btnSend.onclick = chatSend;
  if(input){
    input.addEventListener("keydown",(ev)=>{
      if(ev.key === "Enter"){
        ev.preventDefault();
        chatSend();
      }
    });
  }

  // hook section changes: when opening chat reset unread + connect ws
  const nav = document.getElementById("nav_chat");
  if(nav){
    nav.addEventListener("click", ()=>{
      chatUnread = 0;
      chatUpdateBadge();
      setTimeout(()=>{
        try{ connectChatWS(); }catch(e){}
        const box = document.getElementById("chat_box");
        if(box) box.scrollTop = box.scrollHeight;
      }, 0);
    });
  }
}

// expose to other modules
window.__chatConnect = connectChatWS;
window.__chatResetUnread = ()=>{ chatUnread=0; chatUpdateBadge(); };
window.initChatUI = initChatUI;
