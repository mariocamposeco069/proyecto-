import time
import config


class RoverFSM:
    """Máquina de estados del rover con rebase dinámico usando el servo lateral."""

    def __init__(self, motors, sensor, servo, led, umbral_cm=25, speed_pct=90,
                 scan_angles=(30, 90, 150)):
        self.motors = motors
        self.sensor = sensor
        self.servo = servo
        self.led = led

        self.umbral_cm = umbral_cm
        self.speed_pct = speed_pct
        self.scan_angles = scan_angles  # (derecha, centro, izquierda)
        self.side_clear_cm = getattr(config, "SIDE_CLEAR_CM", 45.0)

        self._reiniciar_mision(config.DEFAULT_GOAL_CM)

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

        self._pasos = []
        self._dir_x = -1.0
        self._ang_pared = self.scan_angles[0]
        self._libres = 0
        now = time.ticks_ms()
        self._t_paso = now
        self._t_prev = now
        self._t_sonar = now
        self.servo.set_angle(self.scan_angles[1])

    def _alcanzar_meta(self):
        self.progreso_cm = self.meta_cm
        self._pasos = []
        self.state = "META_ALCANZADA"
        self.motors.stop()
        self.servo.set_angle(self.scan_angles[1])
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

    def _iniciar_paso(self, now):
        self._t_paso = now
        self._libres = 0
        accion = self._pasos[0][0]
        if accion == "REBASAR":
            self.servo.set_angle(self._ang_pared)
        elif accion == "MARGEN":
            self.servo.set_angle(self.scan_angles[1])

    def _planear_rodeo(self, lado):
        ang_der, _, ang_izq = self.scan_angles
        if lado == "LEFT":
            self._dir_x = -1.0
            g1, g2 = "IZQ", "DER"
            self._ang_pared = ang_der   # Salimos a la izquierda: la pared queda a la derecha
        else:
            self._dir_x = 1.0
            g1, g2 = "DER", "IZQ"
            self._ang_pared = ang_izq   # Salimos a la derecha: la pared queda a la izquierda

        t_giro = config.TURN_90_MS
        t_lado = config.DODGE_SIDE_MS
        t_margen = getattr(config, "DODGE_MARGIN_MS", 500)

        self._pasos = [
            (g1, t_giro),
            ("SALIR", t_lado),
            (g2, t_giro),
            ("REBASAR", 0),          # Duración dinámica controlada por el HC-SR04 lateral
            ("MARGEN", t_margen),    # Avance extra para librar las llantas traseras
            (g2, t_giro),
            ("REGRESAR", t_lado),
            (g1, t_giro),
        ]
        self._iniciar_paso(time.ticks_ms())

    def _ejecutar_rodeo(self, now, dt_s):
        accion, duracion = self._pasos[0]
        avance = config.SPEED_CM_PER_SEC * dt_s
        terminado = False

        if accion == "REBASAR":
            self.heading_deg = 0.0
            self.motors.forward(self.speed_pct)
            self.progreso_cm += avance
            if self.progreso_cm >= self.meta_cm:
                return self._alcanzar_meta()

            # Espera 350 ms a que termine de girar el servo y lee cada 60 ms
            if (time.ticks_diff(now, self._t_paso) >= 350
                    and time.ticks_diff(now, self._t_sonar) >= 60):
                self._t_sonar = now
                self.last_distance = self.sensor.distance_cm()
                if self.last_distance > self.side_clear_cm:
                    self._libres += 1
                else:
                    self._libres = 0
            terminado = self._libres >= 3

        else:
            terminado = time.ticks_diff(now, self._t_paso) >= duracion
            if accion == "IZQ":
                self.motors.turn_left(self.speed_pct)
            elif accion == "DER":
                self.motors.turn_right(self.speed_pct)
            elif accion == "SALIR":
                self.heading_deg = self._dir_x * 90.0
                self.motors.forward(self.speed_pct)
                self.x_cm += self._dir_x * avance
            elif accion == "MARGEN":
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
            if self._pasos:
                self._iniciar_paso(now)
            else:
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
                now = time.ticks_ms()
                self._t_paso = now
                self._t_prev = now
                self._libres = 0
        elif action == "SET_GOAL":
            self._reiniciar_mision(data.get("meta_cm", config.DEFAULT_GOAL_CM))
        elif action == "SET_SPEED":
            self.speed_pct = max(30, min(100, int(data.get("speed_pct", 90))))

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
