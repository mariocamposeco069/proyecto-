import time
from machine import Pin, PWM, time_pulse_us
import config


class MotorL298N:
    """Control de motores DC mediante puente H L298N con trim por rueda."""

    def __init__(self, ena, in1, in2, in3, in4, enb, freq=1000):
        self.ena = PWM(Pin(ena), freq=freq)
        self.enb = PWM(Pin(enb), freq=freq)
        self.in1 = Pin(in1, Pin.OUT)
        self.in2 = Pin(in2, Pin.OUT)
        self.in3 = Pin(in3, Pin.OUT)
        self.in4 = Pin(in4, Pin.OUT)
        self.stop()

    def _pct_to_duty(self, pct):
        pct = max(0, min(100, int(pct)))
        return int(pct * 1023 / 100)

    def _set_left(self, a, b, pct):
        self.in1.value(a)
        self.in2.value(b)
        self.ena.duty(self._pct_to_duty(pct))

    def _set_right(self, a, b, pct):
        self.in3.value(a)
        self.in4.value(b)
        self.enb.duty(self._pct_to_duty(pct))

    def forward(self, speed_pct=90):
        trim_l = getattr(config, "MOTOR_LEFT_TRIM", 1.0)
        trim_r = getattr(config, "MOTOR_RIGHT_TRIM", 1.0)
        self._set_left(1, 0, speed_pct * trim_l)
        self._set_right(1, 0, speed_pct * trim_r)

    def backward(self, speed_pct=90):
        trim_l = getattr(config, "MOTOR_LEFT_TRIM", 1.0)
        trim_r = getattr(config, "MOTOR_RIGHT_TRIM", 1.0)
        self._set_left(0, 1, speed_pct * trim_l)
        self._set_right(0, 1, speed_pct * trim_r)

    def turn_left(self, speed_pct=90):
        self._set_left(0, 1, speed_pct)
        self._set_right(1, 0, speed_pct)

    def turn_right(self, speed_pct=90):
        self._set_left(1, 0, speed_pct)
        self._set_right(0, 1, speed_pct)

    def stop(self):
        self.in1.value(0)
        self.in2.value(0)
        self.in3.value(0)
        self.in4.value(0)
        self.ena.duty(0)
        self.enb.duty(0)

    def deinit(self):
        self.stop()
        self.ena.deinit()
        self.enb.deinit()


class HCSR04:
    """Lectura segura del sensor ultrasonico HC-SR04."""

    def __init__(self, trig_pin, echo_pin, timeout_us=30000):
        self.trig = Pin(trig_pin, Pin.OUT)
        self.echo = Pin(echo_pin, Pin.IN)
        self.timeout_us = timeout_us
        self.trig.value(0)

    def distance_cm(self):
        self.trig.value(0)
        time.sleep_us(2)
        self.trig.value(1)
        time.sleep_us(10)
        self.trig.value(0)
        try:
            dur = time_pulse_us(self.echo, 1, self.timeout_us)
        except OSError:
            return 200.0
        if dur <= 0:
            return 200.0
        dist = (dur * 0.0343) / 2.0
        return max(2.0, min(400.0, dist))


class ServoSG90:
    """Control PWM a 50 Hz para servo SG90 con limites calibrables."""

    def __init__(self, pin, duty_min=None, duty_max=None):
        self.pwm = PWM(Pin(pin), freq=50)
        self.duty_min = duty_min if duty_min is not None else getattr(config, "SERVO_DUTY_MIN", 26)
        self.duty_max = duty_max if duty_max is not None else getattr(config, "SERVO_DUTY_MAX", 128)
        self.angulo = 90
        self.set_angle(90)

    def set_angle(self, angle):
        self.angulo = max(0, min(180, int(angle)))
        duty = int(self.duty_min + (self.angulo / 180.0) * (self.duty_max - self.duty_min))
        self.pwm.duty(duty)

    def release(self):
        self.pwm.duty(0)

    def deinit(self):
        self.pwm.duty(0)
        self.pwm.deinit()