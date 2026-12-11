import json
import random
import threading
import time
import paho.mqtt.client as mqtt

from contracts import RoverSource, TelemetryFrame
from excepciones import DesconexionError, TelemetriaCorruptaError, ValorInvalidoError


class MQTTRoverSource(RoverSource):
    """Fuente real conectada al ESP32 mediante broker MQTT."""

    def __init__(self, broker, port, client_id, topic_telemetry, topic_command, on_corrupt=None):
        self._broker, self._port = broker, int(port)
        self._topic_tel, self._topic_cmd = topic_telemetry, topic_command
        self.on_corrupt = on_corrupt
        self._lock = threading.Lock()
        self._pending = None
        self._connected = False

        if hasattr(mqtt, "CallbackAPIVersion"):
            self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id=client_id)
        else:
            self._client = mqtt.Client(client_id=client_id)

        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message

    @property
    def mode_name(self): return "mqtt"
    @property
    def is_connected(self): return self._connected

    def _on_connect(self, client, userdata, flags, rc):
        self._connected = (rc == 0)
        if self._connected:
            client.subscribe(self._topic_tel)

    def _on_disconnect(self, client, userdata, rc):
        self._connected = False

    def _on_message(self, client, userdata, msg):
        try:
            frame = TelemetryFrame.from_dict(json.loads(msg.payload.decode("utf-8")))
        except (UnicodeDecodeError, json.JSONDecodeError, TelemetriaCorruptaError) as exc:
            if self.on_corrupt:
                self.on_corrupt(str(exc))
            return
        with self._lock:
            self._pending = frame

    def connect(self):
        try:
            self._client.connect_async(self._broker, self._port, keepalive=30)
            self._client.loop_start()
        except OSError as exc:
            raise DesconexionError(f"Error iniciando MQTT: {exc}") from exc

    def disconnect(self):
        self._connected = False
        try:
            self._client.loop_stop()
            self._client.disconnect()
        except OSError:
            pass

    def read_telemetry(self):
        with self._lock:
            frame, self._pending = self._pending, None
            return frame

    def send_command(self, cmd):
        if not self._connected:
            raise DesconexionError("Broker MQTT desconectado")
        info = self._client.publish(self._topic_cmd, json.dumps(cmd.to_payload()))
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            raise DesconexionError(f"Error publicando comando (rc={info.rc})")

    def __str__(self):
        return f"MQTTRoverSource({self._broker}:{self._port}, ok={self._connected})"


class SimulatedRoverSource(RoverSource):
    """Simulador 1:1 del rover con DHT11 y fallos inyectables de sensores."""

    def __init__(self, meta_cm=150.0, speed_pct=90):
        self._lock = threading.Lock()
        self._connected = False
        self._speed_pct = speed_pct
        self._sonar_ok = self._dht_ok = True
        self._temp_c, self._hum_pct = 27.0, 62.0
        self._obs_y_pos = 75.0
        self._reset(meta_cm)

    def _reset(self, meta_cm):
        self._meta_cm = meta_cm
        self._state = "AVANZANDO"
        self._progreso = self._x_cm = self._heading = 0.0
        self._distance = 120.0
        self._evasiones = self._phase = 0
        self._obs_x = self._obs_y = None
        self._dodged = False
        self._last_t = time.monotonic()

    @property
    def mode_name(self): return "sim"
    @property
    def is_connected(self): return self._connected

    def connect(self):
        self._connected = True
        self._last_t = time.monotonic()

    def disconnect(self):
        self._connected = False

    def set_sensor_health(self, sensor, ok):
        with self._lock:
            if sensor == "sonar": self._sonar_ok = bool(ok)
            elif sensor == "dht": self._dht_ok = bool(ok)
            else: raise ValorInvalidoError(f"Sensor desconocido: {sensor}")

    def read_telemetry(self):
        if not self._connected:
            return None
        with self._lock:
            now = time.monotonic()
            dt = min(0.5, max(0.01, now - self._last_t))
            self._last_t = now
            av = 55.1 * (self._speed_pct / 90.0) * 0.45 * dt

            if self._dht_ok:
                self._temp_c = max(22.0, min(34.0, self._temp_c + random.uniform(-0.15, 0.15)))
                self._hum_pct = max(40.0, min(85.0, self._hum_pct + random.uniform(-0.4, 0.4)))

            if self._state == "AVANZANDO":
                self._heading = 0.0
                if self._sonar_ok and not self._dodged and self._progreso < self._obs_y_pos:
                    self._distance = max(10.0, self._obs_y_pos - self._progreso)
                    if self._distance <= 28.0:
                        self._state, self._phase = "EVADIENDO", 1
                        self._evasiones += 1
                        self._obs_x, self._obs_y = round(self._x_cm, 1), round(self._obs_y_pos, 1)
                else:
                    self._distance = 200.0
                if self._state == "AVANZANDO":
                    self._progreso += av
                    if self._progreso >= self._meta_cm:
                        self._progreso, self._state = self._meta_cm, "META_ALCANZADA"

            elif self._state == "EVADIENDO":
                if self._phase == 1:
                    self._heading, self._x_cm, self._distance = -90.0, self._x_cm - av, (32.0 if self._sonar_ok else 200.0)
                    if self._x_cm <= -30.0: self._phase = 2
                elif self._phase == 2:
                    self._heading, self._progreso, self._distance = 0.0, self._progreso + av, (26.0 if self._sonar_ok else 200.0)
                    if self._progreso >= self._meta_cm: self._progreso, self._state = self._meta_cm, "META_ALCANZADA"
                    elif self._progreso >= self._obs_y_pos + 38.0: self._phase = 3
                elif self._phase == 3:
                    self._heading, self._x_cm, self._distance = 90.0, self._x_cm + av, 180.0
                    if self._x_cm >= 0.0:
                        self._x_cm = self._heading = 0.0
                        self._dodged, self._phase, self._state = True, 0, "AVANZANDO"

            return TelemetryFrame(
                self._state, 200.0 if not self._sonar_ok else self._distance, self._evasiones,
                self._progreso, self._x_cm, self._heading, self._obs_x, self._obs_y,
                self._meta_cm, self._speed_pct, -48,
                self._sonar_ok, round(self._temp_c, 1), round(self._hum_pct, 1), self._dht_ok,
            )

    def send_command(self, cmd):
        if not self._connected:
            raise DesconexionError("Simulador desconectado")
        with self._lock:
            if cmd.action == "STOP": self._state = "DETENIDO"
            elif cmd.action == "START":
                if self._state == "META_ALCANZADA": self._reset(self._meta_cm)
                else: self._state = "EVADIENDO" if self._phase else "AVANZANDO"
                self._last_t = time.monotonic()
            elif cmd.action == "SET_GOAL": self._reset(cmd.meta_cm)
            elif cmd.action == "SET_SPEED": self._speed_pct = cmd.speed_pct

    def __str__(self):
        return f"SimulatedRoverSource(state={self._state}, sonar={self._sonar_ok}, dht={self._dht_ok})"