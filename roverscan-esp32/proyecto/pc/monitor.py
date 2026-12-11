import csv
import json
import logging
import os
import threading
import time
from collections import deque
from datetime import datetime

from contracts import RoverCommand, RoverSource
from excepciones import ConfiguracionError, DesconexionError, PersistenciaError


def load_config(path="config.json"):
    req = ("mode", "mqtt_broker", "mqtt_port", "mqtt_client_id", "topic_telemetry",
           "topic_command", "timeout_s", "umbral_cm", "csv_file", "log_file", "web_host", "web_port")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            cfg = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfiguracionError(f"Error leyendo {path}: {exc}") from exc
    missing = [k for k in req if not isinstance(cfg, dict) or k not in cfg]
    if missing:
        raise ConfiguracionError(f"Faltan llaves en {path}: {missing}")
    return cfg


class RoverMonitor:
    """Estacion terrestre: composicion con RoverSource, persistencia CSV/log y alarmas."""
    CSV_HEADERS = ["timestamp", "state", "distance_cm", "progreso_cm", "x_cm", "heading_deg",
                   "evasiones", "meta_cm", "speed_pct", "rssi", "sonar_ok", "temp_c", "hum_pct", "dht_ok"]

    def __init__(self, source, cfg):
        if not isinstance(source, RoverSource):
            raise ConfiguracionError("source debe heredar de RoverSource")
        self._source = source
        self._timeout_s = float(cfg["timeout_s"])
        self._umbral_cm = float(cfg["umbral_cm"])
        self._csv_file = str(cfg["csv_file"])
        self._log_file = str(cfg["log_file"])
        self._lock = threading.Lock()
        self._latest = None
        self._trail = deque(maxlen=250)
        self._recent_logs = deque(maxlen=20)
        self._last_rx = time.monotonic()
        self._timed_out = False
        self._prev_sonar = self._prev_dht = True
        self._running = False
        self._thread = None
        if hasattr(self._source, "on_corrupt"):
            self._source.on_corrupt = self.on_corrupt_packet
        self._logger = self._setup_logger()
        self._init_csv()

    def _setup_logger(self):
        log = logging.getLogger("RoverScan")
        log.setLevel(logging.INFO)
        if not log.handlers:
            fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
            try:
                fh = logging.FileHandler(self._log_file, encoding="utf-8")
            except OSError as exc:
                raise PersistenciaError(f"Error abriendo {self._log_file}: {exc}") from exc
            for h in (fh, logging.StreamHandler()):
                h.setFormatter(fmt)
                log.addHandler(h)
        return log

    def _log(self, level, msg):
        self._recent_logs.appendleft(f"[{datetime.now().strftime('%H:%M:%S')}][{level}] {msg}")
        getattr(self._logger, {"ERROR": "error", "WARN": "warning"}.get(level, "info"))(msg)

    def _init_csv(self):
        if os.path.exists(self._csv_file) and os.path.getsize(self._csv_file) > 0:
            return
        try:
            with open(self._csv_file, "w", newline="", encoding="utf-8") as fh:
                csv.writer(fh).writerow(self.CSV_HEADERS)
        except OSError as exc:
            raise PersistenciaError(f"Error creando CSV: {exc}") from exc

    def _append_csv(self, f):
        row = [datetime.now().isoformat(timespec="seconds"), f.state, f.distance_cm, f.progreso_cm,
               f.x_cm, f.heading_deg, f.evasiones, f.meta_cm, f.speed_pct, f.rssi,
               f.sonar_ok, f.temp_c, f.hum_pct, f.dht_ok]
        try:
            with open(self._csv_file, "a", newline="", encoding="utf-8") as fh:
                csv.writer(fh).writerow(row)
        except OSError as exc:
            raise PersistenciaError(f"Error escribiendo CSV: {exc}") from exc

    def _check_sensor(self, ok, prev, msg_fail, msg_ok):
        if not ok and prev: self._log("WARN", msg_fail)
        elif ok and not prev: self._log("INFO", msg_ok)
        return ok

    @property
    def source(self): return self._source

    def on_corrupt_packet(self, reason):
        self._log("WARN", f"Paquete corrupto descartado: {reason}")

    def start(self):
        self._source.connect()
        self._running, self._last_rx = True, time.monotonic()
        self._log("INFO", f"Monitor iniciado con {self._source}")
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread: self._thread.join(timeout=1.5)
        self._source.disconnect()
        self._log("INFO", "Monitor detenido")

    def switch_source(self, new_source):
        if not isinstance(new_source, RoverSource):
            raise ConfiguracionError("new_source debe heredar de RoverSource")
        with self._lock:
            self._source.disconnect()
            self._source = new_source
            if hasattr(self._source, "on_corrupt"):
                self._source.on_corrupt = self.on_corrupt_packet
            self._source.connect()
            self._latest, self._timed_out = None, False
            self._prev_sonar = self._prev_dht = True
            self._trail.clear()
            self._last_rx = time.monotonic()
        self._log("INFO", f"Fuente cambiada polimorficamente a {new_source}")

    def _poll_loop(self):
        while self._running:
            with self._lock:
                src = self._source
            frame, now = src.read_telemetry(), time.monotonic()
            if frame is not None:
                with self._lock:
                    if self._latest and frame.progreso_cm < self._latest.progreso_cm - 5.0:
                        self._trail.clear()
                    self._latest, self._last_rx = frame, now
                    self._trail.append({"x": frame.x_cm, "y": frame.progreso_cm})
                    was_out, self._timed_out = self._timed_out, False
                if was_out:
                    self._log("INFO", "Enlace de telemetria recuperado")
                self._prev_sonar = self._check_sensor(
                    frame.sonar_ok, self._prev_sonar,
                    "HC-SR04 DESCONECTADO: modo degradado", "HC-SR04 reconectado")
                self._prev_dht = self._check_sensor(
                    frame.dht_ok, self._prev_dht,
                    "DHT11 DESCONECTADO: velocidad sonido estandar",
                    f"DHT11 reconectado ({frame.temp_c}C/{frame.hum_pct}%)")
                try:
                    self._append_csv(frame)
                except PersistenciaError as exc:
                    self._log("ERROR", str(exc))
            elif (now - self._last_rx) > self._timeout_s and not self._timed_out:
                self._timed_out = True
                self._log("ERROR", str(DesconexionError(f"Timeout sin telemetria (>{self._timeout_s:.1f}s)")))
            time.sleep(0.25)

    def send_command(self, action, meta_cm=None, speed_pct=None):
        cmd = RoverCommand(action, meta_cm, speed_pct)
        with self._lock:
            self._source.send_command(cmd)
        self._log("INFO", f"Comando enviado: {cmd}")
        return cmd

    def snapshot(self):
        with self._lock:
            f, alerts = self._latest, []
            if self._timed_out: alerts.append("TIMEOUT: Sin telemetria del rover")
            if f:
                if not f.sonar_ok: alerts.append("HC-SR04 DESCONECTADO (odometria por tiempo)")
                elif f.distance_cm <= self._umbral_cm: alerts.append(f"ALARMA PROXIMIDAD: {f.distance_cm:.1f} cm")
                if not f.dht_ok: alerts.append("DHT11 DESCONECTADO (velocidad sonido estandar)")
            return {
                "mode": self._source.mode_name, "timed_out": self._timed_out,
                "connected": self._source.is_connected and not self._timed_out,
                "telemetry": None if f is None else f.to_dict(),
                "trail": list(self._trail), "alerts": alerts, "logs": list(self._recent_logs),
            }

    def __str__(self):
        return f"RoverMonitor(source={self._source}, timed_out={self._timed_out})"