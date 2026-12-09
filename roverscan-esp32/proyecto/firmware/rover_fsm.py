import math
import time
import config
from config import CommandPayloadError, HardwareConfigError
from drivers import DistanceSensor


class RoverFSM:
    """Maquina de estados con barrido polar, filtro de huecos y rodeo dinamico 90 deg."""

    def __init__(self, motors, sensor, servo, led, env_sensor=None):
        if not isinstance(sensor, DistanceSensor):
            raise HardwareConfigError("sensor debe heredar de DistanceSensor")
        self.motors = motors
        self.sensor = sensor
        self.servo = servo
        self.led = led
        self.env_sensor = env_sensor
        self._speed_pct = config.DEFAULT_SPEED_PCT
        self._meta_cm = float(config.DEFAULT_GOAL_CM)
        self._reset(config.DEFAULT_GOAL_CM)

    @property
    def speed_pct(self):
        return self._speed_pct

    @speed_pct.setter
    def speed_pct(self, value):
        try:
            val = int(value)
        except (ValueError, TypeError):
            raise CommandPayloadError("Velocidad no numerica: {}".format(value))
        if not (30 <= val <= 100):
            raise CommandPayloadError("Velocidad fuera de 30-100: {}".format(val))
        self._speed_pct = val

    @property
    def meta_cm(self):
        return self._meta_cm

    @meta_cm.setter
    def meta_cm(self, value):
        try:
            val = float(value)
        except (ValueError, TypeError):
            raise CommandPayloadError("Meta no numerica: {}".format(value))
        if not (20.0 <= val <= 1000.0):
            raise CommandPayloadError("Meta fuera de 20-1000 cm: {}".format(val))
        self._meta_cm = val

    @property
    def proximity_alarm(self):
        return self.sensor.healthy and (self.last_distance <= config.UMBRAL_CM)

    def __str__(self):
        return "RoverFSM[{} | {:.1f}/{:.1f}cm | dist={:.1f}cm | ev={}]".format(
            self.state, self.progreso_cm, self._meta_cm, self.last_distance, self.evasiones
        )

    def _reset(self, meta_cm):
        self.meta_cm = meta_cm
        self.state = "AVANZANDO"
        self.last_distance = 100.0
        self.evasiones = 0
        self.progreso_cm = 0.0
        self.x_cm = 0.0
        self.heading_deg = 0.0
        self.obs_x = None
        self.obs_y = None
        self._pasos = []
        self._dir_x = -1.0
        self._ang_pared = config.WALL_ANGLES[0]
        self._libres = 0
        self._hits = 0
        self._vio_caja = False
        self._t_salir_ms = 0.0
        self._t_paso = self._t_prev = self._t_sonar = time.ticks_ms()
        self.servo.angle = config.SCAN_ANGLES[1]
        self.led.on = False

    def _meta(self):
        self.progreso_cm = self._meta_cm
        self._pasos = []
        self.state = "META_ALCANZADA"
        self.motors.stop()
        self.servo.angle = config.SCAN_ANGLES[1]
        self.led.on = True
        return True

    def _escanear(self):
        invertido = config.SCAN_ANGLES[0] > config.SCAN_ANGLES[2]
        step = max(5, int(config.SCAN_STEP_DEG))
        lecturas = []

        self.servo.angle = 10
        time.sleep_ms(260)
        for ang in range(10, 171, step):
            self.servo.angle = ang
            time.sleep_ms(45)
            rel = (ang - 90) if invertido else (90 - ang)
            lecturas.append((rel, self.sensor.distance_cm(3)))

        self.servo.angle = config.SCAN_ANGLES[1]
        time.sleep_ms(200)

        grupos, ini = [], None
        for i, (_, d) in enumerate(lecturas):
            if d >= config.GAP_FREE_CM:
                if ini is None:
                    ini = i
            elif ini is not None:
                grupos.append((ini, i - 1))
                ini = None
        if ini is not None:
            grupos.append((ini, len(lecturas) - 1))

        candidatos, n_tot = [], len(lecturas)
        for a, b in grupos:
            n = b - a + 1
            centro = (lecturas[a][0] + lecturas[b][0]) / 2.0
            avg_d = sum(lecturas[k][1] for k in range(a, b + 1)) / n
            span = n * step
            if a == 0 or b == n_tot - 1:
                if n < 2:
                    continue
                if a == 0 and b == n_tot - 1:
                    ancho = 200.0
                else:
                    d_ref = lecturas[b + 1][1] if a == 0 else lecturas[a - 1][1]
                    ancho = max(100.0, 2.0 * d_ref * math.sin(math.radians(span / 2.0)))
            else:
                r_ref = min(lecturas[a - 1][1], lecturas[b + 1][1])
                ancho = 2.0 * r_ref * math.sin(math.radians(span / 2.0))
                if ancho < config.MIN_GAP_CM:
                    print("Hueco descartado:", round(centro), "deg,", round(ancho, 1), "cm")
                    continue
            score = min(ancho, 90.0) + avg_d * 0.25 - abs(centro) * 1.4
            candidatos.append((score, centro, ancho))

        if not candidatos:
            s_izq = sum(d for r, d in lecturas if r < 0)
            s_der = sum(d for r, d in lecturas if r > 0)
            return "LEFT" if s_izq >= s_der else "RIGHT"

        candidatos.sort(key=lambda x: x[0], reverse=True)
        _, centro, ancho = candidatos[0]
        lado = "LEFT" if centro <= 0 else "RIGHT"
        print("Ruta elegida:", lado, round(centro), "deg,", round(ancho, 1), "cm")
        return lado

    def _iniciar_paso(self):
        self._libres = 0
        self._vio_caja = False
        acc = self._pasos[0][0]
        if acc in ("PAUSA", "PAUSA_PARED"):
            self.motors.stop()
        if acc in ("PAUSA_PARED", "SALIR_MEDIR", "REBASAR"):
            self.servo.angle = self._ang_pared
        elif acc == "MARGEN":
            self.servo.angle = config.SCAN_ANGLES[1]
        self._t_paso = self._t_sonar = time.ticks_ms()

    def _planear_rodeo(self, lado):
        p = config.STEP_PAUSE_MS
        self._t_salir_ms = 0.0
        if lado == "LEFT":
            self._dir_x = -1.0
            g1, t1 = "IZQ", config.TURN_LEFT_90_MS
            g2, t2 = "DER", config.TURN_RIGHT_90_MS
            self._ang_pared = config.WALL_ANGLES[0]
        else:
            self._dir_x = 1.0
            g1, t1 = "DER", config.TURN_RIGHT_90_MS
            g2, t2 = "IZQ", config.TURN_LEFT_90_MS
            self._ang_pared = config.WALL_ANGLES[1]

        self._pasos = [
            (g1, t1), ("PAUSA_PARED", max(p, 280)),
            ("SALIR_MEDIR", config.MAX_WIDTH_SCAN_MS),
            ("SALIR_MARGEN", config.DODGE_WIDTH_MARGIN_MS), ("PAUSA", p),
            (g2, t2), ("PAUSA", p),
            ("REBASAR", 0), ("MARGEN", config.DODGE_MARGIN_MS), ("PAUSA", p),
            (g2, t2), ("PAUSA", p), ("REGRESAR", 0), ("PAUSA", p),
            (g1, t1), ("PAUSA", p),
        ]
        self._iniciar_paso()

    def _ejecutar_paso(self, now, dt_s):
        acc, dur = self._pasos[0]
        av = config.SPEED_CM_PER_SEC * dt_s
        elapsed = time.ticks_diff(now, self._t_paso)
        done = False

        if acc in ("SALIR_MEDIR", "SALIR_MARGEN"):
            self.heading_deg = self._dir_x * 90.0
            self.motors.forward(self._speed_pct)
            self.x_cm += self._dir_x * av
            self._t_salir_ms += dt_s * 1000.0
            if acc == "SALIR_MEDIR" and time.ticks_diff(now, self._t_sonar) >= 45:
                self._t_sonar = now
                self.last_distance = self.sensor.distance_cm(1)
                self._libres = self._libres + 1 if self.last_distance > config.FRONT_CLEAR_CM else 0
            done = elapsed >= dur or (acc == "SALIR_MEDIR" and self._libres >= 2)

        elif acc == "REBASAR":
            self.heading_deg = 0.0
            self.motors.forward(self._speed_pct)
            self.progreso_cm += av
            if self.progreso_cm >= self._meta_cm:
                return self._meta()
            if elapsed >= 250 and time.ticks_diff(now, self._t_sonar) >= 55:
                self._t_sonar = now
                self.last_distance = self.sensor.distance_cm(1)
                if not self._vio_caja:
                    if self.last_distance <= config.SIDE_CLEAR_CM:
                        self._vio_caja, self._libres = True, 0
                else:
                    self._libres = self._libres + 1 if self.last_distance > config.SIDE_CLEAR_CM else 0
            done = (self._vio_caja and self._libres >= 3) or (not self._vio_caja and elapsed >= 1300)

        elif acc == "REGRESAR":
            self.heading_deg = -self._dir_x * 90.0
            self.motors.forward(self._speed_pct)
            self.x_cm -= self._dir_x * av
            done = elapsed >= int(self._t_salir_ms * config.RETURN_TIME_RATIO)

        else:
            done = elapsed >= dur
            if acc == "IZQ":
                self.motors.turn_left(self._speed_pct)
            elif acc == "DER":
                self.motors.turn_right(self._speed_pct)
            elif acc == "MARGEN":
                self.heading_deg = 0.0
                self.motors.forward(self._speed_pct)
                self.progreso_cm += av
                if self.progreso_cm >= self._meta_cm:
                    return self._meta()

        if done:
            if acc == "REGRESAR":
                self.x_cm = 0.0
            self._pasos.pop(0)
            if self._pasos:
                self._iniciar_paso()
            else:
                self.heading_deg = 0.0
                self.state = "AVANZANDO"
                self.led.on = False
                return True
        return False

    def step(self):
        now = time.ticks_ms()
        dt_s = time.ticks_diff(now, self._t_prev) / 1000.0
        self._t_prev = now

        if self.state in ("DETENIDO", "META_ALCANZADA"):
            self.motors.stop()
            self.led.on = (self.state == "META_ALCANZADA")
            return False

        if self._pasos:
            return self._ejecutar_paso(now, dt_s)

        self.last_distance = self.sensor.distance_cm(1)
        self._hits = self._hits + 1 if self.proximity_alarm else 0
        if self._hits >= 2:
            self._hits = 0
            self.motors.stop()
            self.state = "EVADIENDO"
            self.led.on = True
            self.evasiones += 1
            self.obs_x = round(self.x_cm, 1)
            self.obs_y = round(self.progreso_cm + self.last_distance, 1)
            self._planear_rodeo(self._escanear())
            self._t_prev = time.ticks_ms()
            return True

        self.motors.forward(self._speed_pct)
        self.progreso_cm += config.SPEED_CM_PER_SEC * dt_s
        return self._meta() if self.progreso_cm >= self._meta_cm else False

    def is_busy(self):
        if self._pasos:
            return self._pasos[0][0] not in ("PAUSA", "PAUSA_PARED")
        return self.state == "AVANZANDO" and self.sensor.healthy and (
            self.last_distance <= config.UMBRAL_CM + 25.0
        )

    def apply_command(self, data):
        if not isinstance(data, dict) or "action" not in data:
            raise CommandPayloadError("Falta campo 'action'")
        act = str(data["action"]).upper()
        if act == "STOP":
            self.state = "DETENIDO"
            self.motors.stop()
        elif act == "START":
            if self.state == "META_ALCANZADA":
                self._reset(self._meta_cm)
            else:
                self.state = "EVADIENDO" if self._pasos else "AVANZANDO"
                self._t_paso = self._t_prev = self._t_sonar = time.ticks_ms()
                self._libres = self._hits = 0
        elif act == "SET_GOAL":
            if "meta_cm" not in data:
                raise CommandPayloadError("SET_GOAL requiere 'meta_cm'")
            self._reset(data["meta_cm"])
        elif act == "SET_SPEED":
            if "speed_pct" not in data:
                raise CommandPayloadError("SET_SPEED requiere 'speed_pct'")
            self.speed_pct = data["speed_pct"]
        else:
            raise CommandPayloadError("Accion desconocida: {}".format(act))

    def telemetry(self, rssi=-99):
        data = {
            "state": self.state,
            "distance_cm": round(self.last_distance, 1),
            "evasiones": self.evasiones,
            "progreso_cm": round(self.progreso_cm, 1),
            "x_cm": round(self.x_cm, 1),
            "heading_deg": round(self.heading_deg, 1),
            "obs_x": self.obs_x,
            "obs_y": self.obs_y,
            "meta_cm": round(self._meta_cm, 1),
            "speed_pct": self._speed_pct,
            "rssi": rssi,
            "sonar_ok": self.sensor.healthy,
        }
        if self.env_sensor is not None:
            data["temp_c"] = round(self.env_sensor.temp_c, 1)
            data["hum_pct"] = round(self.env_sensor.hum_pct, 1)
            data["dht_ok"] = self.env_sensor.healthy
        return data
