import time
import config


class RoverFSM:
    """Máquina de estados local para navegación hacia una meta con rodeo de obstáculos."""

    def __init__(self, motors, sensor, servo, led, umbral_cm=25, speed_pct=75,
                 scan_angles=(30, 90, 150)):
        self.motors = motors
        self.sensor = sensor
        self.servo = servo
        self.led = led

        self.umbral_cm = umbral_cm
        self.speed_pct = speed_pct
        self.scan_angles = scan_angles

        self.state = "AVANZANDO"
        self.last_distance = 100.0
        self.evasiones = 0

        # Control de meta (odometría por tiempo)
        self.meta_cm = config.DEFAULT_GOAL_CM
        self.progreso_cm = 0.0
        self._last_step_ms = time.ticks_ms()

        self.servo.set_angle(90)

    def _scan_and_choose_side(self):
        """Escanea derecha (30°) e izquierda (150°) y devuelve 'LEFT' o 'RIGHT'."""
        self.servo.set_angle(30)
        time.sleep_ms(350)
        dist_right = self.sensor.distance_cm()

        self.servo.set_angle(150)
        time.sleep_ms(400)
        dist_left = self.sensor.distance_cm()

        self.servo.set_angle(90)
        time.sleep_ms(250)

        return "LEFT" if dist_left >= dist_right else "RIGHT"

    def _execute_detour(self, side):
        """Maniobra de rodeo: gira 90°, libra el obstáculo y vuelve paralelo a la ruta."""
        if side == "LEFT":
            self.motors.turn_left(self.speed_pct)
            time.sleep_ms(config.TURN_90_MS)
            self.motors.forward(self.speed_pct)
            time.sleep_ms(config.DODGE_SIDE_MS)
            self.motors.turn_right(self.speed_pct)
            time.sleep_ms(config.TURN_90_MS)
        else:
            self.motors.turn_right(self.speed_pct)
            time.sleep_ms(config.TURN_90_MS)
            self.motors.forward(self.speed_pct)
            time.sleep_ms(config.DODGE_SIDE_MS)
            self.motors.turn_left(self.speed_pct)
            time.sleep_ms(config.TURN_90_MS)

        self.motors.stop()

    def step(self):
        """Ejecuta un ciclo de control. Devuelve True si ocurrió un evento importante."""
        now = time.ticks_ms()
        dt_s = time.ticks_diff(now, self._last_step_ms) / 1000.0
        self._last_step_ms = now

        # 1. Estados detenidos (pausa manual o meta alcanzada)
        if self.state == "DETENIDO":
            self.motors.stop()
            self.led.value(0)
            return False

        if self.state == "META_ALCANZADA":
            self.motors.stop()
            self.led.value(1)
            return False

        # 2. Lectura de distancia frontal
        self.last_distance = self.sensor.distance_cm()

        # 3. Detección y rodeo de obstáculo
        if self.last_distance <= self.umbral_cm:
            self.state = "EVADIENDO"
            self.motors.stop()
            self.led.value(1)
            self.evasiones += 1

            side = self._scan_and_choose_side()
            self._execute_detour(side)

            self.led.value(0)
            self.state = "AVANZANDO"
            self._last_step_ms = time.ticks_ms()  # No contar tiempo de giro como avance
            return True

        # 4. Avance hacia la meta
        self.state = "AVANZANDO"
        self.led.value(0)
        self.motors.forward(self.speed_pct)

        self.progreso_cm += config.SPEED_CM_PER_SEC * dt_s
        if self.progreso_cm >= self.meta_cm:
            self.progreso_cm = self.meta_cm
            self.state = "META_ALCANZADA"
            self.motors.stop()
            self.led.value(1)
            return True

        return False

    def apply_command(self, data):
        """Procesa comandos recibidos desde el Dashboard vía MQTT."""
        action = data.get("action", "").upper()

        if action == "STOP":
            self.state = "DETENIDO"
            self.motors.stop()
        elif action == "START":
            if self.state == "META_ALCANZADA":
                self.progreso_cm = 0.0
            self.state = "AVANZANDO"
            self._last_step_ms = time.ticks_ms()
        elif action == "SET_GOAL":
            nueva_meta = float(data.get("meta_cm", config.DEFAULT_GOAL_CM))
            self.meta_cm = max(20.0, nueva_meta)
            self.progreso_cm = 0.0
            self.evasiones = 0
            self.state = "AVANZANDO"
            self._last_step_ms = time.ticks_ms()
        elif action == "SET_SPEED":
            self.speed_pct = max(30, min(100, int(data.get("speed_pct", 75))))

    def telemetry_dict(self, rssi=-99):
        return {
            "state": self.state,
            "distance_cm": round(self.last_distance, 1),
            "evasiones": self.evasiones,
            "progreso_cm": round(self.progreso_cm, 1),
            "meta_cm": round(self.meta_cm, 1),
            "speed_pct": self.speed_pct,
            "rssi": rssi,
        }