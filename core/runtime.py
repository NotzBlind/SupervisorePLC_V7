from __future__ import annotations

import time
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

    return {"ok": True, "timestamp_ms": now_ms, "values": values, "plc_status": plc_status}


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

    # costruisci client con i NOMI che hai nel tuo FinsUdpClient
    client = FinsUdpClient(
        plc_ip=str(plc.fins.plc_ip),
        plc_node=int(plc.fins.plc_node),
        pc_node=int(plc.fins.local_node),   # nel tuo client si chiama pc_node
        port=int(plc.fins.plc_port),
        timeout_s=float(getattr(plc.fins, "timeout_s", None) or getattr(plc.fins, "timeout", None) or FINS_TIMEOUT_S),
    )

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

        # float -> 2 words
        raw = struct.pack(">f", fv)         # big endian bytes
        hi = int.from_bytes(raw[0:2], "big")
        lo = int.from_bytes(raw[2:4], "big")
        words = [lo, hi] if word_order == "LOW_HIGH" else [hi, lo]
        client.write_dm_words(dm, words)
        return

    raise ValueError(f"data_type non supportato in write: {dt}")
