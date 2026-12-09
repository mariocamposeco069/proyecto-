# --- WiFi y MQTT ---
WIFI_SSID = "nombre_de_la_red"          # Hotspot 2.4 GHz si estas en el ITC
WIFI_PASS = "contraseña"      # Escribe tu contrasena WiFi exacta
MQTT_BROKER = "broker.hivemq.com"
MQTT_PORT = 1883
MQTT_CLIENT_ID = "roverscan-mario-2026"
TOPIC_TELEMETRY = b"roverscan/telemetry"
TOPIC_COMMAND = b"roverscan/command"
LINK_TIMEOUT_MS = 15000              # Timeout para detectar desconexion

# --- Pines (ESP32-WROVER seguros) ---
PIN_ENA, PIN_IN1, PIN_IN2 = 25, 26, 27
PIN_IN3, PIN_IN4, PIN_ENB = 14, 13, 32
PIN_TRIG, PIN_ECHO = 33, 35
PIN_SERVO, PIN_LED = 18, 19
PIN_DHT = 22                         # DHT11 (alimentar a 3.3V y GND)

# --- Servo SG90, HC-SR04 y tolerancia a fallos ---
SERVO_DUTY_MIN, SERVO_DUTY_MAX = 26, 128
SCAN_ANGLES = (30, 90, 150)          # (derecha, centro, izquierda)
WALL_ANGLES = (5, 175)               # (derecha, izquierda) perpendicular
SENSOR_SCALE, SENSOR_OFFSET_CM = 1.00, 0.0
DHT_INTERVAL_MS = 4000               # Lectura ambiental fuera de maniobras
SENSOR_FAIL_LIMIT = 5                # Fallos seguidos para declarar desconexion
SENSOR_RETRY_MS = 500                # Reintento automatico si se reconecta

# --- Linea recta y velocidad (chasis 22x13 cm) ---
MOTOR_LEFT_TRIM, MOTOR_RIGHT_TRIM = 0.935, 1.00
UMBRAL_CM = 28.0
DEFAULT_GOAL_CM = 150.0
DEFAULT_SPEED_PCT = 90
SPEED_CM_PER_SEC = 55.1

# --- Giros, pausas y rodeo dinamico ---
TURN_LEFT_90_MS, TURN_RIGHT_90_MS = 310, 260
STEP_PAUSE_MS = 140
FRONT_CLEAR_CM, SIDE_CLEAR_CM = 55.0, 42.0
DODGE_WIDTH_MARGIN_MS = 480
MAX_WIDTH_SCAN_MS = 1800
DODGE_MARGIN_MS = 400
RETURN_TIME_RATIO = 1.00

# --- Barrido polar y filtro de huecos ---
SCAN_STEP_DEG = 10
GAP_FREE_CM = 65.0
MIN_GAP_CM = 28.0

# --- Jerarquia de excepciones propias ---
class RoverError(Exception): pass
class HardwareConfigError(RoverError): pass
class SensorReadError(RoverError): pass
class CommandPayloadError(RoverError): pass
class NetworkLinkError(RoverError): pass
