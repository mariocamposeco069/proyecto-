import json
import random
import threading
import time
from typing import Callable, Optional
import paho.mqtt.client as mqtt

from contracts import RoverCommand, RoverTelemetry

TOPIC_TELEMETRY = "roverscan/telemetry"
TOPIC_COMMAND = "roverscan/command"


class SimulatedRoverSource:
    """Fuente simulada para pruebas sin hardware."""

    def __init__(self):
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._cb: Optional[Callable[[RoverTelemetry], None]] = None
        self._state = "AVANZANDO"
        self._progreso = 0.0
        self._meta = 150.0
        self._evasiones = 0
        self._speed = 75

    def start(self, on_telemetry: Callable[[RoverTelemetry], None]):
        self._cb = on_telemetry
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False

    def send_command(self, cmd: RoverCommand):
        action = cmd.action.upper()
        if action == "STOP":
            self._state = "DETENIDO"
        elif action == "START":
            if self._state == "META_ALCANZADA":
                self._progreso = 0.0
            self._state = "AVANZANDO"
        elif action == "SET_GOAL":
            self._meta = max(20.0, float(cmd.meta_cm))
            self._progreso = 0.0
            self._evasiones = 0
            self._state = "AVANZANDO"
        elif action == "SET_SPEED":
            self._speed = cmd.speed_pct

    def _loop(self):
        while self._running:
            dist = round(random.uniform(18.0, 95.0), 1)
            if self._state == "AVANZANDO":
                if dist <= 25.0:
                    self._state = "EVADIENDO"
                    self._evasiones += 1
                else:
                    self._progreso += 6.0
                    if self._progreso >= self._meta:
                        self._progreso = self._meta
                        self._state = "META_ALCANZADA"
            elif self._state == "EVADIENDO":
                self._state = "AVANZANDO"

            if self._cb:
                self._cb(RoverTelemetry(
                    state=self._state,
                    distance_cm=dist,
                    evasiones=self._evasiones,
                    progreso_cm=round(self._progreso, 1),
                    meta_cm=round(self._meta, 1),
                    speed_pct=self._speed,
                    rssi=-42,
                    online=True,
                    mode="SIMULADO",
                ))
            time.sleep(0.5)


class MqttRoverSource:
    """Fuente real conectada al ESP32 vía broker MQTT."""

    def __init__(self, broker: str, port: int = 1883):
        self.broker = broker
        self.port = port
        self._cb: Optional[Callable[[RoverTelemetry], None]] = None
        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        client.subscribe(TOPIC_TELEMETRY)

    def _on_message(self, client, userdata, msg):
        try:
            data = json.loads(msg.payload.decode())
            if self._cb:
                self._cb(RoverTelemetry(
                    state=str(data.get("state", "DESCONOCIDO")),
                    distance_cm=float(data.get("distance_cm", 0.0)),
                    evasiones=int(data.get("evasiones", 0)),
                    progreso_cm=float(data.get("progreso_cm", 0.0)),
                    meta_cm=float(data.get("meta_cm", 150.0)),
                    speed_pct=int(data.get("speed_pct", 75)),
                    rssi=int(data.get("rssi", -99)),
                    online=True,
                    mode="REAL",
                ))
        except Exception as exc:
            print("Error parseando telemetría MQTT:", exc)

    def start(self, on_telemetry: Callable[[RoverTelemetry], None]):
        self._cb = on_telemetry
        self._client.connect_async(self.broker, self.port, keepalive=30)
        self._client.loop_start()

    def stop(self):
        self._client.loop_stop()
        self._client.disconnect()

    def send_command(self, cmd: RoverCommand):
        self._client.publish(TOPIC_COMMAND, json.dumps(cmd.to_dict()))