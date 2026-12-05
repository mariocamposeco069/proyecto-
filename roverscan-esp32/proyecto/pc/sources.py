import json
import logging
import threading
import time
import paho.mqtt.client as mqtt

from contracts import RoverCommand, RoverSource, RoverTelemetry
from excepciones import ConexionRoverError, LecturaCorruptaError

log = logging.getLogger("RoverScan")
TOPIC_TELEMETRY = "roverscan/telemetry"
TOPIC_COMMAND = "roverscan/command"


class SimulatedRoverSource(RoverSource):
    """Hereda de RoverSource: simula el trayecto 2D rodeando un obstáculo."""
    mode = "SIMULADO"

    def __init__(self, meta_cm: float = 150.0):
        self._running = False
        self._cb = None
        self._speed = 75
        self._reset(meta_cm)

    def _reset(self, meta_cm: float):
        self._meta = max(30.0, float(meta_cm))
        self._state = "AVANZANDO"
        self._x = self._y = self._heading = 0.0
        self._evasiones = 0
        self._obs_x = self._obs_y = self._phase = None
        self._obs_meta = round(self._meta * 0.45, 1)
        self._evadido = False

    def start(self, on_telemetry):
        self._cb = on_telemetry
        self._running = True
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self):
        self._running = False

    def send_command(self, cmd: RoverCommand):
        if cmd.action == "STOP":
            self._state = "DETENIDO"
        elif cmd.action == "START":
            if self._state == "META_ALCANZADA":
                self._reset(self._meta)
            else:
                self._state = "EVADIENDO" if self._phase else "AVANZANDO"
        elif cmd.action == "SET_GOAL":
            self._reset(cmd.meta_cm)
        elif cmd.action == "SET_SPEED":
            self._speed = cmd.speed_pct

    def _loop(self):
        while self._running:
            dist = 90.0
            if self._state in ("AVANZANDO", "EVADIENDO"):
                if self._phase is None:
                    if not self._evadido:
                        dist = max(8.0, round(self._obs_meta - self._y, 1))
                        if dist <= 22.0:
                            self._state, self._phase, self._evadido = "EVADIENDO", "SALIR", True
                            self._evasiones += 1
                            self._obs_x, self._obs_y = 0.0, self._obs_meta
                    if self._phase is None:
                        self._heading = 0.0
                        self._y = min(self._meta, self._y + 5.5)
                        if self._y >= self._meta:
                            self._state = "META_ALCANZADA"
                elif self._phase == "SALIR":
                    self._heading, self._x = -90.0, max(-28.0, self._x - 5.5)
                    if self._x <= -28.0:
                        self._phase = "REBASAR"
                elif self._phase == "REBASAR":
                    self._heading, self._y = 0.0, min(self._meta, self._y + 5.5)
                    if self._y >= self._meta:
                        self._phase, self._state = None, "META_ALCANZADA"
                    elif self._y >= self._obs_meta + 22.0:
                        self._phase = "REGRESAR"
                elif self._phase == "REGRESAR":
                    self._heading, self._x = 90.0, min(0.0, self._x + 5.5)
                    if self._x >= 0.0:
                        self._heading, self._phase, self._state = 0.0, None, "AVANZANDO"

            if self._cb:
                self._cb(RoverTelemetry(
                    state=self._state, distance_cm=dist, evasiones=self._evasiones,
                    progreso_cm=round(self._y, 1), x_cm=round(self._x, 1),
                    heading_deg=self._heading, obs_x=self._obs_x, obs_y=self._obs_y,
                    meta_cm=self._meta, speed_pct=self._speed,
                    rssi=-42, online=True, mode=self.mode,
                ))
            time.sleep(0.25)


class MqttRoverSource(RoverSource):
    """Hereda de RoverSource: recibe telemetría real del ESP32 vía MQTT."""
    mode = "REAL"

    def __init__(self, broker: str, port: int = 1883):
        self.broker, self.port = broker, port
        self._cb = None
        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self._client.on_connect = lambda c, u, f, r, p: c.subscribe(TOPIC_TELEMETRY)
        self._client.on_message = self._on_message

    def _parsear(self, payload: bytes) -> RoverTelemetry:
        try:
            d = json.loads(payload.decode("utf-8"))
            return RoverTelemetry(
                state=str(d["state"]),
                distance_cm=float(d["distance_cm"]),
                evasiones=int(d.get("evasiones", 0)),
                progreso_cm=float(d.get("progreso_cm", 0)),
                x_cm=float(d.get("x_cm", 0)),
                heading_deg=float(d.get("heading_deg", 0)),
                obs_x=float(d["obs_x"]) if d.get("obs_x") is not None else None,
                obs_y=float(d["obs_y"]) if d.get("obs_y") is not None else None,
                meta_cm=float(d.get("meta_cm", 150)),
                speed_pct=int(d.get("speed_pct", 75)),
                rssi=int(d.get("rssi", -99)),
                online=True,
                mode=self.mode,
            )
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as err:
            raise LecturaCorruptaError(f"JSON inválido desde ESP32: {err}") from err

    def _on_message(self, client, userdata, msg):
        try:
            telemetria = self._parsear(msg.payload)
            if self._cb:
                self._cb(telemetria)
        except LecturaCorruptaError as err:
            log.warning("%s", err)

    def start(self, on_telemetry):
        self._cb = on_telemetry
        try:
            self._client.connect_async(self.broker, self.port, keepalive=30)
            self._client.loop_start()
            log.info("MQTT iniciado hacia %s:%s", self.broker, self.port)
        except OSError as err:
            log.error("Fallo iniciando MQTT: %s", err)
            raise ConexionRoverError(str(err)) from err

    def stop(self):
        try:
            self._client.loop_stop()
            self._client.disconnect()
        except OSError as err:
            log.warning("Error cerrando MQTT: %s", err)

    def send_command(self, cmd: RoverCommand):
        try:
            self._client.publish(TOPIC_COMMAND, json.dumps(cmd.to_dict()))
            log.info("Comando MQTT enviado: %s", cmd)
        except OSError as err:
            log.error("No se pudo enviar comando %s: %s", cmd, err)