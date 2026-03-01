from __future__ import annotations

import time
from typing import Any, Dict

from .db import (
    get_preventive_alarm_state,
    set_preventive_alarm_active,
    clear_preventive_alarm,
    list_active_preventive_alarms,
)
from .runtime import write_value
from .preventive_store import load_store


# ---------------------------------------------------------------------------
# Trigger state (in-memory)
# ---------------------------------------------------------------------------
# NOTE:
# - I contatori spesso "saltano" un valore (es. da 99999 a 100001). Se usiamo
#   solo == rischiamo di non attivare mai l'allarme.
# - Dopo un reset, se il contatore resta >= soglia, l'allarme si riattiverebbe
#   immediatamente. Per UX corretta, l'allarme deve ri-armarsi solo quando il
#   valore torna sotto la soglia almeno una volta.
#
# Quindi usiamo:
#   trigger: (cur >= soglia) AND (prev < soglia)
# e una soppressione post-reset finché (cur < soglia).

_last_values: dict[str, int] = {}
_suppressed_until_below: dict[str, int] = {}


def _now_sql() -> str:
    # sqlite datetime('now') è UTC, ma per coerenza usiamo UTC qui.
    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())


def _set_plc_alarm_output(*, plc_id: str, on: bool) -> None:
    """Accende/spegne il bit/word unica di preventiva per PLC."""
    store = load_store()
    entry = (store or {}).get(plc_id) or {}
    out = (entry.get("alarm_output") or {})
    var = str(out.get("var") or "").strip()
    if not var:
        return
    try:
        on_v = int(out.get("on_value", 1))
        off_v = int(out.get("off_value", 0))
        write_value(plc_id, var, on_v if on else off_v)
    except Exception:
        pass


def process_preventive_alarms(snapshot: Dict[str, Any]) -> Dict[str, Any]:
    """Valuta allarmi preventiva e ritorna payload da includere nello snapshot WS.

    Regole:
    - Trigger quando value == trigger_value
    - Latching: resta attivo finché non viene resettato via API
    - Per ogni PLC esiste UNA sola uscita (bit/word) che si accende se *qualunque*
      allarme preventiva di quel PLC è attivo.
    """

    values: Dict[str, Any] = (snapshot or {}).get("values") or {}
    now_ts = _now_sql()

    store = load_store()

    for plc_id, entry in (store or {}).items():
        alarms = (entry.get("alarms") or [])
        if not alarms:
            continue

        for a in alarms:
            if not isinstance(a, dict) or not a.get("enabled", True):
                continue

            source_var = str(a.get("source_var") or "").strip()
            if not source_var:
                continue

            key = f"{plc_id}.{source_var}"
            cur = values.get(key, {}).get("value")
            if cur is None:
                continue

            alarm_id = str(a.get("id") or "").strip()
            if not alarm_id:
                continue

            st = get_preventive_alarm_state(alarm_id)
            is_active = bool(st and int(st.get("is_active", 0)) == 1)

            # Latching: se è già attivo non fare nulla
            if is_active:
                continue

            try:
                trig = int(a.get("trigger_value"))

                # soppressione dopo reset: ri-arma solo quando torna sotto soglia
                if alarm_id in _suppressed_until_below:
                    if int(cur) < int(_suppressed_until_below[alarm_id]):
                        _suppressed_until_below.pop(alarm_id, None)
                    else:
                        _last_values[key] = int(cur)
                        continue

                prev = _last_values.get(key)
                _last_values[key] = int(cur)

                # Trigger robusto su superamento soglia
                if int(cur) >= trig and (prev is None or int(prev) < trig):
                    # salva stato attivo
                    set_preventive_alarm_active(
                        alarm_id=alarm_id,
                        plc_id=str(plc_id),
                        source_var=source_var,
                        trigger_value=trig,
                        current_value=int(cur),
                        text=str(a.get("text") or ""),
                        tag=str(a.get("tag") or "maintenance"),
                        first_ts=now_ts,
                    )

                    # accendi uscita unica PLC (front)
                    _set_plc_alarm_output(plc_id=str(plc_id), on=True)
            except Exception:
                continue

    active = list_active_preventive_alarms(limit=500)
    return {"active": active}


def reset_preventive_alarm(*, alarm_id: str, username: str) -> None:
    """Reset (ACK) di un allarme preventiva.

    - marca l'allarme come non attivo
    - inserisce una riga nel log reset (db funzione chiamata da clear_...)
    - se era l'ultimo allarme attivo di quel PLC, spegne l'uscita unica PLC
    """

    st = get_preventive_alarm_state(alarm_id)
    plc_id = (st or {}).get("plc_id")
    if not plc_id:
        raise ValueError("Allarme non trovato")
    # Opzionale: al reset possiamo anche azzerare la variabile contatore (source_var),
    # ma SOLO se l'allarme è configurato con reset_source_on_ack=true.
    # Default: NON resettare (richiesta UX).
    do_reset_source = False
    try:
        store = load_store()
        for _plc_id, _entry in (store or {}).items():
            for _a in (_entry.get("alarms") or []):
                if isinstance(_a, dict) and str(_a.get("id")) == str(alarm_id):
                    do_reset_source = bool(_a.get("reset_source_on_ack", False))
                    break
            if do_reset_source:
                break
    except Exception:
        do_reset_source = False

    if do_reset_source:
        try:
            source_var = str((st or {}).get("source_var") or "").strip()
            if source_var:
                write_value(str(plc_id), source_var, 0)
        except Exception:
            pass

    # Prima di spegnere, prendi soglia per evitare ri-trigger immediato

    trig = None
    try:
        trig = int((st or {}).get("trigger_value") or 0)
    except Exception:
        trig = None

    clear_preventive_alarm(alarm_id=alarm_id, username=username)

    # sopprimi re-trigger finché il contatore non torna sotto soglia
    if trig and trig > 0:
        _suppressed_until_below[alarm_id] = trig

    # se non ci sono più allarmi attivi per quel PLC => spegni uscita
    try:
        active = list_active_preventive_alarms(limit=2000) or []
        still_active = any(str(x.get("plc_id")) == str(plc_id) and int(x.get("is_active", 0)) == 1 for x in active)
        if not still_active:
            _set_plc_alarm_output(plc_id=plc_id, on=False)
    except Exception:
        pass
