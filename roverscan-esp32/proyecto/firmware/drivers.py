import time
import dht
from machine import Pin, PWM, time_pulse_us
import config
from config import HardwareConfigError, SensorReadError


class HardwareDevice:
    """Clase base abstracta para perifericos del rover."""
    def __init__(self, name):
        self._name = name
        self._healthy = True

    @property
    def name(self):
        return self._name

    @property
    def healthy(self):
        return self._healthy

    def status(self):
        raise NotImplementedError("Implementar status()")

    def deinit(self):
        raise NotImplementedError("Implementar deinit()")

    def __str__(self):
        return "{}({})".format(self._name, self.status())


class DistanceSensor(HardwareDevice):
    """Interfaz abstracta para sensores de distancia."""
    def distance_cm(self, samples=1):
        raise NotImplementedError("Implementar distance_cm()")


class MotorL298N(HardwareDevice):
    """Puente H L298N con trim de linea recta y freno electrico."""
    def __init__(self, ena=None, in1=None, in2=None, in3=None, in4=None, enb=None, freq=1000):
        super().__init__("MotorL298N")
        if freq <= 0:
            raise HardwareConfigError("Frecuencia PWM invalida")
        self.ena = PWM(Pin(config.PIN_ENA if ena is None else ena), freq=freq)
        self.enb = PWM(Pin(config.PIN_ENB if enb is None else enb), freq=freq)
        self.in1 = Pin(config.PIN_IN1 if in1 is None else in1, Pin.OUT)
        self.in2 = Pin(config.PIN_IN2 if in2 is None else in2, Pin.OUT)
        self.in3 = Pin(config.PIN_IN3 if in3 is None else in3, Pin.OUT)
        self.in4 = Pin(config.PIN_IN4 if in4 is None else in4, Pin.OUT)
        self._moving = False
        self.stop(brake=False)

    @property
    def is_moving(self):
        return self._moving

    def _drive(self, a, b, c, d, pl, pr):
        self.in1.value(a)
        self.in2.value(b)
        self.in3.value(c)
        self.in4.value(d)
        self.ena.duty(int(max(0, min(100, int(pl))) * 1023 / 100))
        self.enb.duty(int(max(0, min(100, int(pr))) * 1023 / 100))
        self._moving = pl > 0 or pr > 0

    def forward(self, pct=90):
        self._drive(1, 0, 1, 0, pct * config.MOTOR_LEFT_TRIM, pct * config.MOTOR_RIGHT_TRIM)

    def turn_left(self, pct=90):
        self._drive(0, 1, 1, 0, pct, pct)

    def turn_right(self, pct=90):
        self._drive(1, 0, 0, 1, pct, pct)

    def stop(self, brake=True):
        if brake and self._moving:
            self._drive(1, 1, 1, 1, 100, 100)
            time.sleep_ms(60)
        self._drive(0, 0, 0, 0, 0, 0)

    def status(self):
        return "moving={}".format(self._moving)

    def deinit(self):
        self.stop(brake=False)
        self.ena.deinit()
        self.enb.deinit()


class HCSR04(DistanceSensor):
    """Sensor ultrasonico con compensacion termica y modo degradado ante desconexion."""
    def __init__(self, trig_pin=None, echo_pin=None, timeout_us=12000):
        super().__init__("HCSR04")
        if timeout_us <= 0:
            raise HardwareConfigError("timeout_us invalido")
        self.trig = Pin(config.PIN_TRIG if trig_pin is None else trig_pin, Pin.OUT, value=0)
        self.echo = Pin(config.PIN_ECHO if echo_pin is None else echo_pin, Pin.IN)
        self.timeout_us = timeout_us
        self._sound_cm_us = 0.0343
        self._last_cm = 200.0
        self._fail_count = 0
        self._last_retry = 0

    @property
    def sound_cm_us(self):
        return self._sound_cm_us

    @sound_cm_us.setter
    def sound_cm_us(self, value):
        if not isinstance(value, (int, float)) or not (0.030 <= value <= 0.040):
            raise HardwareConfigError("Velocidad de sonido fuera de rango: {}".format(value))
        self._sound_cm_us = float(value)

    def _raw_cm(self):
        self.trig.value(0)
        time.sleep_us(2)
        self.trig.value(1)
        time.sleep_us(10)
        self.trig.value(0)
        try:
            dur = time_pulse_us(self.echo, 1, self.timeout_us)
        except OSError as exc:
            raise SensorReadError("Fallo pulso: {}".format(exc))
        if dur == -2:
            raise SensorReadError("ECHO sin respuesta (desconectado)")
        if dur <= 0:
            return 200.0
        return (dur * self._sound_cm_us) / 2.0

    def distance_cm(self, samples=1):
        now = time.ticks_ms()
        if not self._healthy and time.ticks_diff(now, self._last_retry) < config.SENSOR_RETRY_MS:
            self._last_cm = 200.0
            return 200.0

        n = max(1, int(samples))
        vals = []
        ok_reads = 0
        for i in range(n):
            try:
                vals.append(self._raw_cm())
                ok_reads += 1
            except SensorReadError:
                vals.append(200.0)
            if i < n - 1:
                time.sleep_ms(8)

        if ok_reads == 0:
            self._fail_count += 1
            if self._fail_count >= config.SENSOR_FAIL_LIMIT:
                self._healthy = False
                self._last_retry = now
            self._last_cm = 200.0
            return 200.0

        self._fail_count = 0
        self._healthy = True
        vals.sort()
        med = vals[n // 2]
        self._last_cm = 200.0 if med >= 195.0 else max(
            2.0, min(200.0, med * config.SENSOR_SCALE + config.SENSOR_OFFSET_CM)
        )
        return self._last_cm

    def status(self):
        return "{:.1f}cm".format(self._last_cm) if self._healthy else "DESCONECTADO"

    def deinit(self):
        self.trig.value(0)


class EnvSensorDHT11(HardwareDevice):
    """Sensor DHT11 con compensacion de velocidad del sonido y tolerancia a desconexion."""
    def __init__(self, pin=None, interval_ms=None):
        super().__init__("DHT11")
        self._dht = dht.DHT11(Pin(config.PIN_DHT if pin is None else pin))
        self._interval = config.DHT_INTERVAL_MS if interval_ms is None else interval_ms
        self._last_ms = -self._interval
        self._temp_c = 25.0
        self._hum_pct = 50.0

    @property
    def temp_c(self):
        return self._temp_c

    @property
    def hum_pct(self):
        return self._hum_pct

    @property
    def sound_cm_us(self):
        if not self._healthy:
            return 0.0343
        return (331.3 + 0.606 * self._temp_c) * 0.0001

    def update(self):
        now = time.ticks_ms()
        if time.ticks_diff(now, self._last_ms) < self._interval:
            return False
        self._last_ms = now
        try:
            self._dht.measure()
            self._temp_c = float(self._dht.temperature())
            self._hum_pct = float(self._dht.humidity())
            self._healthy = True
            return True
        except OSError as exc:
            self._healthy = False
            raise SensorReadError("DHT11 desconectado o sin respuesta: {}".format(exc))

    def status(self):
        return "{:.0f}C/{:.0f}%".format(self._temp_c, self._hum_pct) if self._healthy else "DESCONECTADO"

    def deinit(self):
        pass


class ServoSG90(HardwareDevice):
    """Servo SG90 a 50 Hz con angulo validado via @property."""
    def __init__(self, pin=None, duty_min=None, duty_max=None):
        super().__init__("ServoSG90")
        d_min = config.SERVO_DUTY_MIN if duty_min is None else duty_min
        d_max = config.SERVO_DUTY_MAX if duty_max is None else duty_max
        if d_min >= d_max:
            raise HardwareConfigError("duty_min debe ser menor que duty_max")
        self.pwm = PWM(Pin(config.PIN_SERVO if pin is None else pin), freq=50)
        self._min = d_min
        self._step = (d_max - d_min) / 180.0
        self._angle = 90
        self.angle = config.SCAN_ANGLES[1]

    @property
    def angle(self):
        return self._angle

    @angle.setter
    def angle(self, value):
        if not isinstance(value, (int, float)) or not (0 <= value <= 180):
            raise HardwareConfigError("Angulo fuera de 0-180: {}".format(value))
        self._angle = int(value)
        self.pwm.duty(int(self._min + self._angle * self._step))

    def status(self):
        return "{}deg".format(self._angle)

    def deinit(self):
        self.pwm.duty(0)
        self.pwm.deinit()


class StatusLED(HardwareDevice):
    """Indicador fisico de alarma de proximidad."""
    def __init__(self, pin=None):
        super().__init__("StatusLED")
        self._pin = Pin(config.PIN_LED if pin is None else pin, Pin.OUT, value=0)
        self._on = False

    @property
    def on(self):
        return self._on

    @on.setter
    def on(self, state):
        self._on = bool(state)
        self._pin.value(1 if self._on else 0)

    def status(self):
        return "ON" if self._on else "OFF"

    def deinit(self):
        self.on = False
