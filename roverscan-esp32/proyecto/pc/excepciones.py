class RoverError(Exception):
    """Excepción base del sistema RoverScan."""


class ConexionRoverError(RoverError):
    """Error de conexión MQTT o pérdida de señal con el ESP32."""


class LecturaCorruptaError(RoverError):
    """Mensaje JSON malformado, incompleto o con datos inválidos."""


class ValorInvalidoError(RoverError):
    """Parámetro fuera de rango permitido (meta, velocidad o umbral)."""