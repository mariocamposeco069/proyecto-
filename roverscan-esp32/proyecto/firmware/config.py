# --- WiFi y MQTT (pon aquí tus datos actuales) ---
WIFI_SSID = "TU_WIFI_2.4GHZ"
WIFI_PASS = "TU_CLAVE"
MQTT_BROKER = "broker.hivemq.com"
MQTT_PORT = 1883
MQTT_CLIENT_ID = "roverscan-esp32"
TOPIC_TELEMETRY = b"roverscan/telemetry"
TOPIC_COMMAND = b"roverscan/command"

# --- Pines L298N (ESP32-WROVER seguros, sin 16/17) ---
PIN_ENA = 25
PIN_IN1 = 26
PIN_IN2 = 27
PIN_IN3 = 14
PIN_IN4 = 13
PIN_ENB = 32

# --- Sensores y actuadores ---
PIN_TRIG = 33
PIN_ECHO = 35
PIN_SERVO = 18
PIN_LED = 19

# --- Parámetros de navegación ---
DEFAULT_GOAL_CM = 150.0
SPEED_CM_PER_SEC = 22.0   # Calibrar midiendo cuánto avanza en 1 s
TURN_90_MS = 450          # Calibrar para giro de 90°
DODGE_SIDE_MS = 700       # Tiempo saliendo hacia el costado
DODGE_PASS_MS = 850       # Tiempo rebasando el obstáculo
SIDE_CLEAR_CM = 45.0     # Distancia lateral mayor a esto = obstáculo terminado
DODGE_MARGIN_MS = 500    # Avance extra tras librar el obstáculo para no rozar con la parte trasera