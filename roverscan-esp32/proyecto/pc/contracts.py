from abc import ABC, abstractmethod
from excepciones import TelemetriaCorruptaError, ValorInvalidoError


def _validar_num(val, lo, hi, nombre, err, entero=False):
    if isinstance(val, bool):
        raise err(f"{nombre} no puede ser booleano")
    try:
        num = int(val) if entero else float(val)
    except (ValueError, TypeError) as exc:
        raise err(f"{nombre} no numerico: {val}") from exc
    if not (lo <= num <= hi):
        raise err(f"{nombre} fuera de rango ({lo}-{hi}): {num}")
    return num if entero else round(num, 1)


class TelemetryFrame:
    """Modelo validado de telemetria con @property y __str__."""
    VALID_STATES = ("AVANZANDO", "EVADIENDO", "DETENIDO", "META_ALCANZADA")

    def __init__(self, state, distance_cm, evasiones, progreso_cm, x_cm, heading_deg,
                 obs_x, obs_y, meta_cm, speed_pct, rssi,
                 sonar_ok=True, temp_c=None, hum_pct=None, dht_ok=True):
        self.state = state
        self.distance_cm = distance_cm
        self.meta_cm = meta_cm
        self.speed_pct = speed_pct
        self.temp_c = temp_c
        self.hum_pct = hum_pct
        self.evasiones = _validar_num(evasiones, 0, 9999, "evasiones", TelemetriaCorruptaError, True)
        self.progreso_cm = round(float(progreso_cm), 1)
        self.x_cm = round(float(x_cm), 1)
        self.heading_deg = round(float(heading_deg), 1)
        self.obs_x = None if obs_x is None else round(float(obs_x), 1)
        self.obs_y = None if obs_y is None else round(float(obs_y), 1)
        self.rssi = int(rssi)
        if not isinstance(sonar_ok, bool) or not isinstance(dht_ok, bool):
            raise TelemetriaCorruptaError("sonar_ok y dht_ok deben ser booleanos")
        self.sonar_ok = sonar_ok
        self.dht_ok = dht_ok

    @property
    def state(self): return self._state
    @state.setter
    def state(self, v):
        val = str(v).upper()
        if val not in self.VALID_STATES:
            raise TelemetriaCorruptaError(f"Estado invalido: {v}")
        self._state = val

    @property
    def distance_cm(self): return self._distance_cm
    @distance_cm.setter
    def distance_cm(self, v): self._distance_cm = _validar_num(v, 0.0, 500.0, "distance_cm", TelemetriaCorruptaError)

    @property
    def meta_cm(self): return self._meta_cm
    @meta_cm.setter
    def meta_cm(self, v): self._meta_cm = _validar_num(v, 20.0, 1000.0, "meta_cm", TelemetriaCorruptaError)

    @property
    def speed_pct(self): return self._speed_pct
    @speed_pct.setter
    def speed_pct(self, v): self._speed_pct = _validar_num(v, 0, 100, "speed_pct", TelemetriaCorruptaError, True)

    @property
    def temp_c(self): return self._temp_c
    @temp_c.setter
    def temp_c(self, v):
        self._temp_c = None if v is None else _validar_num(v, -20.0, 80.0, "temp_c", TelemetriaCorruptaError)

    @property
    def hum_pct(self): return self._hum_pct
    @hum_pct.setter
    def hum_pct(self, v):
        self._hum_pct = None if v is None else _validar_num(v, 0.0, 100.0, "hum_pct", TelemetriaCorruptaError)

    @classmethod
    def from_dict(cls, raw):
        if not isinstance(raw, dict):
            raise TelemetriaCorruptaError("Payload no es un objeto JSON")
        for k in ("state", "distance_cm", "progreso_cm", "meta_cm"):
            if k not in raw:
                raise TelemetriaCorruptaError(f"Falta llave obligatoria: {k}")
        try:
            return cls(
                raw["state"], raw["distance_cm"], raw.get("evasiones", 0),
                raw["progreso_cm"], raw.get("x_cm", 0.0), raw.get("heading_deg", 0.0),
                raw.get("obs_x"), raw.get("obs_y"), raw["meta_cm"],
                raw.get("speed_pct", 90), raw.get("rssi", -99),
                raw.get("sonar_ok", True), raw.get("temp_c"), raw.get("hum_pct"), raw.get("dht_ok", True),
            )
        except (ValueError, TypeError) as exc:
            raise TelemetriaCorruptaError(f"Dato invalido: {exc}") from exc

    def to_dict(self):
        return {
            "state": self.state, "distance_cm": self.distance_cm, "evasiones": self.evasiones,
            "progreso_cm": self.progreso_cm, "x_cm": self.x_cm, "heading_deg": self.heading_deg,
            "obs_x": self.obs_x, "obs_y": self.obs_y, "meta_cm": self.meta_cm,
            "speed_pct": self.speed_pct, "rssi": self.rssi, "sonar_ok": self.sonar_ok,
            "temp_c": self.temp_c, "hum_pct": self.hum_pct, "dht_ok": self.dht_ok,
        }

    def __str__(self):
        t = "--" if self.temp_c is None else f"{self.temp_c:.1f}C"
        h = "--" if self.hum_pct is None else f"{self.hum_pct:.0f}%"
        return (f"Telemetry[{self.state} | {self.progreso_cm}/{self.meta_cm}cm | "
                f"HC-SR04={'OK' if self.sonar_ok else 'OFF'} | DHT11={t}/{h}]")


class RoverCommand:
    """Comando validado antes de enviarse al rover real o simulado."""
    VALID_ACTIONS = ("START", "STOP", "SET_GOAL", "SET_SPEED")

    def __init__(self, action, meta_cm=None, speed_pct=None):
        self.action = action
        self._meta_cm = None
        self._speed_pct = None
        if self.action == "SET_GOAL":
            self.meta_cm = meta_cm
        elif self.action == "SET_SPEED":
            self.speed_pct = speed_pct

    @property
    def action(self): return self._action
    @action.setter
    def action(self, v):
        val = str(v).upper()
        if val not in self.VALID_ACTIONS:
            raise ValorInvalidoError(f"Accion no permitida: {v}")
        self._action = val

    @property
    def meta_cm(self): return self._meta_cm
    @meta_cm.setter
    def meta_cm(self, v): self._meta_cm = _validar_num(v, 20.0, 1000.0, "meta_cm", ValorInvalidoError)

    @property
    def speed_pct(self): return self._speed_pct
    @speed_pct.setter
    def speed_pct(self, v): self._speed_pct = _validar_num(v, 30, 100, "speed_pct", ValorInvalidoError, True)

    def to_payload(self):
        data = {"action": self.action}
        if self.action == "SET_GOAL": data["meta_cm"] = self.meta_cm
        if self.action == "SET_SPEED": data["speed_pct"] = self.speed_pct
        return data

    def __str__(self):
        return f"RoverCommand({self.to_payload()})"


class RoverSource(ABC):
    """Clase base abstracta para polimorfismo entre MQTT real y simulador."""
    @property
    @abstractmethod
    def mode_name(self): pass
    @property
    @abstractmethod
    def is_connected(self): pass
    @abstractmethod
    def connect(self): pass
    @abstractmethod
    def disconnect(self): pass
    @abstractmethod
    def read_telemetry(self): pass
    @abstractmethod
    def send_command(self, cmd): pass