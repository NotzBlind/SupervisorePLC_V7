from __future__ import annotations

import time
import threading
from typing import Any, Dict

from .convert import (
    words_to_float32,
    words_to_uint32,
    uint32_to_int32,
    words_to_int16,
    uint32_to_words,
    float32_to_words,
)
from .fins_client import FinsUdpClient
from .models import Config, DmField
from .storage import load_config

FINS_TIMEOUT_S = 3.0

# ---------------------------------------------------------------------------
# Concorrenza FINS
#
# Se la UI fa polling (snapshot/WS) mentre un operatore scrive, il PLC Omron
# può non rispondere a uno dei due pacchetti -> socket.timeout.
# Serializziamo tutte le operazioni FINS per PLC con un lock dedicato.
# ---------------------------------------------------------------------------
_PLC_LOCKS: Dict[str, threading.Lock] = {}


def _plc_lock(plc_id: str) -> threading.Lock:
    lk = _PLC_LOCKS.get(plc_id)
    if lk is None:
        lk = threading.Lock()
        _PLC_LOCKS[plc_id] = lk
    return lk


def _client_from_plc(plc) -> FinsUdpClient:
    return FinsUdpClient(
        plc_ip=str(plc.fins.plc_ip),
        plc_node=plc.fins.plc_node,
        pc_node=plc.fins.local_node,
        port=plc.fins.plc_port,
        timeout_s=FINS_TIMEOUT_S,
    )


def _read_field(client: FinsUdpClient, field: DmField) -> Any:
    dt = field.data_type

    if dt == "BOOL_BIT":
        if field.area is None or field.bit is None:
            raise ValueError(f"BOOL_BIT richiede area e bit ({field.name})")
        return int(client.read_bit(field.area, field.dm, field.bit))

    if dt == "UINT16":
        return int(client.read_dm_words(field.dm, 1)[0])

    if dt == "INT16":
        w = int(client.read_dm_words(field.dm, 1)[0])
        return int(words_to_int16(w))

    if dt == "REAL":
        order = field.word_order or "LOW_HIGH"
        w0, w1 = client.read_dm_words(field.dm, 2)
        return float(words_to_float32(w0, w1, order))

    if dt == "UINT32":
        order = field.word_order or "LOW_HIGH"
        w0, w1 = client.read_dm_words(field.dm, 2)
        return int(words_to_uint32(w0, w1, order))

    if dt == "INT32":
        order = field.word_order or "LOW_HIGH"
        w0, w1 = client.read_dm_words(field.dm, 2)
        u = int(words_to_uint32(w0, w1, order))
        return int(uint32_to_int32(u))

    raise ValueError(f"Tipo non supportato: {dt}")


def _write_field_v1_style(client: FinsUdpClient, field: DmField, value_str: str) -> Dict[str, Any]:
    """
    Stile V1:
      - Scrive
      - Fa readback immediato
      - Ritorna readback
    """
    if field.access not in ("W", "RW"):
        raise PermissionError(f"Variabile non scrivibile: {field.name} (access={field.access})")

    dt = field.data_type
    raw = (value_str or "").strip()
    low = raw.lower()

    # BOOL_BIT
    if dt == "BOOL_BIT":
        if field.area is None or field.bit is None:
            raise ValueError(f"BOOL_BIT richiede area e bit ({field.name})")
        v = 1 if low in ("1", "true", "on", "yes") else 0
        client.write_bit(field.area, field.dm, field.bit, int(v))
        rb = client.read_bit(field.area, field.dm, field.bit)
        return {"ok": True, "readback": int(rb)}

    # UINT16 / INT16
    if dt in ("UINT16", "INT16"):
        iv = int(float(raw)) if raw else 0
        w = iv & 0xFFFF
        client.write_dm_words(field.dm, [w])
        rbw = int(client.read_dm_words(field.dm, 1)[0])
        if dt == "INT16":
            rbw = int(words_to_int16(rbw))
        return {"ok": True, "readback": rbw}

    # REAL
    if dt == "REAL":
        order = field.word_order or "LOW_HIGH"
        fv = float(raw) if raw else 0.0
        client.write_dm_words(field.dm, float32_to_words(fv, order))
        w0, w1 = client.read_dm_words(field.dm, 2)
        rb = float(words_to_float32(w0, w1, order))
        return {"ok": True, "readback": rb}

    # UINT32 / INT32
    if dt in ("UINT32", "INT32"):
        order = field.word_order or "LOW_HIGH"
        iv = int(float(raw)) if raw else 0
        u = iv & 0xFFFFFFFF
        client.write_dm_words(field.dm, uint32_to_words(u, order))
        r0, r1 = client.read_dm_words(field.dm, 2)
        rb_u = int(words_to_uint32(r0, r1, order))
        if dt == "INT32":
            rb = int(uint32_to_int32(rb_u))
        else:
            rb = rb_u
        return {"ok": True, "readback": rb}

    raise ValueError(f"Tipo non supportato: {dt}")


def read_all_from_config() -> Dict[str, Any]:
    """
    Snapshot unico per WS:
      - values: { "PLC1.TempReal": {...}, ... }
      - plc_status: { "PLC1": {ok, error, ts_ms} }
    """
    cfg: Config = load_config()
    now_ms = int(time.time() * 1000)

    values: Dict[str, Any] = {}
    plc_status: Dict[str, Any] = {}

    for plc in cfg.plcs:
        if plc.protocol != "FINS":
            plc_status[plc.id] = {"ok": False, "error": f"Protocollo non supportato: {plc.protocol}", "ts_ms": now_ms}
            continue

        try:
            # Serializza letture/scritture per singolo PLC
            with _plc_lock(plc.id):
                client = _client_from_plc(plc)

                for f in plc.dm_fields:
                    v = _read_field(client, f)
                    values[f"{plc.id}.{f.name}"] = {
                        "type": f.data_type,
                        "dm": f.dm,
                        "bit": f.bit,
                        "area": f.area,
                        "access": f.access,
                        "word_order": f.word_order,
                        "is_default": f.is_default,
                        "value": v,
                    }

                plc_status[plc.id] = {"ok": True, "error": None, "ts_ms": now_ms}

        except Exception as e:
            plc_status[plc.id] = {"ok": False, "error": str(e), "ts_ms": now_ms}

            # almeno i default a null
            for f in plc.dm_fields:
                if f.is_default:
                    values[f"{plc.id}.{f.name}"] = {
                        "type": f.data_type,
                        "dm": f.dm,
                        "bit": f.bit,
                        "area": f.area,
                        "access": f.access,
                        "word_order": f.word_order,
                        "is_default": f.is_default,
                        "value": None,
                    }

    # ------------------------------------------------------------
    # Aggregazione Macchine/Stazioni
    # ------------------------------------------------------------
    machines_out: Dict[str, Any] = {}
    try:
        def _num(v):
            return v if isinstance(v, (int, float)) else None

        def _get(pid: str, var: str | None):
            if not pid or not var:
                return None
            return _num(values.get(f"{pid}.{var}", {}).get("value"))

        def _cap01(x: float | None) -> float | None:
            if x is None:
                return None
            if x < 0:
                return 0.0
            if x > 1:
                return 1.0
            return x

        for m in (cfg.machines or []):
            mid = m.id
            st_out = []
            tot_good = 0
            tot_scrap = 0
            tot_toric = 0
            oee_sum = 0.0
            oee_vals = []
            weight_total = 0  # pezzi totali per media pesata

            # aggregati per OEE complessivo macchina (A,P,Q)
            sum_planned_s = 0.0
            sum_operating_s = 0.0
            sum_ideal_total_s = 0.0  # sum(ideal_cycle_s * total_pieces)

            for s in (m.stations or []):
                pid = s.plc_id

                # mapping variabili per stazione (validato in models)
                good_name = getattr(s, "good_var", None) or "GoodCount"
                scrap_name = getattr(s, "scrap_var", None) or "ScrapCount"
                toric_name = getattr(s, "toric_var", None) or "ToricCount"

                good = _num(values.get(f"{pid}.{good_name}", {}).get("value"))
                scrap = _num(values.get(f"{pid}.{scrap_name}", {}).get("value"))
                toric = _num(values.get(f"{pid}.{toric_name}", {}).get("value"))

                g_i = int(good) if isinstance(good, (int, float)) else 0
                s_i = int(scrap) if isinstance(scrap, (int, float)) else 0
                t_i = int(toric) if isinstance(toric, (int, float)) else 0
                # totale pezzi: se mappato lo leggo dal PLC, altrimenti somma dei 3 contatori
                total_var = getattr(s, "total_count_var", None) or None
                total_read = _get(pid, total_var) if total_var else None
                total_i = int(total_read) if isinstance(total_read, (int, float)) else (g_i + s_i + t_i)

                # ----------------------
                # OEE completo (A*P*Q)
                # Availability = OperatingTime / PlannedProductionTime
                # Performance  = (IdealCycleTime * TotalCount) / OperatingTime
                # Quality      = GoodCount / TotalCount
                # OEE%         = A*P*Q*100
                #
                # I tempi vengono letti dalle variabili configurate per stazione.
                # Supporto:
                #  - planned_time_var
                #  - run_time_var (operating)
                #  - down_time_var (opzionale; se manca run_time, prova planned-down)
                #  - ideal_cycle_var (s/pezzo)
                # ----------------------

                planned_v = _get(pid, getattr(s, "planned_time_var", None))
                run_v = _get(pid, getattr(s, "run_time_var", None))
                down_v = _get(pid, getattr(s, "down_time_var", None))
                ideal_v = _get(pid, getattr(s, "ideal_cycle_var", None))

                planned_s = (float(planned_v) * float(getattr(s, "planned_time_scale", 1.0))) if planned_v is not None else None
                run_s = (float(run_v) * float(getattr(s, "run_time_scale", 1.0))) if run_v is not None else None
                down_s = (float(down_v) * float(getattr(s, "down_time_scale", 1.0))) if down_v is not None else None
                ideal_cycle_s = (float(ideal_v) * float(getattr(s, "ideal_cycle_scale", 1.0))) if ideal_v is not None else None

                operating_s = None
                if run_s is not None:
                    operating_s = max(0.0, run_s)
                elif planned_s is not None and down_s is not None:
                    operating_s = max(0.0, planned_s - down_s)

                planned_prod_s = None
                if planned_s is not None:
                    planned_prod_s = max(0.0, planned_s)
                elif operating_s is not None and down_s is not None:
                    planned_prod_s = max(0.0, operating_s + down_s)

                availability = None
                if planned_prod_s is not None and planned_prod_s > 0 and operating_s is not None:
                    availability = _cap01(operating_s / planned_prod_s)

                performance = None
                if operating_s is not None and operating_s > 0 and ideal_cycle_s is not None and ideal_cycle_s > 0 and total_i > 0:
                    performance = _cap01((ideal_cycle_s * float(total_i)) / operating_s)

                quality = None
                if total_i > 0:
                    quality = _cap01(float(g_i) / float(total_i))

                oee = None
                if availability is not None and performance is not None and quality is not None:
                    oee = round((availability * performance * quality) * 100.0, 2)
                    oee_vals.append(float(oee))
                    oee_sum += float(oee)
                    weight_total += total_i

                # aggregazione macchina per OEE complessivo
                if planned_prod_s is not None:
                    sum_planned_s += planned_prod_s
                if operating_s is not None:
                    sum_operating_s += operating_s
                if ideal_cycle_s is not None and total_i > 0:
                    sum_ideal_total_s += ideal_cycle_s * float(total_i)

                tot_good += g_i
                tot_scrap += s_i
                tot_toric += t_i

                st_out.append({
                    "id": s.id,
                    "name": s.name,
                    "plc_id": pid,
                    "vars": {
                        "good": good_name,
                        "scrap": scrap_name,
                        "toric": toric_name,
                        "planned_time": getattr(s, "planned_time_var", None) or "",
                        "run_time": getattr(s, "run_time_var", None) or "",
                        "down_time": getattr(s, "down_time_var", None) or "",
                        "ideal_cycle": getattr(s, "ideal_cycle_var", None) or "",
                        "total": getattr(s, "total_count_var", None) or "",
                    },
                    "oee": oee,
                    "availability": round(availability * 100.0, 2) if availability is not None else None,
                    "performance": round(performance * 100.0, 2) if performance is not None else None,
                    "quality": round(quality * 100.0, 2) if quality is not None else None,
                    "good": good,
                    "scrap": scrap,
                    "toric": toric,
                    "total": total_i,
                })

            # media semplice + media pesata (utile) + somma (richiesta in Home)
            oee_avg = (sum(oee_vals) / len(oee_vals)) if oee_vals else None
            oee_weighted = None
            if weight_total > 0:
                # pesata sui pezzi totali (equivalente a Quality complessiva)
                oee_weighted = round((tot_good / weight_total) * 100.0, 2)

            # OEE complessivo macchina (A*P*Q) usando aggregati tempo/pezzi
            a_m = None
            p_m = None
            q_m = None
            oee_overall = None
            tot_total = tot_good + tot_scrap + tot_toric
            if sum_planned_s > 0 and sum_operating_s >= 0:
                a_m = _cap01(sum_operating_s / sum_planned_s)
            if sum_operating_s > 0 and sum_ideal_total_s > 0:
                p_m = _cap01(sum_ideal_total_s / sum_operating_s)
            if tot_total > 0:
                q_m = _cap01(float(tot_good) / float(tot_total))
            if a_m is not None and p_m is not None and q_m is not None:
                oee_overall = round((a_m * p_m * q_m) * 100.0, 2)

            machines_out[mid] = {
                "id": m.id,
                "name": m.name,
                "stations": st_out,
                "totals": {
                    "good": tot_good,
                    "scrap": tot_scrap,
                    "toric": tot_toric,
                    "total": tot_good + tot_scrap + tot_toric,
                    "oee": round(oee_sum, 2) if oee_vals else None,          # somma OEE stazioni (come richiesto)
                    "oee_avg": round(oee_avg, 2) if oee_avg is not None else None,
                    "oee_weighted": oee_weighted,
                    "oee_overall": oee_overall,
                    "availability": round(a_m * 100.0, 2) if a_m is not None else None,
                    "performance": round(p_m * 100.0, 2) if p_m is not None else None,
                    "quality": round(q_m * 100.0, 2) if q_m is not None else None,
                },
            }
    except Exception:
        machines_out = {}


    return {
        "ok": True,
        "timestamp_ms": now_ms,
        "values": values,
        "plc_status": plc_status,
        "machines": machines_out,
    }


def write_by_name_multi(plc_id: str, name: str, value: str) -> Dict[str, Any]:
    """
    Scrittura stile V1 (GET):
      - trova PLC e variabile per name
      - scrive
      - readback immediato
    """
    cfg = load_config()
    plc = next((p for p in cfg.plcs if p.id == plc_id), None)
    if plc is None:
        raise ValueError(f"PLC non trovato: {plc_id}")

    field = next((f for f in plc.dm_fields if f.name == name), None)
    if field is None:
        raise ValueError(f"Variabile non trovata: {plc_id}.{name}")

    client = _client_from_plc(plc)
    return _write_field_v1_style(client, field, value)

def write_value(plc_id: str, var_name: str, value: object) -> None:
    """
    Scrive una variabile sul PLC indicato usando la configurazione (plc.dm_fields).
    Supporta:
      - BOOL_BIT (area + dm word + bit)
      - UINT16/INT16 (1 word)
      - UINT32/INT32/REAL (2 words con word_order LOW_HIGH / HIGH_LOW)
    """
    from .storage import load_config
    from .fins_client import FinsUdpClient
    import struct

    cfg = load_config()

    plc = None
    for p in (cfg.plcs or []):
        if p.id == plc_id:
            plc = p
            break
    if plc is None:
        raise ValueError(f"PLC '{plc_id}' non trovato in config")

    field = None
    for f in (plc.dm_fields or []):
        if f.name == var_name:
            field = f
            break
    if field is None:
        raise ValueError(f"Variabile '{var_name}' non trovata per PLC '{plc_id}'")

    access = (field.access or "R").upper()
    if access not in ("W", "RW"):
        raise ValueError(f"Variabile '{var_name}' non scrivibile (access={access})")

    # NOTE:
    # La UI fa polling (snapshot/WS). Se un operatore scrive mentre e' in corso una lettura,
    # su Omron FINS/UDP e' facile incorrere in socket.timeout.
    # Serializziamo anche le SCRITTURE con lo stesso lock per PLC e usiamo lo stesso
    # client/timeout delle letture.

    import socket

    def _do_write() -> None:
        client = _client_from_plc(plc)
        dt = (field.data_type or "").upper()

        # -------------------------
        # BOOL_BIT
        # -------------------------
        if dt == "BOOL_BIT":
            if not field.area:
                raise ValueError("BOOL_BIT richiede area (CIO/WR/HR/DM)")
            if field.bit is None:
                raise ValueError("BOOL_BIT richiede bit (0..15)")

            v = str(value).strip().lower()
            b = 1 if v in ("1", "true", "on", "yes") else 0

            client.write_bit(
                area=str(field.area).upper(),
                word_addr=int(field.dm),
                bit=int(field.bit),
                value=b,
            )
            return

        # -------------------------
        # DM WORD / WORDS
        # -------------------------
        dm = int(field.dm)
        word_order = (field.word_order or "LOW_HIGH").upper()

        def split_u32(n: int) -> tuple[int, int]:
            n = int(n) & 0xFFFFFFFF
            hi = (n >> 16) & 0xFFFF
            lo = n & 0xFFFF
            return (lo, hi) if word_order == "LOW_HIGH" else (hi, lo)

        if dt in ("UINT16", "INT16"):
            try:
                n = int(float(value))
            except Exception:
                raise ValueError("Valore non valido (atteso intero 16-bit)")

            client.write_dm_words(dm, [n & 0xFFFF])
            return

        if dt in ("UINT32", "INT32"):
            try:
                n = int(float(value))
            except Exception:
                raise ValueError("Valore non valido (atteso intero 32-bit)")

            w0, w1 = split_u32(n)
            client.write_dm_words(dm, [w0, w1])
            return

        if dt == "REAL":
            try:
                fv = float(value)
            except Exception:
                raise ValueError("Valore non valido (atteso REAL/float)")

            raw = struct.pack(">f", fv)
            hi = int.from_bytes(raw[0:2], "big")
            lo = int.from_bytes(raw[2:4], "big")
            words = [lo, hi] if word_order == "LOW_HIGH" else [hi, lo]
            client.write_dm_words(dm, words)
            return

        raise ValueError(f"data_type non supportato in write: {dt}")

    # serializza per PLC + retry 1 volta su timeout
    with _plc_lock(plc_id):
        try:
            _do_write()
        except socket.timeout:
            time.sleep(0.15)
            _do_write()
