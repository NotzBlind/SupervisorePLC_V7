from __future__ import annotations

_HTML = r"""<!doctype html>
<html lang="it">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>Supervisore</title>
<link rel="stylesheet" href="/static/css/base.css">
<link rel="stylesheet" href="/static/css/theme.css">
<link rel="stylesheet" href="/static/css/components.css">
<link rel="stylesheet" href="/static/css/pages/log.css">
<link rel="stylesheet" href="/static/css/pages/preventive.css">
</head>

<body>
<div class="app">
  <div class="overlay" id="overlay"></div>
  <div class="modal-backdrop" id="modal_backdrop"></div>

  <aside class="sidebar" id="sidebar">
    <div class="brand">
      <div>Supervisore <small>V2</small></div>
      <button class="burger" id="btnCloseSide" title="Chiudi">✕</button>
    </div>

    <div class="small" id="sideUser">-</div>

    <div class="sep"></div>

    <div class="nav">
      <button id="nav_home" class="active">Home</button>
      <button id="nav_cfg" style="display:none;">Configurazione PLC</button>
      <button id="nav_machines" style="display:none;">Configurazione macchine</button>
      <button id="nav_users" style="display:none;">Gestione utenti</button>
      <button id="nav_log" style="display:none;">Log</button>
      <button id="nav_chat" style="display:none;">Chat</button>
      <button id="nav_prevmanage" style="display:none;">Allarmi Preventiva</button>
      <button id="nav_shifts" style="display:none;">Turni</button>
      <div class="hint">Config/utenti: admin. Log e Preventiva: operator/maintenance/admin.</div>
    </div>
  </aside>

  <main class="main">
    <div class="topbar">
      <div class="leftTop">
        <button class="burger" id="btnOpenSide" title="Menu">☰</button>
        <div class="greetWrap">
          <div class="greet" id="greet">Supervisore</div>
          <div class="sub" id="greet_sub"></div>
        </div>
      </div>

      <div class="righttools">
        <label style="margin:0; font-size:13px; color:var(--muted);">Tema</label>
        <select id="themeSel" style="width:170px;">
          <option value="auto">Automatico</option>
          <option value="light">Chiaro</option>
          <option value="dark">Scuro</option>
        </select>

        <span id="auth_status" class="pill err">Non loggato</span>
        <button id="btn_top_login" class="primary" style="display:none;">Login</button>
        <button id="btn_logout" style="display:none;">Logout</button>
        
      </div>
    </div>


    <!-- IDLE TIMEOUT BANNER -->
    <div id="idle_banner" class="idle-banner" style="display:none;">
      <div class="idle-banner__text">
        <b>Sessione in scadenza</b>
        <span class="small" style="color:inherit;"> — logout tra <span id="idle_countdown">60</span>s</span>
      </div>
    </div>

    <div class="container">

      <!-- HOME -->
      <section class="section active" id="sec_home">

        <!-- LOGIN CARD (collassabile) -->
        <div class="card collapse" id="login_card">
          <div class="cardHead">
            <h3 style="margin:0;">Login</h3>
            <button class="iconbtn" id="btn_login_close" title="Chiudi" style="display:none;">✕</button>
          </div>
          <div class="small" id="login_hint" style="margin-top:6px;"></div>
          <div class="row2">
            <div><input id="user" placeholder="Username" autocomplete="username"/></div>
            <div><input id="pass" type="password" placeholder="Password" autocomplete="current-password"/></div>
          </div>
          <div style="margin-top:12px; display:flex; gap:10px; align-items:center; flex-wrap:wrap;">
            <button class="primary" id="btn_login">Login</button>
            <span class="small">Se non hai utenti, crea il primo via <span class="mono">/docs</span> endpoint users (bootstrap).</span>
          </div>
        </div>

        <div class="card" id="machine_home_card">
          <h3>Dashboard</h3>

          <div class="row3">
            <div>
              <label>Vista</label>
              <select id="home_view_mode">
                <option value="machine">Macchina</option>
                <option value="station">Stazione</option>
              </select>
            </div>
            <div>
              <label>Selezione</label>
              <select id="home_target_select"></select>
            </div>
            <div>
              <label>Riepilogo</label>
              <div id="home_summary" class="small">-</div>
            </div>
          </div>

          <div class="sep"></div>

          <div class="gauge-grid">
            <div class="gaugeCard">
              <div class="gauge" id="g_oee" data-value="0"><div class="gaugeInner"><div class="gaugeValue" id="g_oee_v">-</div><div class="gaugeLabel">OEE%</div></div></div>
            </div>
            <div class="gaugeCard">
              <div class="gauge" id="g_a" data-value="0"><div class="gaugeInner"><div class="gaugeValue" id="g_a_v">-</div><div class="gaugeLabel">A%</div></div></div>
            </div>
            <div class="gaugeCard">
              <div class="gauge" id="g_p" data-value="0"><div class="gaugeInner"><div class="gaugeValue" id="g_p_v">-</div><div class="gaugeLabel">P%</div></div></div>
            </div>
            <div class="gaugeCard">
              <div class="gauge" id="g_q" data-value="0"><div class="gaugeInner"><div class="gaugeValue" id="g_q_v">-</div><div class="gaugeLabel">Q%</div></div></div>
            </div>
          </div>

          <div class="kpi-grid" style="margin-top:14px;">
            <div class="kpi">
              <div class="kpiTitle">Pezzi buoni</div>
              <div class="kpiValue mono" id="k_good">-</div>
            </div>
            <div class="kpi">
              <div class="kpiTitle">Pezzi scarto</div>
              <div class="kpiValue mono" id="k_scrap">-</div>
            </div>
            <div class="kpi">
              <div class="kpiTitle">Pezzi torici</div>
              <div class="kpiValue mono" id="k_toric">-</div>
            </div>
            <div class="kpi">
              <div class="kpiTitle">Totale pezzi</div>
              <div class="kpiValue mono" id="k_total">-</div>
            </div>
          </div>

          <div class="small" style="margin-top:10px; opacity:.85;">
            Suggerimento: puoi passare da <b>Macchina</b> a <b>Stazione</b> per vedere i gauge sul singolo PLC della stazione.
          </div>
        </div>

        <div class="card" id="prev_alarm_card">
          <h3>Allarmi Preventiva <span class="pill" id="prev_alarm_badge">0</span></h3>
          <div class="small">Gli allarmi scattano quando il contatore raggiunge il valore configurato. Restano attivi finché non vengono resettati (richiede login).</div>

          <div class="table-wrap">
            <table style="min-width:1100px;">
              <thead>
                <tr>
                  <th>Data/Ora</th>
                  <th>Tag</th>
                  <th>ID</th>
                  <th>Testo</th>
                  <th>Contatore</th>
                  <th>Azione</th>
                </tr>
              </thead>
              <tbody id="prev_alarm_tbody"></tbody>
            </table>
          </div>
        </div>

      </section>

      <!-- CONFIG -->
      <section class="section" id="sec_cfg">
        <div class="card" id="cfg_card">




          <h3>CONFIG (Admin)</h3>

          <div style="display:flex; gap:10px; align-items:center; flex-wrap:wrap;">
            <button id="btn_reload_cfg">Ricarica</button>
            <button class="primary" id="btn_save_cfg">Salva Config</button>
            <button id="btn_add_plc">Aggiungi PLC</button>
            <button id="btn_remove_plc">Rimuovi PLC</button>
            <span id="cfg_status" class="small"></span>
          </div>

          <div class="sep"></div>

          <div id="add_plc_form" style="display:none; border:1px solid var(--border); background:transparent; padding:12px; border-radius:12px;">
            <div class="row4">
              <div>
                <label>PLC ID</label>
                <input id="new_plc_id" placeholder="Es: PLC2"/>
              </div>
              <div>
                <label>IP PLC</label>
                <input id="new_plc_ip" placeholder="Es: 192.168.178.201"/>
              </div>
              <div>
                <label>plc_node</label>
                <input id="new_plc_node" type="number" placeholder="Es: 200"/>
              </div>
              <div>
                <label>local_node</label>
                <input id="new_local_node" type="number" placeholder="Es: 201"/>
              </div>
            </div>

            <div class="row4" style="margin-top:8px;">
              <div>
                <label>plc_port</label>
                <input id="new_plc_port" type="number" value="9600"/>
              </div>
              <div>
                <label>protocol</label>
                <select id="new_plc_protocol">
                  <option value="FINS">FINS</option>
                </select>
              </div>
              <div style="display:flex; align-items:end; gap:10px;">
                <button class="primary" id="btn_confirm_add_plc">Crea PLC</button>
                <button id="btn_cancel_add_plc">Annulla</button>
              </div>
              <div></div>
            </div>

            <div class="small" style="margin-top:8px;">
              Nota: il protocollo deve essere <b>FINS</b> (maiuscolo).
            </div>
          </div>

          <div class="row2" style="margin-top:12px;">
            <div>
              <label>Seleziona PLC (Config)</label>
              <select id="cfg_plc_select"></select>
            </div>
            <div>
              <label>Note</label>
              <div class="small">Tabella unica come V1. Default modificabili.</div>
            </div>
          </div>

          <div id="cfg_plc_block" style="margin-top:12px;"></div>
        </div>
                <div class="card" id="live_card">
          <h3>LIVE</h3>
          <div class="small">Aggiornamento solo valori (niente refresh tabella). BOOL_BIT con pulsanti ON/OFF.</div>
          <div class="row2" style="margin-top:10px;">
            <div>
              <label>PLC attivo</label>
              <select id="plc_select"></select>
            </div>
            <div>
              <label>Stato</label>
              <div id="plc_status" class="small">-</div>
            </div>
          </div>

          <div id="live"></div>
        </div>
      </section>

      <!-- MACHINES -->
      <section class="section" id="sec_machines">
        <div class="card" id="machines_card">
          <h3>CONFIGURAZIONE MACCHINE (Admin)</h3>
          <div class="small">Crea macchine, aggiungi N stazioni e associa un PLC a ciascuna stazione (un PLC può essere usato una sola volta).</div>

          <div style="display:flex; gap:10px; align-items:center; flex-wrap:wrap; margin-top:10px;">
            <button id="btn_reload_machines">Ricarica</button>
            <button class="primary" id="btn_save_machines">Salva</button>
            <span id="machines_status" class="small"></span>
          </div>

          <div class="sep"></div>

          <div style="display:flex; gap:12px; flex-wrap:wrap; align-items:end;">
            <div style="min-width:220px;">
              <label>ID macchina</label>
              <input id="mach_id" placeholder="Es: M1"/>
            </div>
            <div style="min-width:260px;">
              <label>Nome macchina</label>
              <input id="mach_name" placeholder="Es: Linea confezionamento"/>
            </div>
            <button class="primary" id="btn_add_machine">Aggiungi macchina</button>
          </div>

          <div class="sep"></div>
          <div id="machines_list"></div>
          <div id="vars_backdrop" class="modal-backdrop"></div>
          <div id="vars_modal" class="card modal-card">
            <div class="cardHead">
              <h3 id="vars_title">Variabili stazione</h3>
              <div class="small">Seleziona quali variabili del PLC usare per contatori e calcolo OEE (A*P*Q).</div>
            </div>

            <div style="display:flex; gap:12px; flex-wrap:wrap; margin-top:12px;">
              <div style="min-width:220px;">
                <label>Pezzi buoni</label>
                <select id="vars_good"></select>
                <div class="small">Vuoto = default <span class="mono">GoodCount</span></div>
              </div>

              <div style="min-width:220px;">
                <label>Pezzi scarto</label>
                <select id="vars_scrap"></select>
                <div class="small">Vuoto = default <span class="mono">ScrapCount</span></div>
              </div>

              <div style="min-width:220px;">
                <label>Pezzi torici</label>
                <select id="vars_toric"></select>
                <div class="small">Vuoto = default <span class="mono">ToricCount</span></div>
              </div>
            </div>

            <div class="sep"></div>

            <div class="small" style="margin-top:6px;">OEE completo (calcolato dal software):</div>
            <div class="small">Availability = Operating / Planned — Performance = (IdealCycle * Totale) / Operating — Quality = Buoni / Totale</div>

            <div style="display:flex; gap:12px; flex-wrap:wrap; margin-top:12px;">
              <div style="min-width:220px;">
                <label>Planned time</label>
                <select id="vars_planned"></select>
                <div class="small">Tempo pianificato (es. secondi turno)</div>
                <div class="small">Scale <input id="vars_planned_scale" type="number" step="0.001" value="1" style="width:110px;"/> (moltiplicatore)</div>
              </div>

              <div style="min-width:220px;">
                <label>Run time</label>
                <select id="vars_run"></select>
                <div class="small">Tempo operativo / marcia</div>
                <div class="small">Scale <input id="vars_run_scale" type="number" step="0.001" value="1" style="width:110px;"/> (moltiplicatore)</div>
              </div>

              <div style="min-width:220px;">
                <label>Down time (opz.)</label>
                <select id="vars_down"></select>
                <div class="small">Se non imposti Run time, può usare Planned - Down</div>
                <div class="small">Scale <input id="vars_down_scale" type="number" step="0.001" value="1" style="width:110px;"/> (moltiplicatore)</div>
              </div>

              <div style="min-width:220px;">
                <label>Ideal cycle</label>
                <select id="vars_ideal"></select>
                <div class="small">Tempo ciclo ideale (s/pezzo)</div>
                <div class="small">Scale <input id="vars_ideal_scale" type="number" step="0.001" value="1" style="width:110px;"/> (moltiplicatore)</div>
              </div>

              <div style="min-width:220px;">
                <label>Totale pezzi (opz.)</label>
                <select id="vars_total"></select>
                <div class="small">Vuoto = buoni+scarto+torici</div>
              </div>
            </div>

            <div class="sep"></div>
            <div style="display:flex; gap:10px; justify-content:flex-end;">
              <button id="btn_vars_close">Annulla</button>
              <button class="primary" id="btn_vars_save">Applica</button>
            </div>
          </div>

        </div>
      </section>

      <!-- USERS -->
      <section class="section" id="sec_users">
        <div class="card" id="users_card">
  <h3>GESTIONE UTENTI (Admin)</h3>

  <div style="display:flex; gap:10px; align-items:center; flex-wrap:wrap;">
    <button id="btn_reload_users">Ricarica</button>
    <button class="primary" id="btn_new_user">Nuovo utente</button>
    <span id="users_status" class="small"></span>
  </div>

  <div class="sep"></div>

  <div class="table-wrap">
    <table style="min-width: 760px;">
      <thead>
        <tr>
          <th>Username</th>
          <th>Ruolo</th>
          <th>Attivo</th>
          <th>Idle (min)</th>
          <th>Creato</th>
          <th>Aggiornato</th>
          <th>Azioni</th>
        </tr>
      </thead>
      <tbody id="users_tbody"></tbody>
    </table>
  </div>

  <details id="u_form" style="margin-top:12px; display:none;">
    <summary><span class="sum-left">✏️ Editor utente</span><span class="small" id="u_form_hint"></span></summary>

    <div class="row4" style="margin-top:10px;">
      <div>
        <label>Username</label>
        <input id="u_username" placeholder="es: mario"/>
      </div>
      <div>
        <label>Password (lascia vuoto per NON cambiare)</label>
        <input id="u_password" type="password" placeholder="nuova password"/>
      </div>
      <div>
        <label>Ruolo</label>
        <select id="u_role">
          <option value="viewer">viewer</option>
          <option value="operator">operator</option>
          <option value="maintenance">maintenance</option>
          <option value="admin">admin</option>
          <option value="superadmin">superadmin</option>
        </select>
        <div class="small">Solo superadmin può creare/modificare superadmin.</div>
      </div>
      <div>
        <label>Attivo</label>
        <select id="u_active">
          <option value="1">Si</option>
          <option value="0">No</option>
        </select>
      </div>
    </div>

    <div class="row2" style="margin-top:8px;">
      <div>
        <label>Idle timeout (minuti) — per utente</label>
        <input id="u_idle_timeout" type="number" min="0" step="1" placeholder="0 = disabilitato" value="0"/>
      </div>
      <div>
        <label>Note</label>
        <div class="small">Se impostato &gt; 0, dopo N minuti di inattività l’utente viene disconnesso (con banner 60s prima).</div>
      </div>
    </div>

    <div style="margin-top:12px; display:flex; gap:10px; flex-wrap:wrap;">
      <button class="primary" id="btn_save_user">Salva</button>
      <button id="btn_cancel_user">Annulla</button>
    </div>
  </details>
</div></div>
      </section>

      <!-- PREVENTIVE MANAGEMENT -->
      <section class="section" id="sec_prevmanage">
        <div class="card" id="prevmanage_card">
          <h3>ALLARMI PREVENTIVA</h3>
          <div class="small">Crea/modifica/elimina allarmi di preventiva. Ogni PLC ha una sola uscita (bit/word) che si accende quando almeno un allarme è attivo.</div>

          <div class="row2" style="margin-top:12px;">
            <div>
              <label>PLC</label>
              <select id="pm_plc"></select>
            </div>
            <div>
              <label>Uscita preventiva (variabile PLC unica)</label>
              <select id="pm_output_var"></select>
              <div class="small">Se vuota, il supervisore non scrive nessuna uscita sul PLC.</div>
            </div>
          </div>

          <div class="row4" style="margin-top:10px;">
            <div>
              <label>Valore ON</label>
              <input id="pm_output_on" type="number" value="1" />
            </div>
            <div>
              <label>Valore OFF</label>
              <input id="pm_output_off" type="number" value="0" />
            </div>
            <div style="display:flex; align-items:end; gap:10px;">
              <button class="primary" id="btn_pm_save_output">Salva uscita</button>
              <button id="btn_pm_reload">Ricarica</button>
            </div>
            <div><span id="pm_status" class="small"></span></div>
          </div>

          <div class="sep"></div>

          <div style="display:flex; gap:10px; align-items:center; flex-wrap:wrap;">
            <button class="primary" id="btn_pm_new">➕ Nuovo allarme</button>
            <span class="small">ID deve essere univoco (su tutti i PLC).</span>
          </div>

          <div class="table-wrap">
            <table style="min-width:1100px;">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Variabile contatore</th>
                  <th>Trigger</th>
                  <th>Tag</th>
                  <th>Testo</th>
                  <th>Abilitato</th>
                  <th>Azioni</th>
                </tr>
              </thead>
              <tbody id="pm_tbody"></tbody>
            </table>
          </div>

          <details id="pm_form" style="margin-top:12px; display:none;">
            <summary><span class="sum-left">✏️ Editor allarme</span><span class="small" id="pm_form_hint"></span></summary>

            <div class="row4" style="margin-top:10px;">
              <div>
                <label>ID</label>
                <input id="pm_id" placeholder="Es: PREV_001" />
              </div>
              <div>
                <label>Variabile contatore</label>
                <select id="pm_source"></select>
              </div>
              <div>
                <label>Valore trigger</label>
                <input id="pm_trigger" type="number" />
              </div>
              <div>
                <label>Tag</label>
                <select id="pm_tag">
                  <option value="maintenance">maintenance</option>
                  <option value="production">production</option>
                </select>
              </div>
            </div>

            <div class="row2" style="margin-top:10px;">
  <div>
    <label>Testo</label>
    <input id="pm_text" placeholder="Testo allarme" />
  </div>
  <div>
    <label>Abilitato</label>
    <select id="pm_enabled">
      <option value="1">Si</option>
      <option value="0">No</option>
    </select>
  </div>
</div>

<div class="row2 pm-reset-center" style="margin-top:10px;">
  <div class="pm-reset-wrap">
    <label class="pm-reset-label" for="pm_reset_source">
      <input type="checkbox" id="pm_reset_source" />
      <span class="pm-reset-text"></span>
    </label>
  </div>
  <div></div>
</div>

            <div style="margin-top:12px; display:flex; gap:10px; flex-wrap:wrap;">
              <button class="primary" id="btn_pm_save_alarm">Salva</button>
              <button id="btn_pm_cancel">Annulla</button>
            </div>
          </details>
        </div>
      </section>


      <!-- CHAT -->
      <section class="section" id="sec_chat">
        <div class="card" id="chat_card">
          <h3>CHAT</h3>
          <div class="small" style="margin-bottom:8px;">Chat realtime tra utenti (max 200 messaggi, anti-spam 1 msg/sec).</div>

          <div id="chat_box" style="height:420px; overflow:auto; border:1px solid var(--border); border-radius:10px; padding:10px; background:var(--soft);"></div>

          <div style="display:flex; gap:8px; margin-top:10px;">
            <input id="chat_input" type="text" placeholder="Scrivi un messaggio..." style="flex:1;" />
            <button id="chat_send">Invia</button>
          </div>
          <div class="small" id="chat_status" style="margin-top:6px;"></div>
        </div>
      </section>

      <!-- LOG -->
      
<section class="section" id="sec_shifts">
  <div class="card">
    <div class="cardHead">
      <h3>Turni (configurabili)</h3>
      <span class="tag small">Solo superadmin può modificare</span>
    </div>
    <div class="small">Crea e gestisci i turni. Evita sovrapposizioni sugli stessi giorni.</div>
    <div class="sep"></div>

    <div class="row2">
      <div>
        <label>Nome turno</label>
        <input id="sh_name" placeholder="A / B / C" />
      </div>
      <div></div>
    </div>

    <div class="row2">
      <div>
        <label>Inizio</label>
        <input id="sh_start" type="time" />
      </div>
      <div>
        <label>Fine</label>
        <input id="sh_end" type="time" />
      </div>
    </div>

    <div style="margin-top:8px;">
      <div class="small" style="margin-bottom:6px;">Giorni attivi</div>
      <div class="tog" id="sh_days"></div>
    </div>

    <div style="margin-top:12px; display:flex; gap:10px; flex-wrap:wrap;">
      <button class="primary" id="btn_sh_save">Salva</button>
      <button id="btn_sh_clear">Nuovo</button>
    </div>

    <div class="errmsg" id="sh_err" style="display:none;"></div>

    <div class="sep"></div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Nome</th>
            <th>Inizio</th>
            <th>Fine</th>
            <th>Giorni</th>
            <th>Azioni</th>
          </tr>
        </thead>
        <tbody id="sh_tbl"></tbody>
      </table>
    </div>
  </div>
</section>

<section class="section" id="sec_log">
        <div class="card" id="log_card">
          <h3>LOG</h3>

          <div style="display:flex; gap:10px; align-items:center; flex-wrap:wrap; margin-bottom:10px;">
            <button id="btn_log_mode_audit" class="btn-active">Audit</button>
            <button id="btn_log_mode_prev">Allarmi Preventiva</button>
            <span class="small" id="log_mode_hint"></span>
          </div>

          <div style="display:flex; gap:10px; align-items:end; flex-wrap:wrap;">
            <div style="min-width:240px;">
              <label>Ricerca</label>
              <input id="log_q" placeholder="utente / azione / entità / dettaglio..." />
            </div>
            <div style="min-width:240px;">
              <label>Da (data/ora)</label>
              <input id="log_since" type="datetime-local" />
            </div>
            <div style="min-width:240px;">
              <label>A (data/ora)</label>
              <input id="log_until" type="datetime-local" />
            </div>
            <button id="btn_log_search" class="primary">Cerca</button>
            <button id="btn_reload_log">Ricarica</button>
            <div class="segmented" aria-label="Filtri rapidi log">
              <button id="btn_log_today" class="seg-btn">Oggi</button>
              <button id="btn_log_s1" class="seg-btn">1° turno (06-14)</button>
              <button id="btn_log_s2" class="seg-btn">2° turno (14-22)</button>
              <button id="btn_log_s3" class="seg-btn">3° turno (22-06)</button>
            </div>
            <span id="log_status" class="small"></span>
          </div>

          <div class="sep"></div>

          <div style="display:flex; gap:10px; align-items:center; flex-wrap:wrap;">
            <button id="btn_log_prev">◀ Prev</button>
            <button id="btn_log_next">Next ▶</button>
            <button id="btn_log_dl_csv">Scarica CSV</button>
            <button id="btn_log_dl_xlsx">Scarica XLSX</button>
            <span id="log_meta" class="small"></span>
          </div>

          <div class="table-wrap" id="wrap_audit">
            <div style="display:flex; gap:10px; align-items:center; flex-wrap:wrap; margin:8px 0;">
              <button id="btn_clear_audit_logs" class="danger" style="display:none;">Azzera log Audit</button>
              <span id="clear_audit_hint" class="small" style="display:none;">Solo superadmin</span>
            </div>
            <table style="min-width:1100px;">
              <thead>
                <tr>
                  <th>Data/Ora</th>
                  <th>Utente</th>
                  <th>Azione</th>
                  <th>Entità</th>
                  <th>Dettaglio</th>
                </tr>
              </thead>
              <tbody id="log_tbody"></tbody>
            </table>
          </div>

          <div class="table-wrap" id="wrap_prev" style="display:none;">
            <div style="display:flex; gap:10px; align-items:center; flex-wrap:wrap; margin:8px 0;">
              <button id="btn_clear_prev_logs" class="danger" style="display:none;">Azzera log Preventiva</button>
              <span id="clear_prev_hint" class="small" style="display:none;">Solo superadmin</span>
            </div>
            <table style="min-width:1100px;">
              <thead>
                <tr>
                  <th>Data/Ora</th>
                  <th>Utente</th>
                  <th>ID Allarme</th>
                  <th>PLC</th>
                  <th>Tag</th>
                  <th>Testo</th>
                </tr>
              </thead>
              <tbody id="prevlog_tbody"></tbody>
            </table>
          </div>

          <div class="small" style="margin-top:10px;">
            Retention: 365 giorni (pulizia automatica).
          </div>
        </div>
      </section>

    </div>
  </main>
</div>

<script>window.APP_CONFIG = {"poll_ms": __POLL_MS__};</script>
<script defer src="/static/js/api.js?v=6"></script>
<script defer src="/static/js/theme.js"></script>
<script defer src="/static/js/nav.js"></script>
<script defer src="/static/js/auth.js?v=4"></script>
<script defer src="/static/js/live.js"></script>
<script defer src="/static/js/config.js?v=4"></script>
<script defer src="/static/js/users.js?v=4"></script>
<script defer src="/static/js/log.js?v=3"></script>
<script defer src="/static/js/preventive.js"></script>
<script defer src="/static/js/machines.js?v=1"></script>
<script defer src="/static/js/shifts.js?v=1"></script>
<script defer src="/static/js/chat.js?v=8"></script>
<script defer src="/static/js/app.js?v=4"></script>

  <div id="toastHost" class="toast-host"></div>
</body>
</html>
"""

def render_ui(poll_ms: int) -> str:
    return _HTML.replace("__POLL_MS__", str(int(poll_ms)))
