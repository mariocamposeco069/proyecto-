from dataclasses import dataclass, asdict
from typing import Any, Dict


@dataclass
class RoverTelemetry:
    state: str = "DESCONECTADO"
    distance_cm: float = 0.0
    evasiones: int = 0
    progreso_cm: float = 0.0
    meta_cm: float = 150.0
    speed_pct: int = 75
    rssi: int = -99
    online: bool = False
    mode: str = "SIMULADO"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RoverCommand:
    action: str
    meta_cm: float = 150.0
    speed_pct: int = 75

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)