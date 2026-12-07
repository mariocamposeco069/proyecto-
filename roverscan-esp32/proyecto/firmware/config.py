# --- WiFi y MQTT ---
WIFI_SSID = "INFINITUMC1B3"          # Cambia por tu hotspot 2.4 GHz si estas en el ITC
WIFI_PASS = "PON_TU_CLAVE_AQUI"      # Escribe aqui tu contrasena WiFi exacta
MQTT_BROKER = "broker.hivemq.com"
MQTT_PORT = 1883
MQTT_CLIENT_ID = "roverscan-mario-2026"
CLIENT_ID = MQTT_CLIENT_ID
TOPIC_TELEMETRY = b"roverscan/telemetry"
TOPIC_COMMAND = b"roverscan/command"

# --- Pines L298N (ESP32-WROVER seguros: sin GPIO 16, 17 ni 6-12) ---
PIN_ENA = 25
PIN_IN1 = 26
PIN_IN2 = 27
PIN_IN3 = 14
PIN_IN4 = 13
PIN_ENB = 32

# --- Pines HC-SR04, Servo SG90 y LED ---
PIN_TRIG = 33
PIN_ECHO = 35
PIN_SERVO = 18
PIN_LED = 19                         # Cambia a 2 si prefieres el LED azul integrado

# --- Calibracion del Servo SG90 ---
SERVO_DUTY_MIN = 26                  # Pon aqui tu duty_min sin zumbido
SERVO_DUTY_MAX = 128                 # Pon aqui tu duty_max sin zumbido
SCAN_ANGLES = (30, 90, 150)          # (derecha, centro, izquierda). Invierte a (150, 90, 30) si gira al reves

# --- Compensacion de linea recta (Trim para rueda loca) ---
# Si el carrito se va a la DERECHA, baja MOTOR_LEFT_TRIM (ej. 0.90, 0.85)
# Si el carrito se va a la IZQUIERDA, baja MOTOR_RIGHT_TRIM (ej. 0.90, 0.85)
MOTOR_LEFT_TRIM = 1.00
MOTOR_RIGHT_TRIM = 1.00

# --- Calibracion de movimiento y evasion ---
UMBRAL_CM = 25.0
DEFAULT_GOAL_CM = 150.0
DEFAULT_SPEED_PCT = 90
SPEED_CM_PER_SEC = 25.0
TURN_90_MS = 450
DODGE_SIDE_MS = 700
SIDE_CLEAR_CM = 45.0
DODGE_MARGIN_MS = 500