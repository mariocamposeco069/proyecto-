from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from typing import Callable, Optional

from excepciones import ValorInvalidoError


@dataclass
class RoverTelemetry:
    state: str = "DESCONECTADO"
    distance_cm: float = 0.0
    evasiones: int = 0
    progreso_cm: float = 0.0
    x_cm: float = 0.0
    heading_deg: float = 0.0
    obs_x: Optional[float] = None
    obs_y: Optional[float] = None
    meta_cm: float = 150.0
    speed_pct: int = 75
    rssi: int = -99
    online: bool = False
    mode: str = "SIMULADO"

    def to_dict(self) -> dict:
        return asdict(self)

    def __str__(self) -> str:
        return (
            f"[{self.mode}] {self.state} | "
            f"pos=({self.x_cm:.1f}, {self.progreso_cm:.1f})/{self.meta_cm:.0f}cm | "
            f"dist={self.distance_cm:.1f}cm"
        )


class RoverCommand:
    """Comando PC -> ESP32 con validación por properties."""

    def __init__(self, action: str, meta_cm: float = 150.0, speed_pct: int = 75):
        self.action = str(action).upper()
        self.meta_cm = meta_cm
        self.speed_pct = speed_pct

    @property
    def meta_cm(self) -> float:
        return self._meta_cm

    @meta_cm.setter
    def meta_cm(self, valor: float):
        v = float(valor)
        if not (20.0 <= v <= 1000.0):
            raise ValorInvalidoError(f"meta_cm fuera de rango (20 a 1000): {v}")
        self._meta_cm = v

    @property
    def speed_pct(self) -> int:
        return self._speed_pct

    @speed_pct.setter
    def speed_pct(self, valor: int):
        v = int(valor)
        if not (30 <= v <= 100):
            raise ValorInvalidoError(f"speed_pct fuera de rango (30 a 100): {v}")
        self._speed_pct = v

    def to_dict(self) -> dict:
        return {"action": self.action, "meta_cm": self.meta_cm, "speed_pct": self.speed_pct}

    def __str__(self) -> str:
        return f"RoverCommand({self.action}, meta={self.meta_cm:.0f}cm, vel={self.speed_pct}%)"


class RoverSource(ABC):
    """Clase abstracta (contrato) que cumplen tanto el simulador como el ESP32."""
    mode: str = "BASE"

    @abstractmethod
    def start(self, on_telemetry: Callable[[RoverTelemetry], None]) -> None:
        pass

    @abstractmethod
    def stop(self) -> None:
        pass

    @abstractmethod
    def send_command(self, cmd: RoverCommand) -> None:
        pass

    def __str__(self) -> str:
        return f"{self.__class__.__name__}(mode={self.mode})"