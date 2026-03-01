from __future__ import annotations

from typing import List, Literal, Optional
from pydantic import BaseModel, Field, IPvAnyAddress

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
