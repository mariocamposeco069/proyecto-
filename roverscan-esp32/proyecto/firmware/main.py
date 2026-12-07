import json
import time
import network
from machine import Pin
from umqtt.simple import MQTTClient

import config
from drivers import MotorL298N, HCSR04, ServoSG90
from rover_fsm import RoverFSM


class ResilientMQTT:
    """Enlace WiFi/MQTT no bloqueante que evita errores de estado interno."""

    def __init__(self, on_command):
        self.wlan = network.WLAN(network.STA_IF)
        self.client = None
        self.connected = False
        self.on_command = on_command
        self._last_wifi_try = -10000
        self._last_mqtt_try = -10000
        self._reset_wifi()

    def _reset_wifi(self):
        try:
            network.WLAN(network.AP_IF).active(False)
            self.wlan.active(False)
            time.sleep_ms(250)
            self.wlan.active(True)
        except OSError:
            pass

    def _mqtt_cb(self, topic, msg):
        try:
            data = json.loads(msg.decode())
            self.on_command(data)
        except Exception as e:
            print("Comando ignorado:", e)

    def ensure_connected(self):
        now = time.ticks_ms()

        if not self.wlan.isconnected():
            self.connected = False
            if time.ticks_diff(now, self._last_wifi_try) >= 6000:
                self._last_wifi_try = now
                print("Conectando WiFi a:", config.WIFI_SSID)
                try:
                    self._reset_wifi()
                    self.wlan.connect(config.WIFI_SSID, config.WIFI_PASS)
                except OSError as e:
                    print("Error WiFi:", e)
            return False

        if not self.connected:
            if time.ticks_diff(now, self._last_mqtt_try) < 4000:
                return False
            self._last_mqtt_try = now
            try:
                client_id = getattr(config, "CLIENT_ID", getattr(config, "MQTT_CLIENT_ID", "roverscan-esp32"))
                self.client = MQTTClient(
                    client_id,
                    config.MQTT_BROKER,
                    port=config.MQTT_PORT,
                    keepalive=30,
                )
                self.client.set_callback(self._mqtt_cb)
                self.client.connect()
                self.client.subscribe(config.TOPIC_COMMAND)
                self.connected = True
                print("WiFi IP:", self.wlan.ifconfig()[0], "| MQTT conectado")
            except Exception as e:
                print("Error MQTT:", e)
                self.connected = False
        return self.connected

    def poll(self):
        if not self.ensure_connected():
            return
        try:
            self.client.check_msg()
        except Exception as e:
            print("Desconexion MQTT:", e)
            self.connected = False

    def publish(self, payload):
        if not self.connected:
            return
        try:
            self.client.publish(config.TOPIC_TELEMETRY, json.dumps(payload).encode())
        except Exception as e:
            print("Error al publicar:", e)
            self.connected = False

    def rssi(self):
        if not self.wlan.isconnected():
            return -99
        try:
            return self.wlan.status("rssi")
        except Exception:
            return -99


def main():
    motors = MotorL298N(
        config.PIN_ENA, config.PIN_IN1, config.PIN_IN2,
        config.PIN_IN3, config.PIN_IN4, config.PIN_ENB,
    )
    sensor = HCSR04(config.PIN_TRIG, config.PIN_ECHO)
    servo = ServoSG90(config.PIN_SERVO)
    led = Pin(config.PIN_LED, Pin.OUT)

    rover = RoverFSM(motors, sensor, servo, led)
    mqtt = ResilientMQTT(rover.apply_command)

    last_pub = time.ticks_ms()

    try:
        while True:
            changed = rover.step()
            mqtt.poll()

            now = time.ticks_ms()
            if changed or time.ticks_diff(now, last_pub) >= 250:
                last_pub = now
                mqtt.publish(rover.telemetry_dict(rssi=mqtt.rssi()))

            time.sleep_ms(20)
    except KeyboardInterrupt:
        print("Rover detenido manualmente.")
    finally:
        motors.stop()
        servo.deinit()
        led.value(0)


main()