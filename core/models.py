from __future__ import annotations

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field, IPvAnyAddress
from pydantic import model_validator

DataType = Literal["UINT16", "INT16", "UINT32", "INT32", "REAL", "BOOL_BIT"]
BoolArea = Literal["CIO", "WR", "HR", "DM"]
Access = Literal["R", "W", "RW"]
WordOrder = Literal["LOW_HIGH", "HIGH_LOW"]

Role = Literal["viewer", "operator", "maintenance", "admin"]


AlarmTag = Literal["maintenance", "production"]


class PreventivePlcOutput(BaseModel):
    """Uscita (bit/word) unica per PLC che segnala presenza di *qualsiasi* allarme preventiva attivo."""

    var: str = Field(..., min_length=1, max_length=64)  # nome presente in dm_fields (RW)
    on_value: int | float = 1
    off_value: int | float = 0


class PreventiveAlarm(BaseModel):
    """Allarme di preventiva basato su un contatore (latching)."""

    id: str = Field(..., min_length=1, max_length=64)
    source_var: str = Field(..., min_length=1, max_length=64)
    trigger_value: int = Field(..., ge=0)
    text: str = Field(..., min_length=1, max_length=240)
    tag: AlarmTag = "maintenance"
    latch: bool = True


class PreventivePlcConfig(BaseModel):
    """Configurazione preventiva per singolo PLC."""

    alarm_output: PreventivePlcOutput
    alarms: List[PreventiveAlarm] = Field(default_factory=list)


class DmField(BaseModel):
    name: str = Field(..., min_length=1, max_length=64)
    dm: int = Field(..., ge=0, le=65535)
    data_type: DataType

    bit: Optional[int] = Field(None, ge=0, le=15)
    area: Optional[BoolArea] = None

    access: Access = "R"
    word_order: Optional[WordOrder] = "LOW_HIGH"

    # serve alla UI per bloccare/rendere “default”
    is_default: bool = False


class FinsConnection(BaseModel):
    plc_ip: IPvAnyAddress
    plc_node: int = Field(..., ge=0, le=254)
    plc_port: int = Field(9600, ge=1, le=65535)
    local_node: int = Field(201, ge=0, le=254)


class PlcConfig(BaseModel):
    id: str = Field(..., min_length=1, max_length=32)
    protocol: Literal["FINS"] = "FINS"
    fins: FinsConnection
    dm_fields: List[DmField] = Field(default_factory=list)
    preventive: PreventivePlcConfig | None = None


class AuthConfig(BaseModel):
    enabled: bool = True
    secret_key: str = "CHANGE_ME_SUPERVISORE_SECRET"


class Config(BaseModel):
    auth: AuthConfig = Field(default_factory=AuthConfig)
    plcs: List[PlcConfig] = Field(default_factory=list)
    machines: List["MachineConfig"] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_machines(self):
        """Vincoli configurazione macchine/stazioni."""

        plc_ids = {p.id for p in (self.plcs or [])}
        seen_machine: set[str] = set()
        used_plc: Dict[str, str] = {}  # plc_id -> "machine_id/station_id"

        for m in (self.machines or []):
            mid = (m.id or "").strip()
            if not mid:
                raise ValueError("machines[].id mancante")
            if mid in seen_machine:
                raise ValueError(f"ID macchina duplicato: {mid}")
            seen_machine.add(mid)

            seen_station: set[str] = set()
            for s in (m.stations or []):
                sid = (s.id or "").strip()
                if not sid:
                    raise ValueError(f"Macchina '{mid}': stations[].id mancante")
                if sid in seen_station:
                    raise ValueError(f"Macchina '{mid}': ID stazione duplicato: {sid}")
                seen_station.add(sid)

                pid = (s.plc_id or "").strip()
                if not pid:
                    raise ValueError(f"Macchina '{mid}' stazione '{sid}': plc_id mancante")
                if pid not in plc_ids:
                    raise ValueError(f"Macchina '{mid}' stazione '{sid}': PLC non esistente: {pid}")

                if pid in used_plc:
                    raise ValueError(f"PLC '{pid}' già assegnato a {used_plc[pid]} (non può essere riutilizzato)")

                # validazione mapping variabili contatori per stazione
                plc_obj = next((p for p in (self.plcs or []) if p.id == pid), None)
                field_names = {f.name for f in (plc_obj.dm_fields or [])} if plc_obj else set()

                def _pick(name: str, default: str) -> str:
                    v = (getattr(s, name) or "").strip()
                    v = v or default
                    if v not in field_names:
                        raise ValueError(f"Macchina '{mid}' stazione '{sid}': variabile '{v}' non presente nel PLC '{pid}'")
                    setattr(s, name, v)
                    return v

                _pick("good_var", "GoodCount")
                _pick("scrap_var", "ScrapCount")
                _pick("toric_var", "ToricCount")

                # OEE mapping (opzionali): se presenti devono esistere nel PLC
                def _pick_opt(name: str):
                    v = (getattr(s, name) or "").strip()
                    if not v:
                        return None
                    if v not in field_names:
                        raise ValueError(f"Macchina '{mid}' stazione '{sid}': variabile '{v}' non presente nel PLC '{pid}'")
                    setattr(s, name, v)
                    return v

                _pick_opt("planned_time_var")
                _pick_opt("run_time_var")
                _pick_opt("down_time_var")
                _pick_opt("ideal_cycle_var")
                _pick_opt("total_count_var")

                used_plc[pid] = f"{mid}/{sid}"

        return self


class MachineStationConfig(BaseModel):
    """Stazione della macchina (corrisponde ad un PLC).

    Ogni stazione può mappare quali variabili del PLC usare come contatori.
    Se non specificate, vengono usati i nomi standard:
      - GoodCount, ScrapCount, ToricCount
    """

    id: str = Field(..., min_length=1, max_length=64)
    name: Optional[str] = Field(None, max_length=128)
    plc_id: str = Field(..., min_length=1, max_length=32)

    # mapping variabili (nomi presenti in plc.dm_fields)
    good_var: Optional[str] = Field(None, max_length=64)
    scrap_var: Optional[str] = Field(None, max_length=64)
    toric_var: Optional[str] = Field(None, max_length=64)

    # --- OEE (calcolato dal SW) ---
    # Tutti i tempi sono in "secondi" dopo l'applicazione dello scale.
    # Se una variabile non è impostata, quella parte di OEE sarà None.
    planned_time_var: Optional[str] = Field(None, max_length=64)   # tempo pianificato (es. secondi turno)
    run_time_var: Optional[str] = Field(None, max_length=64)       # tempo di marcia/operativo
    down_time_var: Optional[str] = Field(None, max_length=64)      # tempo fermo (opzionale)
    ideal_cycle_var: Optional[str] = Field(None, max_length=64)    # tempo ciclo ideale per pezzo (s/pezzo)
    total_count_var: Optional[str] = Field(None, max_length=64)    # pezzi totali (opzionale). Se vuoto: buoni+scarto+torici

    planned_time_scale: float = Field(1.0, gt=0)
    run_time_scale: float = Field(1.0, gt=0)
    down_time_scale: float = Field(1.0, gt=0)
    ideal_cycle_scale: float = Field(1.0, gt=0)


class MachineConfig(BaseModel):
    """Macchina composta da 1..N stazioni."""

    id: str = Field(..., min_length=1, max_length=64)
    name: Optional[str] = Field(None, max_length=128)
    stations: List[MachineStationConfig] = Field(default_factory=list)
