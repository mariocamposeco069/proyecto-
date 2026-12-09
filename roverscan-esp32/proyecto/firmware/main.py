import json
import time
import network
from umqtt.simple import MQTTClient
try:
    from umqtt.simple import MQTTException
except ImportError:
    class MQTTException(OSError):
        pass

import config
from config import CommandPayloadError, NetworkLinkError, RoverError, SensorReadError
from drivers import MotorL298N, HCSR04, EnvSensorDHT11, ServoSG90, StatusLED
from rover_fsm import RoverFSM


class MQTTLink:
    """Enlace WiFi/MQTT no bloqueante con control de timeout y excepciones propias."""

    def __init__(self, on_cmd):
        self.wlan = network.WLAN(network.STA_IF)
        self.client = None
        self.ok = False
        self.on_cmd = on_cmd
        self._t_wifi = -10000
        self._t_mqtt = -10000
        self._last_ok = time.ticks_ms()
        self._timeout_warned = False
        self._reset_wifi()

    @property
    def is_timed_out(self):
        return (not self.ok) and (time.ticks_diff(time.ticks_ms(), self._last_ok) >= config.LINK_TIMEOUT_MS)

    def _reset_wifi(self):
        try:
            network.WLAN(network.AP_IF).active(False)
            self.wlan.active(False)
            time.sleep_ms(250)
            self.wlan.active(True)
        except OSError:
            pass

    def _cb(self, topic, msg):
        try:
            self.on_cmd(json.loads(msg.decode()))
        except (ValueError, UnicodeError, CommandPayloadError) as exc:
            print("[WARN] Comando invalido:", exc)

    def _connect_mqtt(self):
        try:
            self.client = MQTTClient(
                config.MQTT_CLIENT_ID, config.MQTT_BROKER,
                port=config.MQTT_PORT, keepalive=30,
            )
            self.client.set_callback(self._cb)
            self.client.connect()
            self.client.subscribe(config.TOPIC_COMMAND)
        except (OSError, MQTTException) as exc:
            raise NetworkLinkError("Fallo MQTT: {}".format(exc))

    def poll(self):
        now = time.ticks_ms()
        if self.is_timed_out and not self._timeout_warned:
            self._timeout_warned = True
            print("[ERROR] Timeout de enlace (>{}ms)".format(config.LINK_TIMEOUT_MS))

        if not self.wlan.isconnected():
            self.ok = False
            if time.ticks_diff(now, self._t_wifi) >= 6000:
                self._t_wifi = now
                try:
                    self._reset_wifi()
                    self.wlan.connect(config.WIFI_SSID, config.WIFI_PASS)
                except OSError as exc:
                    print("[ERROR] WiFi:", exc)
            return

        if not self.ok:
            if time.ticks_diff(now, self._t_mqtt) < 4000:
                return
            self._t_mqtt = now
            try:
                self._connect_mqtt()
                self.ok = True
                self._last_ok = now
                self._timeout_warned = False
                print("[INFO] IP:", self.wlan.ifconfig()[0], "| MQTT OK")
            except NetworkLinkError as exc:
                print("[ERROR]", exc)
            return

        try:
            self.client.check_msg()
            self._last_ok = now
        except (OSError, MQTTException) as exc:
            self.ok = False
            print("[WARN] MQTT desconectado:", exc)

    def publish(self, payload):
        if not self.ok:
            return
        try:
            self.client.publish(config.TOPIC_TELEMETRY, json.dumps(payload).encode())
            self._last_ok = time.ticks_ms()
        except (OSError, MQTTException) as exc:
            self.ok = False
            print("[WARN] Error al publicar:", exc)

    def rssi(self):
        if not self.wlan.isconnected():
            return -99
        try:
            return self.wlan.status("rssi")
        except OSError:
            return -99


def main():
    motors = MotorL298N()
    sensor = HCSR04()
    env = EnvSensorDHT11()
    servo = ServoSG90()
    led = StatusLED()
    devices = (motors, sensor, env, servo, led)

    rover = RoverFSM(motors, sensor, servo, led, env_sensor=env)
    mqtt = MQTTLink(rover.apply_command)
    for dev in devices:
        print("HW:", dev)
    print("FSM:", rover)

    last_pub = time.ticks_ms()
    pending = False
    dht_warned = False
    sonar_warned = False

    try:
        while True:
            if rover.step():
                pending = True

            if not sensor.healthy and not sonar_warned:
                sonar_warned = True
                print("[WARN] HC-SR04 desconectado: continuando por odometria de tiempo")
            elif sensor.healthy and sonar_warned:
                sonar_warned = False
                print("[INFO] HC-SR04 reconectado")

            if not rover.is_busy():
                try:
                    if env.update():
                        sensor.sound_cm_us = env.sound_cm_us
                        if dht_warned:
                            dht_warned = False
                            print("[INFO] DHT11 reconectado:", env)
                except SensorReadError as exc:
                    sensor.sound_cm_us = 0.0343
                    if not dht_warned:
                        dht_warned = True
                        print("[WARN]", exc, "| usando velocidad de sonido estandar")

                mqtt.poll()
                now = time.ticks_ms()
                if pending or time.ticks_diff(now, last_pub) >= 350:
                    last_pub = now
                    pending = False
                    mqtt.publish(rover.telemetry(mqtt.rssi()))
                time.sleep_ms(15)
            else:
                time.sleep_ms(5)
    except KeyboardInterrupt:
        print("Rover detenido manualmente.")
    except RoverError as exc:
        print("[CRITICAL] Error Rover:", exc)
    finally:
        for dev in devices:
            dev.deinit()


main()
