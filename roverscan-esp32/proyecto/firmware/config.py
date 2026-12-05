# --- Red WiFi (2.4 GHz) y MQTT ---
WIFI_SSID = "ingeniero "          # Mantén el espacio final si tu hotspot lo tiene
WIFI_PASS = "TU_CONTRASENA_AQUI"  # Pon aquí la contraseña real de tu red
MQTT_BROKER = "broker.hivemq.com"
MQTT_PORT = 1883
CLIENT_ID = "roverscan_esp32_842"

TOPIC_TELEMETRY = b"roverscan/telemetry"
TOPIC_COMMAND = b"roverscan/command"

# --- Pines Shield L293D (74HC595 + PWM M1/M2) para ESP32-WROVER ---
PIN_LATCH = 21
PIN_CLK = 22
PIN_DATA = 18
PIN_ENABLE = 19
PIN_PWM_LEFT = 25   # M1 (D11 en shield)
PIN_PWM_RIGHT = 26  # M2 (D3 en shield)

# --- Pines Periféricos ---
PIN_SERVO = 27
PIN_TRIG = 32
PIN_ECHO = 33       # Con divisor resistivo 1k/2k
PIN_LED = 23

# --- Calibración de Motores y Misión (Odometría por tiempo) ---
INVERT_LEFT = False
INVERT_RIGHT = False

DEFAULT_GOAL_CM = 150.0   # Meta por defecto (1.5 metros)
SPEED_CM_PER_SEC = 25.0   # Mide cuánto avanza en 1 s sobre el piso y ajusta este valor
TURN_90_MS = 450          # Tiempo en ms para girar ~90 grados
DODGE_SIDE_MS = 600       # Tiempo en ms para librar el ancho del obstáculo
DODGE_PASS_MS = 850       # Tiempo en ms para rebasar el largo del obstáculo