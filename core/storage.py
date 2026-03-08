from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Dict, List

from .models import Config, PlcConfig, FinsConnection, DmField

APP_DIR = Path(__file__).resolve().parents[1]
CONFIG_PATH = APP_DIR / "config.json"

_CONFIG_LOCK = threading.Lock()


def _config_writes_disabled() -> bool:
    v = os.getenv("DISABLE_CONFIG_WRITE", "0").strip().lower()
    return v in {"1", "true", "yes", "on"}



def _default_fields() -> List[DmField]:
    # Default richiesti (nome fisso, DM modificabile in UI)
    return [
        DmField(name="TCM", dm=200, data_type="REAL", access="R", word_order="LOW_HIGH", is_default=True),
        DmField(name="OEE", dm=202, data_type="REAL", access="R", word_order="LOW_HIGH", is_default=True),
        DmField(name="GoodCount", dm=210, data_type="UINT32", access="R", word_order="LOW_HIGH", is_default=True),
        DmField(name="ScrapCount", dm=212, data_type="UINT32", access="R", word_order="LOW_HIGH", is_default=True),
        DmField(name="ToricCount", dm=214, data_type="UINT32", access="R", word_order="LOW_HIGH", is_default=True),
    ]


def _ensure_defaults(dm_fields: List[DmField]) -> List[DmField]:
    existing = {f.name.lower(): f for f in dm_fields}
    out = list(dm_fields)

    for d in _default_fields():
        if d.name.lower() not in existing:
            out.insert(0, d)
        else:
            existing[d.name.lower()].is_default = True
            # se non c'è word_order su tipi multiword, metti default
            if existing[d.name.lower()].data_type in ("REAL", "UINT32", "INT32") and not existing[d.name.lower()].word_order:
                existing[d.name.lower()].word_order = "LOW_HIGH"

    return out


def default_config() -> Config:
    plc = PlcConfig(
        id="PLC1",
        protocol="FINS",
        fins=FinsConnection(plc_ip="192.168.178.200", plc_node=200, plc_port=9600, local_node=201),
        dm_fields=_ensure_defaults([]),
    )
    return Config(auth={"enabled": True, "secret_key": "CHANGE_ME_SUPERVISORE_SECRET"}, plcs=[plc], machines=[])


def _migrate_old_config(data: Dict[str, Any]) -> Dict[str, Any]:
    # Vecchio formato:
    # { "fins": {...}, "dm_fields":[...] }
    if "plcs" in data:
        return data

    if "fins" in data and "dm_fields" in data:
        plc = {
            "id": "PLC1",
            "protocol": "FINS",
            "fins": data["fins"],
            "dm_fields": data.get("dm_fields", []),
        }
        return {
            "auth": data.get("auth", {"enabled": True, "secret_key": "CHANGE_ME_SUPERVISORE_SECRET"}),
            "plcs": [plc],
            "machines": [],
        }



def _migrate_preventive_alarms(data: Dict[str, Any]) -> Dict[str, Any]:
    """Migrazione da formato legacy con 'preventive_alarms' top-level al formato per-PLC.

    Legacy:
      preventive_alarms: [
        { id, plc_id, source_var, trigger_value, text, tag, output:{plc_id,var,on_value,off_value}, latch }
      ]

    Nuovo:
      plcs[i].preventive: { alarm_output:{var,on_value,off_value}, alarms:[{id,source_var,trigger_value,text,tag,latch}] }
    """
    if "preventive_alarms" not in data or "plcs" not in data:
        return data

    legacy = data.get("preventive_alarms") or []
    # indicizza per plc_id
    by_plc: Dict[str, List[Dict[str, Any]]] = {}
    for a in legacy:
        pid = str(a.get("plc_id") or "").strip()
        if not pid:
            continue
        by_plc.setdefault(pid, []).append(a)

    for plc in (data.get("plcs") or []):
        pid = str(plc.get("id") or "").strip()
        if not pid:
            continue
        alarms = by_plc.get(pid) or []
        if not alarms:
            continue

        # prendi output unico dal primo allarme (se presente)
        out = None
        first = alarms[0] if alarms else None
        if first and isinstance(first.get("output"), dict):
            out = {
                "var": first["output"].get("var"),
                "on_value": first["output"].get("on_value", 1),
                "off_value": first["output"].get("off_value", 0),
            }
        if not out or not out.get("var"):
            out = {"var": "Bool", "on_value": 1, "off_value": 0}

        plc.setdefault("preventive", {"alarm_output": out, "alarms": []})

        # se preventive già esiste, non sovrascrivere alarm_output se configurato manualmente
        if isinstance(plc.get("preventive"), dict):
            plc["preventive"].setdefault("alarm_output", out)
            plc["preventive"].setdefault("alarms", [])

        new_list = []
        for a in alarms:
            new_list.append(
                {
                    "id": a.get("id"),
                    "source_var": a.get("source_var"),
                    "trigger_value": a.get("trigger_value"),
                    "text": a.get("text"),
                    "tag": a.get("tag", "maintenance"),
                    "latch": a.get("latch", True),
                }
            )
        plc["preventive"]["alarms"].extend(new_list)

    # rimuovi legacy top-level
    try:
        data.pop("preventive_alarms", None)
    except Exception:
        pass
    return data
    return data


def load_config() -> Config:
    # Lettura/scrittura protetta per evitare race sotto carico (es. k6)
    with _CONFIG_LOCK:
        if not CONFIG_PATH.exists():
            cfg = default_config()
            # salva solo se consentito (env DISABLE_CONFIG_WRITE=0)
            save_config(cfg)
            return cfg

        raw = CONFIG_PATH.read_text(encoding="utf-8").strip()
        if not raw:
            cfg = default_config()
            save_config(cfg)
            return cfg

    try:
        original = json.loads(raw)

        data = _migrate_old_config(original)
        data = _migrate_preventive_alarms(data)

        # nuova sezione "machines"
        if "machines" not in data:
            data["machines"] = []

        cfg = Config.model_validate(data)

        changed = data != original

        for plc in cfg.plcs:
            before = list(plc.dm_fields or [])
            plc.dm_fields = _ensure_defaults(plc.dm_fields)
            if plc.dm_fields != before:
                changed = True

        # Risalva SOLO se abbiamo davvero modificato/migrato il contenuto.
        if changed:
            save_config(cfg)

        return cfg

    except Exception:
        try:
            CONFIG_PATH.with_suffix(".bad.json").write_text(raw, encoding="utf-8")
        except Exception:
            pass
        cfg = default_config()
        save_config(cfg)
        return cfg


def save_config(cfg: Config) -> None:
    """Salva config in modo atomico e thread-safe.

    Nota: per i test di carico puoi disabilitare qualsiasi scrittura su disco
    impostando l'env var DISABLE_CONFIG_WRITE=1.
    """
    if _config_writes_disabled():
        return

    data = cfg.model_dump(mode="json")  # IPv4Address -> string
    payload = json.dumps(data, indent=2)

    with _CONFIG_LOCK:
        tmp_path = CONFIG_PATH.with_suffix(CONFIG_PATH.suffix + ".tmp")
        tmp_path.write_text(payload, encoding="utf-8")
        os.replace(tmp_path, CONFIG_PATH)
