import csv
import logging
import threading
import time
from datetime import datetime
from pathlib import Path

from contracts import RoverCommand, RoverSource, RoverTelemetry
from excepciones import ConexionRoverError, ValorInvalidoError

BASE_DIR = Path(__file__).resolve().parent
CSV_PATH = BASE_DIR / "lecturas.csv"
LOG_PATH = BASE_DIR / "estacion.log"

log = logging.getLogger("RoverScan")
if not log.handlers:
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    fh = logging.FileHandler(LOG_PATH, encoding="utf-8")
    fh.setFormatter(fmt)
    log.addHandler(fh)


class RoverMonitor:
    """Coordina cualquier RoverSource (polimorfismo), guarda CSV/log y evalúa alarmas."""

    def __init__(self, source: RoverSource, timeout_s: float = 3.5, umbral_alarma_cm: float = 25.0):
        self._lock = threading.Lock()
        self._timeout_s = timeout_s
        self.umbral_alarma_cm = umbral_alarma_cm
        self._source: RoverSource | None = None
        self._latest = RoverTelemetry()
        self._last_rx = 0.0
        self._last_csv = 0.0
        self._reporto_caida = False
        self._preparar_csv()
        self.set_source(source)

    @property
    def umbral_alarma_cm(self) -> float:
        return self._umbral_alarma_cm

    @umbral_alarma_cm.setter
    def umbral_alarma_cm(self, valor: float):
        v = float(valor)
        if not (5.0 <= v <= 200.0):
            raise ValorInvalidoError(f"umbral_alarma_cm fuera de rango (5 a 200): {v}")
        self._umbral_alarma_cm = v

    def _preparar_csv(self):
        if not CSV_PATH.exists():
            with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow([
                    "hora", "modo", "estado", "x_cm", "progreso_cm",
                    "meta_cm", "distancia_cm", "evasiones", "rssi"
                ])

    def _guardar_csv(self, t: RoverTelemetry):
        now = time.monotonic()
        if now - self._last_csv < 1.0:
            return
        self._last_csv = now
        try:
            with open(CSV_PATH, "a", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow([
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    t.mode, t.state, t.x_cm, t.progreso_cm,
                    t.meta_cm, t.distance_cm, t.evasiones, t.rssi,
                ])
        except OSError as err:
            log.error("No se pudo escribir lecturas.csv: %s", err)

    def _on_telemetry(self, telemetry: RoverTelemetry):
        with self._lock:
            self._latest = telemetry
            self._last_rx = time.monotonic()
            self._reporto_caida = False
        self._guardar_csv(telemetry)

    def set_source(self, source: RoverSource):
        if self._source:
            self._source.stop()
        with self._lock:
            self._source = source
            self._latest = RoverTelemetry(state="DESCONECTADO", online=False, mode=source.mode)
            self._last_rx = 0.0
            self._reporto_caida = False
        try:
            self._source.start(self._on_telemetry)
            log.info("Fuente activa cambiada a %s", source)
        except ConexionRoverError as err:
            log.error("Sin enlace inicial en %s: %s", source, err)

    def get_snapshot(self) -> dict:
        with self._lock:
            snap = self._latest.to_dict()
            sin_senal = (self._last_rx == 0.0) or (time.monotonic() - self._last_rx > self._timeout_s)
            if sin_senal:
                snap["online"] = False
                snap["state"] = "DESCONECTADO"
                if self._last_rx > 0.0 and not self._reporto_caida:
                    log.warning("Pérdida de señal con %s (>%.1fs)", self._source, self._timeout_s)
                    self._reporto_caida = True

            snap["umbral_alarma_cm"] = self._umbral_alarma_cm
            snap["alarma"] = bool(
                snap["online"]
                and (snap["state"] == "EVADIENDO" or snap["distance_cm"] <= self._umbral_alarma_cm)
            )
            return snap

    def send_command(self, cmd: RoverCommand):
        if self._source:
            self._source.send_command(cmd)

    def shutdown(self):
        if self._source:
            self._source.stop()
            log.info("Monitor detenido correctamente")

    def __str__(self) -> str:
        return f"RoverMonitor(source={self._source}, estado={self._latest.state})"