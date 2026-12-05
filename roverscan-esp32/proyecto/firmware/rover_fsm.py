import time
import config


class RoverFSM:
    """Máquina de estados del rover: navegación a meta, odometría 2D y rodeo."""

    def __init__(self, motors, sensor, servo, led, umbral_cm=25, speed_pct=75,
                 scan_angles=(30, 90, 150)):
        # Composición: el rover se construye usando objetos de hardware
        self.motors = motors
        self.sensor = sensor
        self.servo = servo
        self.led = led

        self.umbral_cm = umbral_cm
        self.speed_pct = speed_pct
        self.scan_angles = scan_angles

        self._reiniciar_mision(config.DEFAULT_GOAL_CM)
        self.servo.set_angle(self.scan_angles[1])

    def _reiniciar_mision(self, meta_cm):
        self.meta_cm = max(20.0, float(meta_cm))
        self.state = "AVANZANDO"
        self.last_distance = 100.0
        self.evasiones = 0
        self.progreso_cm = 0.0
        self.x_cm = 0.0
        self.heading_deg = 0.0
        self.obs_x = None
        self.obs_y = None
        # Encapsulamiento del estado interno del rodeo
        self._pasos = []
        self._dir_x = -1.0
        self._t_paso = time.ticks_ms()
        self._t_prev = time.ticks_ms()

    def _alcanzar_meta(self):
        self.progreso_cm = self.meta_cm
        self._pasos = []
        self.state = "META_ALCANZADA"
        self.motors.stop()
        self.led.value(1)
        return True

    def _escanear_lado(self):
        ang_der, ang_centro, ang_izq = self.scan_angles
        self.servo.set_angle(ang_der)
        time.sleep_ms(320)
        der = self.sensor.distance_cm()

        self.servo.set_angle(ang_izq)
        time.sleep_ms(380)
        izq = self.sensor.distance_cm()

        self.servo.set_angle(ang_centro)
        time.sleep_ms(220)
        return "LEFT" if izq >= der else "RIGHT"

    def _planear_rodeo(self, lado):
        self._dir_x = -1.0 if lado == "LEFT" else 1.0
        g1, g2 = ("IZQ", "DER") if lado == "LEFT" else ("DER", "IZQ")
        t_giro = config.TURN_90_MS
        t_lado = config.DODGE_SIDE_MS
        t_pase = getattr(config, "DODGE_PASS_MS", 850)

        self._pasos = [
            (g1, t_giro), ("SALIR", t_lado), (g2, t_giro),
            ("REBASAR", t_pase),
            (g2, t_giro), ("REGRESAR", t_lado), (g1, t_giro),
        ]
        self._t_paso = time.ticks_ms()

    def _ejecutar_rodeo(self, now, dt_s):
        accion, duracion = self._pasos[0]
        avance = config.SPEED_CM_PER_SEC * dt_s
        terminado = time.ticks_diff(now, self._t_paso) >= duracion

        if accion == "IZQ":
            self.motors.turn_left(self.speed_pct)
        elif accion == "DER":
            self.motors.turn_right(self.speed_pct)
        elif accion == "SALIR":
            self.heading_deg = self._dir_x * 90.0
            self.motors.forward(self.speed_pct)
            self.x_cm += self._dir_x * avance
        elif accion == "REBASAR":
            self.heading_deg = 0.0
            self.motors.forward(self.speed_pct)
            self.progreso_cm += avance
            if self.progreso_cm >= self.meta_cm:
                return self._alcanzar_meta()
        elif accion == "REGRESAR":
            self.heading_deg = -self._dir_x * 90.0
            self.motors.forward(self.speed_pct)
            self.x_cm -= self._dir_x * avance
            if (self._dir_x < 0 and self.x_cm >= 0) or (self._dir_x > 0 and self.x_cm <= 0):
                terminado = True

        if terminado:
            if accion == "REGRESAR":
                self.x_cm = 0.0
            self._pasos.pop(0)
            self._t_paso = now
            if not self._pasos:
                self.heading_deg = 0.0
                self.state = "AVANZANDO"
                self.led.value(0)
                return True
        return False

    def step(self):
        now = time.ticks_ms()
        dt_s = time.ticks_diff(now, self._t_prev) / 1000.0
        self._t_prev = now

        if self.state in ("DETENIDO", "META_ALCANZADA"):
            self.motors.stop()
            self.led.value(1 if self.state == "META_ALCANZADA" else 0)
            return False

        if self._pasos:
            return self._ejecutar_rodeo(now, dt_s)

        self.last_distance = self.sensor.distance_cm()
        if self.last_distance <= self.umbral_cm:
            self.motors.stop()
            self.state = "EVADIENDO"
            self.led.value(1)
            self.evasiones += 1
            self.obs_x = round(self.x_cm, 1)
            self.obs_y = round(self.progreso_cm + self.last_distance, 1)
            self._planear_rodeo(self._escanear_lado())
            self._t_prev = time.ticks_ms()
            return True

        self.motors.forward(self.speed_pct)
        self.progreso_cm += config.SPEED_CM_PER_SEC * dt_s
        if self.progreso_cm >= self.meta_cm:
            return self._alcanzar_meta()
        return False

    def apply_command(self, data):
        action = data.get("action", "").upper()
        if action == "STOP":
            self.state = "DETENIDO"
            self.motors.stop()
        elif action == "START":
            if self.state == "META_ALCANZADA":
                self._reiniciar_mision(self.meta_cm)
            else:
                self.state = "EVADIENDO" if self._pasos else "AVANZANDO"
                self._t_paso = self._t_prev = time.ticks_ms()
        elif action == "SET_GOAL":
            self._reiniciar_mision(data.get("meta_cm", config.DEFAULT_GOAL_CM))
        elif action == "SET_SPEED":
            self.speed_pct = max(30, min(100, int(data.get("speed_pct", 75))))

    def telemetry_dict(self, rssi=-99):
        return {
            "state": self.state,
            "distance_cm": round(self.last_distance, 1),
            "evasiones": self.evasiones,
            "progreso_cm": round(self.progreso_cm, 1),
            "x_cm": round(self.x_cm, 1),
            "heading_deg": round(self.heading_deg, 1),
            "obs_x": self.obs_x,
            "obs_y": self.obs_y,
            "meta_cm": round(self.meta_cm, 1),
            "speed_pct": self.speed_pct,
            "rssi": rssi,
        }

    def __str__(self):
        return "RoverFSM(estado={}, pos=({:.1f},{:.1f})/{:.0f}cm)".format(
            self.state, self.x_cm, self.progreso_cm, self.meta_cm
        )