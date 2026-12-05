import time
from machine import Pin, PWM, time_pulse_us


class L298NDriver:
    """Controla dos canales de motor DC mediante puente H L298N y PWM."""

    def __init__(self, ena, in1, in2, in3, in4, enb, freq=1000):
        self.in1 = Pin(in1, Pin.OUT, value=0)
        self.in2 = Pin(in2, Pin.OUT, value=0)
        self.in3 = Pin(in3, Pin.OUT, value=0)
        self.in4 = Pin(in4, Pin.OUT, value=0)
        self.ena = PWM(Pin(ena), freq=freq)
        self.enb = PWM(Pin(enb), freq=freq)
        self.stop()

    def _set_speed(self, speed_pct):
        pct = max(0, min(100, int(speed_pct)))
        duty = int(pct * 1023 / 100)
        self.ena.duty(duty)
        self.enb.duty(duty)

    def _set_dirs(self, a1, a2, b1, b2):
        self.in1.value(a1)
        self.in2.value(a2)
        self.in3.value(b1)
        self.in4.value(b2)

    def forward(self, speed_pct=75):
        self._set_dirs(1, 0, 1, 0)
        self._set_speed(speed_pct)

    def backward(self, speed_pct=75):
        self._set_dirs(0, 1, 0, 1)
        self._set_speed(speed_pct)

    def turn_left(self, speed_pct=75):
        self._set_dirs(0, 1, 1, 0)
        self._set_speed(speed_pct)

    def turn_right(self, speed_pct=75):
        self._set_dirs(1, 0, 0, 1)
        self._set_speed(speed_pct)

    def stop(self):
        self._set_dirs(0, 0, 0, 0)
        self._set_speed(0)

    def __str__(self):
        return "L298NDriver(Dual-H-Bridge)"


class UltrasonicHCSR04:
    """Sensor ultrasónico HC-SR04 con lectura protegida ante timeout."""

    def __init__(self, trig_pin, echo_pin, timeout_us=30000):
        self.trig = Pin(trig_pin, Pin.OUT, value=0)
        self.echo = Pin(echo_pin, Pin.IN)
        self.timeout_us = timeout_us
        self._ultima = 100.0

    def distance_cm(self):
        self.trig.value(0)
        time.sleep_us(2)
        self.trig.value(1)
        time.sleep_us(10)
        self.trig.value(0)

        duracion = time_pulse_us(self.echo, 1, self.timeout_us)
        if duracion <= 0:
            return self._ultima

        dist = (duracion * 0.0343) / 2.0
        self._ultima = max(2.0, min(400.0, dist))
        return self._ultima

    def __str__(self):
        return "UltrasonicHCSR04({:.1f} cm)".format(self._ultima)


class ServoSG90:
    """Servo SG90 controlado por PWM a 50 Hz (pulso 0.5 a 2.5 ms)."""

    def __init__(self, pin):
        self.pwm = PWM(Pin(pin), freq=50)
        self.angulo = 90
        self.set_angle(90)

    def set_angle(self, angle):
        self.angulo = max(0, min(180, int(angle)))
        duty = int(26 + (self.angulo / 180.0) * (128 - 26))
        self.pwm.duty(duty)

    def __str__(self):
        return "ServoSG90({} deg)".format(self.angulo)