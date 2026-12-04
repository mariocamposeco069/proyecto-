import time
import json
import network
from machine import Pin
from umqtt.simple import MQTTClient

import config
from drivers import L293DShield, UltrasonicHCSR04, ServoSG90
from rover_fsm import RoverFSM


class ResilientMQTT:
    """Enlace WiFi/MQTT no bloqueante que tolera desconexiones."""

    def __init__(self, on_command):
        self.wlan = network.WLAN(network.STA_IF)
        self.wlan.active(True)
        self.client = None
        self.connected = False
        self.on_command = on_command
        self._last_attempt = -10000

    def _mqtt_cb(self, topic, msg):
        try:
            data = json.loads(msg.decode())
            self.on_command(data)
        except Exception as exc:
            print("Comando inválido:", exc)

    def ensure_connection(self):
        now = time.ticks_ms()

        if not self.wlan.isconnected():
            self.connected = False
            if time.ticks_diff(now, self._last_attempt) > 10000:
                self._last_attempt = now
                try:
                    self.wlan.active(False)
                    time.sleep_ms(200)
                    self.wlan.active(True)
                    self.wlan.connect(config.WIFI_SSID, config.WIFI_PASS)
                    print("Conectando WiFi a:", config.WIFI_SSID)
                except Exception as exc:
                    print("Error WiFi:", exc)
            return

        if not self.connected and time.ticks_diff(now, self._last_attempt) > 5000:
            self._last_attempt = now
            try:
                self.client = MQTTClient(
                    config.CLIENT_ID,
                    config.MQTT_BROKER,
                    port=config.MQTT_PORT,
                    keepalive=30,
                )
                self.client.set_callback(self._mqtt_cb)
                self.client.connect()
                self.client.subscribe(config.TOPIC_COMMAND)
                self.connected = True
                print("MQTT conectado | IP:", self.wlan.ifconfig()[0])
            except Exception as exc:
                self.connected = False
                print("Error MQTT:", exc)

    def poll(self):
        if self.connected and self.client:
            try:
                self.client.check_msg()
            except Exception:
                self.connected = False

    def publish(self, payload_dict):
        if self.connected and self.client:
            try:
                self.client.publish(config.TOPIC_TELEMETRY, json.dumps(payload_dict))
            except Exception:
                self.connected = False

    def get_rssi(self):
        if self.wlan.isconnected():
            try:
                return self.wlan.status("rssi")
            except Exception:
                return -99
        return -99


def run():
    motors = L293DShield(
        latch_pin=config.PIN_LATCH,
        clk_pin=config.PIN_CLK,
        data_pin=config.PIN_DATA,
        enable_pin=config.PIN_ENABLE,
        pwm_left_pin=config.PIN_PWM_LEFT,
        pwm_right_pin=config.PIN_PWM_RIGHT,
        invert_left=config.INVERT_LEFT,
        invert_right=config.INVERT_RIGHT,
    )
    sensor = UltrasonicHCSR04(config.PIN_TRIG, config.PIN_ECHO)
    servo = ServoSG90(config.PIN_SERVO)
    led = Pin(config.PIN_LED, Pin.OUT, value=0)

    rover = RoverFSM(motors, sensor, servo, led)
    net = ResilientMQTT(on_command=rover.apply_command)
    last_pub = 0

    while True:
        # 1. Prioridad máxima: control físico local (funciona sin red)
        important_event = rover.step()

        # 2. Enlace de red oportunista (nunca bloquea la evasión)
        net.ensure_connection()
        net.poll()

        now = time.ticks_ms()
        if important_event or time.ticks_diff(now, last_pub) >= 250:
            last_pub = now
            net.publish(rover.telemetry_dict(rssi=net.get_rssi()))

        time.sleep_ms(40)


run()