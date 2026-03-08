from __future__ import annotations

import asyncio
import json
import time

from fastapi import Depends, FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core.models import Config
from core.storage import load_config, save_config
from core import live
import core.auth as auth_mod
from core.runtime import write_value

from core.db import (
    init_db,
    get_user,
    user_count_active,
    list_users,
    add_audit_log,
    list_audit_logs,
    list_preventive_alarm_resets,
    list_active_preventive_alarms,
    cleanup_audit_logs,
    clear_all_logs,
    clear_audit_logs,
    clear_preventive_logs,
    delete_user,
    add_chat_message,
    list_chat_messages,
    list_shifts,
    upsert_shift,
    delete_shift,
    validate_shifts_no_overlap)
from core.auth import verify_password, issue_token, require_role, create_or_update_user, get_current_user
from core.preventive_alarms import reset_preventive_alarm
from core.preventive_store import (
    list_plc_entries,
    set_plc_output,
    upsert_alarm,
    delete_alarm)
from web.ui import render_ui


from io import BytesIO
import csv
from fastapi.responses import StreamingResponse
from openpyxl import Workbook


POLL_INTERVAL_MS = 500
live.POLL_INTERVAL_MS = POLL_INTERVAL_MS

app = FastAPI(title="Supervisore - Modulare")


class ShiftIn(BaseModel):
    name: str
    start_time: str  # HH:MM
    end_time: str    # HH:MM
    days_mask: int


async def _broadcast_event(name: str) -> None:
    """Invia un evento leggero su WS per refresh tabelle (debounced lato client)."""
    try:
        await live.broadcast_json({"type": "event", "event": str(name)})
    except Exception:
        pass



# Static assets (CSS/JS)
from pathlib import Path
app.mount("/static", StaticFiles(directory=str((Path(__file__).parent / "web" / "static").resolve())), name="static")


@app.middleware("http")
async def no_cache_static(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
    return response

async def _daily_log_cleanup_task() -> None:
    # pulizia 1 volta al giorno (retention 365 gg)
    while True:
        try:
            await asyncio.to_thread(cleanup_audit_logs,
    clear_all_logs, 365)
        except Exception:
            pass
        await asyncio.sleep(24 * 3600)


# ------------------------------------------------------------
# STARTUP
# ------------------------------------------------------------
@app.on_event("startup")
async def on_startup() -> None:
    init_db()

    # pulizia log all'avvio
    try:
        await asyncio.to_thread(cleanup_audit_logs,
    clear_all_logs, 365)
    except Exception:
        pass

    # pulizia log giornaliera
    try:
        asyncio.create_task(_daily_log_cleanup_task())
    except Exception:
        pass

    if live.poller_task is None:
        live.poller_task = asyncio.create_task(live.poller_loop())



# ------------------------------------------------------------
# UI
# ------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
def page():
    return HTMLResponse(render_ui(POLL_INTERVAL_MS))


# ------------------------------------------------------------
# AUTH API (SQLite)
# ------------------------------------------------------------
class LoginReq(BaseModel):
    username: str
    password: str


class CredReq(BaseModel):
    """Credenziali usate SOLO per azioni critiche (es. reset preventiva).

    Nota: non rilascia token e non scrive log di LOGIN.
    """

    username: str
    password: str


@app.post("/api/login")
async def api_login(payload: LoginReq):
    cfg = load_config()
    init_db()

    if not cfg.auth.enabled:
        raise HTTPException(status_code=400, detail="Auth disabilitata nel config.")

    if user_count_active() == 0:
        raise HTTPException(
            status_code=400,
            detail="Nessun utente presente. Crea il primo utente via /api/users (bootstrap).")

    username = (payload.username or "").strip()
    u = get_user(username)

    # utente inesistente o disattivato
    if not u or int(u.get("is_active", 0)) != 1:
        try:
            add_audit_log(username=username or "-", action="LOGIN_FAIL", entity="auth", detail="Utente inesistente o disattivato")
        except Exception:
            pass
        await _broadcast_event("auditlog_changed")
        raise HTTPException(status_code=401, detail="Credenziali non valide")

    # password errata
    if not verify_password(payload.password, u["password_hash"]):
        try:
            add_audit_log(username=u["username"], action="LOGIN_FAIL", entity="auth", detail="Password errata")
        except Exception:
            pass
        await _broadcast_event("auditlog_changed")
        raise HTTPException(status_code=401, detail="Credenziali non valide")

    # login OK
    try:
        add_audit_log(username=u["username"], action="LOGIN", entity="auth", detail="Login riuscito")
    except Exception:
        pass
    await _broadcast_event("auditlog_changed")

    token = issue_token(cfg.auth.secret_key, username=u["username"], role=u["role"])
    return {"access_token": token, "token_type": "bearer", "role": u["role"]}


@app.post("/api/logout")
async def api_logout(reason: str = Query("manual"), user=Depends(require_role("viewer"))):
    """
    Registra logout nel log (manuale o automatico idle) e restituisce ok.
    reason: manual | idle
    """
    now = int(time.time())
    iat = int(getattr(user, "iat", 0) or 0)
    dur = max(0, now - iat) if iat else 0

    h = dur // 3600
    m = (dur % 3600) // 60
    s = dur % 60
    dur_s = f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:d}:{s:02d}"

    r = (reason or "manual").lower().strip()
    if r == "idle":
        detail = f"Logout automatico (idle). Durata sessione: {dur_s}"
    else:
        detail = f"Logout manuale. Durata sessione: {dur_s}"

    try:
        add_audit_log(username=user.username, action="LOGOUT", entity="auth", detail=detail)
    except Exception:
        pass

    await _broadcast_event("auditlog_changed")
    return {"ok": True}


class UserUpsertReq(BaseModel):
    username: str
    password: str | None = None   # opzionale (se None o "" non cambia password)
    role: str = "viewer"          # viewer/operator/maintenance/admin
    is_active: int = 1
    idle_timeout_minutes: int | None = None  # 0 o None = disabilitato


@app.get("/api/users")
def api_users_list(_=Depends(require_role("admin"))):
    return {"users": list_users()}


@app.post("/api/users")
async def api_users_upsert(payload: UserUpsertReq, user=Depends(require_role("admin"))):
    if payload.role not in ("viewer", "operator", "maintenance", "admin", "superadmin"):
        raise HTTPException(status_code=400, detail="Non hai permessi per questa modifica")

    # Solo superadmin può creare/promuovere superadmin
    if payload.role == "superadmin" and getattr(user, "role", "") != "superadmin":
        raise HTTPException(status_code=403, detail="Solo superadmin può creare o promuovere un superadmin")

    # Se l'utente target è superadmin, solo un superadmin può modificarlo
    target_existing = get_user(payload.username)
    if target_existing and str(target_existing.get("role") or "") == "superadmin" and getattr(user, "role", "") != "superadmin":
        raise HTTPException(status_code=403, detail="Solo superadmin può modificare un superadmin")

    if payload.is_active not in (0, 1):
        raise HTTPException(status_code=400, detail="is_active deve essere 0 o 1")

    init_db()
    existed = bool(get_user(payload.username))

    # idle timeout per utente: None = lascia invariato; 0 = disabilita
    idle_val = payload.idle_timeout_minutes
    if idle_val is not None and int(idle_val) < 0:
        raise HTTPException(status_code=400, detail="idle_timeout_minutes deve essere >= 0")

    create_or_update_user(
        username=payload.username,
        password=payload.password,
        role=payload.role,
        is_active=int(payload.is_active),
        idle_timeout_minutes=(None if idle_val is None else int(idle_val)))

    try:
        add_audit_log(
            username=user.username,
            action="USER_UPSERT",
            entity="user",
            detail=f"{'UPDATE' if existed else 'CREATE'} username={payload.username} role={payload.role} active={payload.is_active}")
    except Exception:
        pass

    await _broadcast_event("users_changed")
    await _broadcast_event("auditlog_changed")
    return {"ok": True}




@app.delete("/api/users/{username}")
async def api_users_delete(username: str, user=Depends(require_role("admin"))):
    # blocca eliminazione di se stessi (evita lockout)
    if username == user.username:
        raise HTTPException(status_code=400, detail="Non puoi eliminare il tuo utente.")
    # Solo superadmin può eliminare un superadmin
    target = get_user(username)
    if target and str(target.get("role") or "") == "superadmin" and getattr(user, "role", "") != "superadmin":
        raise HTTPException(status_code=403, detail="Solo superadmin può eliminare un superadmin")

    try:
        ok = delete_user(username)
        if not ok:
            raise HTTPException(status_code=404, detail="Utente non trovato")

        try:
            add_audit_log(username=user.username, action="USER_DELETE", entity=username, detail="Utente eliminato")
        except Exception:
            pass

        await _broadcast_event("users_changed")
        await _broadcast_event("auditlog_changed")
        return {"ok": True}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))



@app.get("/api/me")
def api_me(user=Depends(get_current_user)):
    cfg = load_config()

    if not cfg.auth.enabled:
        return {"auth_enabled": False, "username": None, "role": None}

    if user is None:
        return {"auth_enabled": True, "username": None, "role": None}

    # include per-user idle timeout so the frontend can start the idle timer
    try:
        u = get_user(user.username) or {}
        idle = u.get("idle_timeout_minutes", 0)
    except Exception:
        idle = 0

    return {
        "auth_enabled": True,
        "username": user.username,
        "role": user.role,
        "idle_timeout_minutes": idle,
    }


# ------------------------------------------------------------
# CONFIG API (admin only)
# ------------------------------------------------------------
@app.get("/api/config")
def api_get_config(_=Depends(require_role("admin"))):
    cfg = load_config()
    data = cfg.model_dump(mode="json")  # fix IPv4Address serialization
    return JSONResponse(data)


# ------------------------------------------------------------
# MACHINES API (admin only)
# ------------------------------------------------------------
@app.get("/api/machines")
def api_get_machines(_=Depends(require_role("admin"))):
    cfg = load_config()
    return {"machines": [m.model_dump(mode="json") for m in (cfg.machines or [])]}


@app.post("/api/machines")
async def api_set_machines(payload: dict, user=Depends(require_role("admin"))):
    """Aggiorna SOLO la sezione machines mantenendo la configurazione PLC."""
    try:
        machines = payload.get("machines")
        if machines is None:
            raise ValueError("Payload deve contenere 'machines'")

        cfg = load_config()
        data = cfg.model_dump(mode="json")
        data["machines"] = machines

        new_cfg = Config.model_validate(data)
        save_config(new_cfg)

        try:
            add_audit_log(username=user.username, action="MACHINES_SAVE", entity="machines", detail="Configurazione macchine salvata")
        except Exception:
            pass

        await _broadcast_event("config_changed")
        await _broadcast_event("auditlog_changed")
        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))





@app.get("/api/shifts")
def api_list_shifts(_user=Depends(auth_mod.require_role("viewer"))):
    return {"shifts": list_shifts()}


@app.post("/api/shifts")
def api_create_shift(body: ShiftIn, user=Depends(auth_mod.require_role("superadmin"))):
    current = list_shifts()
    new_list = current + [body.model_dump()]
    ok, msg = validate_shifts_no_overlap(new_list)
    if not ok:
        raise HTTPException(status_code=400, detail=msg or "Turni sovrapposti")

    new_id = upsert_shift(
        shift_id=None,
        name=body.name.strip(),
        start_time=body.start_time,
        end_time=body.end_time,
        days_mask=body.days_mask,
    )
    add_audit_log(
        username=getattr(user, "username", None),
        action="SHIFT_CREATE",
        entity="shift_def",
        detail=json.dumps({"id": new_id, **body.model_dump()}),
    )
    return {"ok": True, "id": new_id}


@app.put("/api/shifts/{shift_id}")
def api_update_shift(shift_id: int, body: ShiftIn, user=Depends(auth_mod.require_role("superadmin"))):
    current = [s for s in list_shifts() if int(s["id"]) != int(shift_id)]
    new_list = current + [dict(id=int(shift_id), **body.model_dump())]
    ok, msg = validate_shifts_no_overlap(new_list)
    if not ok:
        raise HTTPException(status_code=400, detail=msg or "Turni sovrapposti")

    upsert_shift(
        shift_id=int(shift_id),
        name=body.name.strip(),
        start_time=body.start_time,
        end_time=body.end_time,
        days_mask=body.days_mask,
    )
    add_audit_log(
        username=getattr(user, "username", None),
        action="SHIFT_UPDATE",
        entity="shift_def",
        detail=json.dumps({"id": int(shift_id), **body.model_dump()}),
    )
    return {"ok": True}


@app.delete("/api/shifts/{shift_id}")
def api_delete_shift(shift_id: int, user=Depends(auth_mod.require_role("superadmin"))):
    delete_shift(shift_id=int(shift_id))
    add_audit_log(
        username=getattr(user, "username", None),
        action="SHIFT_DELETE",
        entity="shift_def",
        detail=json.dumps({"id": int(shift_id)}),
    )
    return {"ok": True}




@app.post("/api/config")
async def api_set_config(payload: dict, user=Depends(require_role("admin"))):
    try:
        cfg = Config.model_validate(payload)
        save_config(cfg)

        try:
            add_audit_log(username=user.username, action="CONFIG_SAVE", entity="config", detail="Config salvata")
        except Exception:
            pass

        await _broadcast_event("config_changed")
        await _broadcast_event("auditlog_changed")
        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
# ------------------------------------------------------------
# WRITE API

# ------------------------------------------------------------
# WRITE API (operator+)
# ------------------------------------------------------------
class WriteReq(BaseModel):
    plc_id: str
    var_name: str
    value: object


@app.post("/api/write")
def api_write(payload: WriteReq, user=Depends(require_role("operator"))):
    try:
        write_value(payload.plc_id, payload.var_name, payload.value)

        # LOG write
        try:
            add_audit_log(
                username=user.username,
                action="VAR_WRITE",
                entity=f"{payload.plc_id}.{payload.var_name}",
                detail=f"value={payload.value}")
        except Exception:
            pass

        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


# ------------------------------------------------------------
# PLC META (operator+)
# ------------------------------------------------------------


@app.get("/api/plcs/meta")
def api_plcs_meta(user=Depends(require_role("operator"))):
    """Ritorna metadati PLC e dm_fields (per UI gestione allarmi preventiva)."""
    cfg = load_config()
    items = []
    for plc in (cfg.plcs or []):
        items.append(
            {
                "id": plc.id,
                "dm_fields": [
                    {
                        "name": f.name,
                        "data_type": f.data_type,
                        "access": f.access,
                        "dm": f.dm,
                    }
                    for f in (plc.dm_fields or [])
                ],
            }
        )
    return {"plcs": items}


# ✅ SOLUZIONE 1: GET compatibile (querystring) come V1
@app.get("/api/write")
def api_write_get(
    plc_id: str = Query(...),
    name: str = Query(...),
    value: str = Query(...),
    user=Depends(require_role("operator"))):
    try:
        write_value(plc_id, name, value)

        # LOG write
        try:
            add_audit_log(
                username=user.username,
                action="VAR_WRITE",
                entity=f"{plc_id}.{name}",
                detail=f"value={value}")
        except Exception:
            pass

        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


# ------------------------------------------------------------
# LOG API (admin)
# ------------------------------------------------------------
@app.get("/api/logs")
def api_logs(
    limit: int = 200,
    offset: int = 0,
    q: str | None = None,
    since: str | None = None,
    until: str | None = None,
    _=Depends(require_role("admin"))):
    try:
        def _norm_dt(s: str | None) -> str | None:
            if not s:
                return None
            v = str(s).strip()
            if not v:
                return None
            # supporta input HTML datetime-local: YYYY-MM-DDTHH:MM
            v = v.replace("T", " ")
            # se manca i secondi, aggiungi :00
            if len(v) == 16:  # YYYY-MM-DD HH:MM
                v = v + ":00"
            return v

        return list_audit_logs(
            limit=limit,
            offset=offset,
            q=q,
            since_ts=_norm_dt(since),
            until_ts=_norm_dt(until))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/logs/clear")
async def api_logs_clear(user=Depends(require_role("superadmin"))):
    """Azzera completamente i log (audit + reset preventiva). Solo superadmin."""
    try:
        init_db()
        counts = clear_all_logs()
        # Il primo log dopo azzeramento deve essere questo
        add_audit_log(username=user.username, action="LOGS_CLEARED", entity="*", detail=f"Log azzerati completamente da {user.username}")
        try:
            await _broadcast_event("auditlog_changed")
            await _broadcast_event("prevmanage_changed")
        except Exception:
            pass
        return {"ok": True, **counts}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))





@app.post("/api/logs/audit/clear")
async def api_audit_logs_clear(user=Depends(require_role("superadmin"))):
    """Azzera solo i log Audit. Solo superadmin."""
    try:
        init_db()
        counts = clear_audit_logs(username=user.username)
        try:
            await _broadcast_event("auditlog_changed")
        except Exception:
            pass
        return {"ok": True, **counts}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/preventive/logs/clear")
async def api_preventive_logs_clear(user=Depends(require_role("superadmin"))):
    """Azzera solo il log Allarmi Preventiva. Solo superadmin."""
    try:
        init_db()
        counts = clear_preventive_logs(username=user.username)
        try:
            await _broadcast_event("auditlog_changed")
        except Exception:
            pass
        return {"ok": True, **counts}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


# ------------------------------------------------------------
# PREVENTIVE ALARMS API
# ------------------------------------------------------------


@app.get("/api/preventive/active")
def api_prev_active():
    """Lista allarmi preventiva attivi (visibile a tutti)."""
    try:
        init_db()
        return {"items": list_active_preventive_alarms(limit=500)}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))



@app.post("/api/preventive/{alarm_id}/reset")
def api_prev_reset(
    alarm_id: str,
    user=Depends(require_role("operator"))):
    """Reset (ACK) di un allarme preventiva. Richiede login (operator/maintenance/admin)."""
    try:
        init_db()
        reset_preventive_alarm(alarm_id=alarm_id, username=user.username)
        add_audit_log(username=user.username, action="PREV_ALARM_RESET", entity=alarm_id, detail="Reset preventiva")
        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))



@app.post("/api/preventive/{alarm_id}/reset_with_creds")
def api_prev_reset_with_creds(alarm_id: str, payload: CredReq):
    """Reset (ACK) di un allarme preventiva con credenziali inserite al momento.

    Requisito UX:
    - Deve chiedere sempre le credenziali anche se già loggato.
    - Le credenziali NON devono effettuare /api/login (quindi niente token, niente log LOGIN).
    """

    try:
        init_db()
        u = get_user(payload.username)
        if not u or int(u.get("is_active", 0)) != 1:
            raise HTTPException(status_code=401, detail="Credenziali non valide")
        if not verify_password(payload.password, u["password_hash"]):
            raise HTTPException(status_code=401, detail="Credenziali non valide")

        role = auth_mod.normalize_role(str(u.get("role") or "viewer"))
        if role not in ("operator", "maintenance", "admin", "superadmin"):
            raise HTTPException(status_code=403, detail="Permessi insufficienti")

        reset_preventive_alarm(alarm_id=alarm_id, username=u["username"])
        try:
            add_audit_log(username=u["username"], action="PREV_ALARM_RESET", entity=alarm_id, detail="Reset preventiva")
        except Exception:
            pass
        return {"ok": True}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))



@app.get("/api/preventive/logs")
def api_prev_logs(
    limit: int = 200,
    offset: int = 0,
    q: str | None = None,
    since: str | None = None,
    until: str | None = None,
    _=Depends(require_role("operator"))):
    """Log reset allarmi preventiva (operator/maintenance/admin)."""
    try:
        def _norm_dt(s: str | None) -> str | None:
            if not s:
                return None
            v = str(s).strip()
            if not v:
                return None
            v = v.replace("T", " ")
            if len(v) == 16:
                v = v + ":00"
            return v

        return list_preventive_alarm_resets(
            limit=limit,
            offset=offset,
            q=q,
            since_ts=_norm_dt(since),
            until_ts=_norm_dt(until))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


# ------------------------------------------------------------
# PREVENTIVE ALARMS CONFIG (CRUD) - operator+ (admin/operator/maintenance)
# ------------------------------------------------------------


@app.get("/api/preventive/config")
def api_prev_config(user=Depends(require_role("operator"))):
    """Ritorna configurazione allarmi preventiva per PLC (da file JSON)."""
    try:
        return {"plcs": list_plc_entries()}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


class PrevOutputReq(BaseModel):
    var: str
    on_value: int = 1
    off_value: int = 0


@app.post("/api/preventive/config/{plc_id}/output")
async def api_prev_set_output(plc_id: str, payload: PrevOutputReq, user=Depends(require_role("operator"))):
    try:
        set_plc_output(plc_id, var=payload.var, on_value=payload.on_value, off_value=payload.off_value)
        try:
            add_audit_log(username=user.username, action="PREV_OUTPUT_SET", entity=plc_id, detail=f"var={payload.var}")
        except Exception:
            pass

        await _broadcast_event("prevmanage_changed")
        await _broadcast_event("auditlog_changed")
        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
class PrevAlarmReq(BaseModel):
    id: str
    source_var: str
    trigger_value: int
    text: str
    tag: str = "maintenance"  # maintenance|production
    enabled: bool = True


    reset_source_on_ack: bool = False
@app.post("/api/preventive/config/{plc_id}/alarms")
async def api_prev_alarm_upsert(plc_id: str, payload: PrevAlarmReq, user=Depends(require_role("operator"))):
    """Crea o aggiorna un allarme preventiva per PLC."""
    try:
        out = upsert_alarm(plc_id, payload.model_dump())
        try:
            add_audit_log(username=user.username, action="PREV_ALARM_UPSERT", entity=out.get("id"), detail=f"plc={plc_id}")
        except Exception:
            pass

        await _broadcast_event("prevmanage_changed")
        await _broadcast_event("auditlog_changed")
        return {"ok": True, "alarm": out}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))



@app.delete("/api/preventive/config/{plc_id}/alarms/{alarm_id}")
async def api_prev_alarm_delete(plc_id: str, alarm_id: str, user=Depends(require_role("operator"))):
    """Elimina un allarme preventiva (admin/operator/maintenance)."""
    try:
        delete_alarm(plc_id, alarm_id)
        try:
            add_audit_log(username=user.username, action="PREV_ALARM_DELETE", entity=alarm_id, detail=f"plc={plc_id}")
        except Exception:
            pass

        await _broadcast_event("prevmanage_changed")
        await _broadcast_event("auditlog_changed")
        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
# ------------------------------------------------------------
# EXPORT LOGS (CSV / XLSX)

# ------------------------------------------------------------
# EXPORT LOGS (CSV / XLSX)
# ------------------------------------------------------------


def _norm_dt(s: str | None) -> str | None:
    if not s:
        return None
    v = str(s).strip()
    if not v:
        return None
    v = v.replace("T", " ")
    if len(v) == 16:
        v = v + ":00"
    return v


@app.get("/api/logs/export")
def api_logs_export(
    fmt: str = Query("csv"),
    q: str | None = None,
    since: str | None = None,
    until: str | None = None,
    _=Depends(require_role("admin"))):
    """Esporta Audit logs filtrati in CSV o XLSX (admin)."""
    data = list_audit_logs(limit=50000, offset=0, q=q, since_ts=_norm_dt(since), until_ts=_norm_dt(until))
    items = data.get("items") or []

    fmt = (fmt or "csv").lower().strip()
    if fmt not in ("csv", "xlsx", "xls"):
        raise HTTPException(status_code=400, detail="fmt deve essere csv o xlsx")

    if fmt == "csv":
        def gen():
            out = BytesIO()
            out.write("ts;username;action;entity;detail\n".encode("utf-8"))
            for r in items:
                row = [r.get("ts", ""), r.get("username", ""), r.get("action", ""), r.get("entity", ""), r.get("detail", "")]
                # csv con ; e escape semplice
                line = ";".join([str(x).replace("\n", " ").replace(";", ",") for x in row]) + "\n"
                out.write(line.encode("utf-8"))
            out.seek(0)
            yield from out

        headers = {"Content-Disposition": "attachment; filename=audit_logs.csv"}
        return StreamingResponse(gen(), media_type="text/csv; charset=utf-8", headers=headers)

    wb = Workbook()
    ws = wb.active
    ws.title = "audit_logs"
    ws.append(["ts", "username", "action", "entity", "detail"])
    for r in items:
        ws.append([r.get("ts", ""), r.get("username", ""), r.get("action", ""), r.get("entity", ""), r.get("detail", "")])
    bio = BytesIO()
    wb.save(bio)
    bio.seek(0)
    headers = {"Content-Disposition": "attachment; filename=audit_logs.xlsx"}
    return StreamingResponse(bio, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers=headers)



@app.get("/api/preventive/logs/export")
def api_prev_logs_export(
    fmt: str = Query("csv"),
    q: str | None = None,
    since: str | None = None,
    until: str | None = None,
    _=Depends(require_role("operator"))):
    """Esporta log reset preventiva filtrati in CSV o XLSX (operator+)."""
    data = list_preventive_alarm_resets(limit=50000, offset=0, q=q, since_ts=_norm_dt(since), until_ts=_norm_dt(until))
    items = data.get("items") or []

    fmt = (fmt or "csv").lower().strip()
    if fmt not in ("csv", "xlsx", "xls"):
        raise HTTPException(status_code=400, detail="fmt deve essere csv o xlsx")

    if fmt == "csv":
        def gen():
            out = BytesIO()
            out.write("ts;username;alarm_id;plc_id;tag;text\n".encode("utf-8"))
            for r in items:
                row = [r.get("ts", ""), r.get("username", ""), r.get("alarm_id", ""), r.get("plc_id", ""), r.get("tag", ""), r.get("text", "")]
                line = ";".join([str(x).replace("\n", " ").replace(";", ",") for x in row]) + "\n"
                out.write(line.encode("utf-8"))
            out.seek(0)
            yield from out

        headers = {"Content-Disposition": "attachment; filename=preventive_alarm_logs.csv"}
        return StreamingResponse(gen(), media_type="text/csv; charset=utf-8", headers=headers)

    wb = Workbook()
    ws = wb.active
    ws.title = "preventive_alarm_logs"
    ws.append(["ts", "username", "alarm_id", "plc_id", "tag", "text"])
    for r in items:
        ws.append([r.get("ts", ""), r.get("username", ""), r.get("alarm_id", ""), r.get("plc_id", ""), r.get("tag", ""), r.get("text", "")])
    bio = BytesIO()
    wb.save(bio)
    bio.seek(0)
    headers = {"Content-Disposition": "attachment; filename=preventive_alarm_logs.xlsx"}
    return StreamingResponse(bio, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers=headers)


# ------------------------------------------------------------
# LIVE WEBSOCKET
# ------------------------------------------------------------

# ------------------------------------------------------------
# CHAT (WebSocket)
# ------------------------------------------------------------
_chat_clients: set[WebSocket] = set()
_chat_last_sent: dict[str, float] = {}

def _ws_get_token(ws: WebSocket) -> str:
    # token via query ?token=... (usiamo sessionStorage/localStorage sul client)
    try:
        return (ws.query_params.get("token") or "").strip()
    except Exception:
        return ""

async def _chat_broadcast(payload: dict) -> None:
    dead = []
    for c in list(_chat_clients):
        try:
            await c.send_json(payload)
        except Exception:
            dead.append(c)
    for c in dead:
        try:
            _chat_clients.discard(c)
        except Exception:
            pass

@app.websocket("/ws/chat")
async def ws_chat(ws: WebSocket):
    await ws.accept()

    cfg = load_config()
    init_db()

    # Auth: se auth è abilitata, richiedi token
    user = None
    if cfg.auth.enabled:
        tok = _ws_get_token(ws)
        tok = (tok or "").strip().strip('"').strip("'")
        if tok.lower().startswith("bearer "):
            tok = tok[7:].strip()
        if not tok:
            await ws.close(code=1008, reason="token_missing")
            return
        try:
            payload = auth_mod.decode_token(cfg.auth.secret_key, tok)
            username = str(payload.get("sub") or "")
            role = str(payload.get("role") or "viewer")
            if not username:
                await ws.close(code=1008, reason="username_missing")
                return
            u = get_user(username)
            if not u or int(u.get("is_active", 0)) != 1:
                await ws.close(code=1008, reason=f"user_inactive:{username}")
                return
            user = {"username": username, "role": role}
        except Exception as e:
            try:
                detail = getattr(e, "detail", str(e))
            except Exception:
                detail = str(e)
            print(f"[CHAT] token invalid: {detail}")
            await ws.close(code=1008, reason=f"token_invalid:{detail}")
            return
    else:
        # auth disabilitata: utente anonimo
        user = {"username": "anon", "role": "admin"}

    _chat_clients.add(ws)

    # invia history (ultimi 200)
    try:
        hist = list_chat_messages(200)
        await ws.send_json({"type": "history", "messages": hist})
    except Exception:
        pass

    try:
        while True:
            msg = await ws.receive_json()
            if not isinstance(msg, dict):
                continue
            text = str(msg.get("text") or "").strip()
            if not text:
                continue
            # limita lunghezza
            if len(text) > 500:
                text = text[:500]

            # rate limit: 1 msg/sec per utente
            import time as _time
            un = str(user.get("username") or "anon")
            now = float(_time.time())
            last = float(_chat_last_sent.get(un) or 0.0)
            if now - last < 1.0:
                continue
            _chat_last_sent[un] = now

            # salva e broadcast
            try:
                add_chat_message(un, text)
            except Exception:
                pass

            payload = {"type": "chat", "ts": __import__("datetime").datetime.now().isoformat(timespec="seconds"), "username": un, "message": text}
            await _chat_broadcast(payload)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
        try:
            _chat_clients.discard(ws)
        except Exception:
            pass


@app.websocket("/ws/live")
async def ws_live(ws: WebSocket):
    await ws.accept()

    async with live.ws_lock:
        live.ws_clients.add(ws)

    async with live.snapshot_lock:
        snap = live.latest_snapshot

    try:
        await ws.send_text(json.dumps(snap, ensure_ascii=False))
    except Exception:
        pass

    try:
        while True:
            await asyncio.sleep(60)
    except WebSocketDisconnect:
        pass
        async with live.ws_lock:
            live.ws_clients.discard(ws)